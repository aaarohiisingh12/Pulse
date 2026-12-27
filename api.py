import os
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import psycopg
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime

import database
from detection import analyze

load_dotenv()


@asynccontextmanager
async def lifespan(app):
    with database.connect() as connection:
        database.initialize_table(connection)
    yield


app = FastAPI(title="Pulse API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(","),
    allow_methods=["GET"],
)


@app.exception_handler(psycopg.Error)
async def database_error(request, error):
    return JSONResponse({"detail": "Monitoring data unavailable"}, status_code=503)


@app.get("/")
def home():
    return {"message": "Welcome to Pulse"}


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "Pulse API"}


Limit = Annotated[int, Query(ge=1, le=500)]
Offset = Annotated[int, Query(ge=0)]
Url = Annotated[str | None, Query(max_length=2048, pattern=r"^https?://\S+$")]


def filters(url: Url = None, start: AwareDatetime | None = None,
            end: AwareDatetime | None = None, limit: Limit = 50, offset: Offset = 0):
    if start and end and start >= end:
        raise HTTPException(422, "start must precede end")
    return dict(url=url, start=start, end=end, limit=limit, offset=offset)


@app.get("/results")
@app.get("/history")
def get_results(status: Literal["UP", "DOWN"] | None = None, options=Depends(filters)):
    return database.fetch_results(status=status, **options)


@app.get("/incidents")
def incidents(options=Depends(filters)):
    return database.fetch_results(status="DOWN", **options)


@app.get("/analytics")
def analytics(limit: Limit = 50, offset: Offset = 0):
    return database.analytics(limit, offset)


@app.get("/anomalies")
def anomalies(url: Url = None, limit: Annotated[int, Query(ge=1, le=20)] = 10,
              offset: Offset = 0):
    rows = database.query("""
        WITH sites AS (
            SELECT DISTINCT url FROM monitoring_results
            WHERE (%(url)s::text IS NULL OR url = %(url)s)
            ORDER BY url LIMIT %(limit)s OFFSET %(offset)s
        )
        SELECT sites.url, samples.* FROM sites
        LEFT JOIN LATERAL (
            SELECT timestamp, response_time FROM monitoring_results
            WHERE url = sites.url AND response_time IS NOT NULL
            ORDER BY timestamp DESC, id DESC LIMIT 300
        ) samples ON true
        ORDER BY sites.url, samples.timestamp
    """, dict(url=url, limit=limit, offset=offset))
    groups = {}
    for row in rows:
        samples = groups.setdefault(row["url"], [])
        if row["response_time"] is not None:
            samples.append(row)
    return [analyze(site, samples) for site, samples in groups.items()]
