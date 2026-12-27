import asyncio
import os

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient

import database
from api import app
from detection import analyze
from monitor import check_website

client = TestClient(app)


@pytest.mark.parametrize("query", [
    "/history?limit=0", "/results?offset=-1", "/analytics?limit=501",
    "/incidents?url=invalid", "/anomalies?limit=21",
    "/history?start=2026-01-02T00:00:00Z&end=2026-01-01T00:00:00Z"
])
def test_validation(query):
    assert client.get(query).status_code == 422


def test_failure_filter(monkeypatch):
    monkeypatch.setattr(database, "fetch_results", lambda **options: [options])
    assert client.get("/incidents").json()[0]["status"] == "DOWN"


def test_database_error(monkeypatch):
    def unavailable(**kwargs):
        raise psycopg.OperationalError("sensitive detail")

    monkeypatch.setattr(database, "fetch_results", unavailable)
    response = client.get("/results")
    assert response.status_code == 503
    assert "sensitive" not in response.text


def test_rolling_statistics():
    samples = [dict(response_time=i, timestamp=i) for i in range(31)]
    assert not analyze("site", samples[:30])["points"]
    point = analyze("site", samples)["points"][0]
    assert point["mean"] == 19.5
    assert point["std"] == pytest.approx(5.76628, abs=0.001)


def test_timeout():
    def timeout(request):
        raise httpx.ReadTimeout("timeout")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(timeout)) as session:
            return await check_website(session, "https://example.com")

    row = asyncio.run(run())
    assert row["status"] == "DOWN" and row["response_time"] is None


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="Requires PostgreSQL")
def test_sql(monkeypatch):
    with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as connection:
        connection.execute("SET search_path TO pg_temp")
        database.initialize_table(connection)
        rows = [dict(url="https://example.com", timestamp=f"2026-01-0{i}T00:00:00Z",
                     status_code=code, response_time=ms, status=status,
                     performance=None, error=None)
                for i, code, ms, status in [(1, 200, 100, "UP"), (2, 503, 300, "DOWN"),
                                             (3, None, None, "DOWN")]]
        database.insert_results(connection, rows)

        def query(sql, params):
            with connection.cursor(row_factory=database.dict_row) as cursor:
                return cursor.execute(sql, params).fetchall()

        monkeypatch.setattr(database, "query", query)
        stats = client.get("/analytics").json()[0]
        assert stats["failures"] == 2 and stats["average"] == 200
        assert stats["p95"] == 290 and float(stats["uptime"]) == pytest.approx(100/3)
        assert len(client.get("/incidents").json()) == 2
        assert client.get("/history?offset=1&limit=1").json()[0]["status_code"] == 503
        assert client.get("/anomalies").json()[0]["count"] == 2
