import asyncio
import hashlib
import os
import secrets
from contextlib import nullcontext

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient

import alerts
import database
import management
import monitor
import targets
from api import app
from detection import analyze
from evaluate import evaluate


@pytest.mark.parametrize("url", [
    "http://example.com", "https://localhost", "https://127.0.0.1",
    "https://[::1]", "https://example.com:80", "https://a@b.org",
    "https://bad..org", "https://example.org/?token=x", "https://example.org#frag",
])
def test_reject_invalid_targets(url):
    with pytest.raises(ValueError):
        targets.normalize(url)


def test_public_resolution(monkeypatch):
    assert targets.normalize("https://EXAMPLE.org") == "https://example.org/"
    def addresses(*args, **kwargs):
        return [(None, None, None, None, (ip, 443)) for ip in ["1.1.1.1", "10.0.0.1"]]
    monkeypatch.setattr(targets.socket, "getaddrinfo", addresses)
    with pytest.raises(ValueError):
        targets.public_address("example.org")


def test_private_transport(monkeypatch):
    def handler(request):
        assert request.url.host == "1.1.1.1"
        assert request.headers["host"] == "example.org"
        assert request.extensions["sni_hostname"] == "example.org"
        return httpx.Response(302, headers={"Location": "https://example.org/other"})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    def factory(**options):
        assert not options["follow_redirects"] and not options["trust_env"]
        return client
    monkeypatch.setattr(httpx, "AsyncClient", factory)
    assert asyncio.run(targets.pinned_status("https://example.org/", "1.1.1.1")) == 302


def test_reproducible_comparison():
    first = evaluate()
    assert first == evaluate()
    assert first["Isolation Forest"] == pytest.approx((1/3, 1, 0.5))
    assert first["Rolling 3 sigma"] == pytest.approx((1, 0.8, 8/9))
    rows = [{"response_time": 100}] * 30 + [{"response_time": 400}]
    result = analyze("site", rows)
    assert result["training"] == 30 and result["ready"]
    assert result["points"][0]["baseline"]


@pytest.fixture
def db(monkeypatch):
    if not os.getenv("TEST_DATABASE_URL"):
        pytest.skip("Requires PostgreSQL")
    with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as conn:
        conn.execute("SET search_path TO pg_temp")
        database.initialize_table(conn)
        monkeypatch.setattr(database, "connect", lambda: nullcontext(conn))
        yield conn


def test_alert_delivery(db, monkeypatch):
    for key in ["RESEND_API_KEY", "ALERT_FROM", "ALERT_TO"]:
        monkeypatch.setenv(key, "test-only")
    monkeypatch.setenv("ALERT_THRESHOLD", "2")
    for status in ["DOWN", "UP", "DOWN", "DOWN", "DOWN", "UP", "UP"]:
        alerts.record(db, "site", status)
    assert db.execute("SELECT event FROM notifications ORDER BY id").fetchall() == [
        ("Down",), ("Recovered",)]
    calls = []
    def send(url, headers, **kwargs):
        calls.append(headers["Idempotency-Key"])
        if len(calls) == 1:
            raise httpx.ReadTimeout("test")
        return httpx.Response(200, request=httpx.Request("POST", url))
    monkeypatch.setattr(httpx, "post", send)
    for _ in range(3):
        alerts.deliver(db)
    assert calls == ["pulse-event-1", "pulse-event-1", "pulse-event-2"]


def test_private_management(db, monkeypatch):
    client = TestClient(app)
    keys = [secrets.token_hex(32) for _ in range(2)]
    digests = [hashlib.sha256(k.encode()).hexdigest() for k in keys]
    monkeypatch.setenv("PULSE_OWNER_HASHES", ",".join(digests))
    assert client.get("/monitors").status_code in (401, 403)
    client.headers["Authorization"] = "Bearer " + keys[0]
    target = {"url": "https://example.org/health"}
    challenge = client.post("/monitors/challenge", json=target).json()
    assert challenge["value"] == targets.proof(digests[0], "example.org")
    monkeypatch.setattr(management, "verified", lambda *args: False)
    assert client.post("/monitors", json=target).status_code == 403
    monkeypatch.setattr(management, "verified", lambda *args: True)
    monkeypatch.setattr(management, "public_address", lambda host: "1.1.1.1")
    assert client.post("/monitors", json=target).status_code == 201
    assert client.post("/monitors", json=target).status_code == 409
    assert client.get("/results").json() == []
    client.headers["Authorization"] = "Bearer " + keys[1]
    assert client.get("/monitors").json() == []
    assert client.delete("/monitors/1").status_code == 404
    client.headers["Authorization"] = "Bearer " + keys[0]
    assert client.delete("/monitors/1").status_code == 200
    assert client.get("/monitors").json() == []
    for _ in range(16):
        response = client.get("/monitors")
    assert response.status_code == 429


def test_cycle_guard_and_history(db, monkeypatch):
    monkeypatch.setenv("PULSE_RUN_ID", "unit-test")
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    async def check():
        transport = httpx.MockTransport(lambda request: httpx.Response(200))
        async with httpx.AsyncClient(transport=transport) as client:
            assert await monitor.cycle(client)
            assert await monitor.cycle(client)
    asyncio.run(check())
    assert db.execute("SELECT count(*) FROM monitoring_results").fetchone()[0] == 3
    assert not monitor.claim(db, "different-id")
    client = TestClient(app)
    assert client.get("/monitoring").json()["last_cycle"]
    assert client.get("/analytics?start=2099-01-01T00:00:00Z").json() == []
    assert len(client.get("/analytics").json()) == 3
