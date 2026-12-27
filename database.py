import os
from psycopg.rows import dict_row
from pathlib import Path

import psycopg
from dotenv import load_dotenv


def connect():
    """Open a PostgreSQL connection using the PG settings in .env."""
    load_dotenv(Path(__file__).with_name(".env"))
    return psycopg.connect(os.getenv("DATABASE_URL", ""), connect_timeout=10)


def initialize_table(connection):
    """Create the results table if it does not already exist."""
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS monitoring_results (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            url TEXT NOT NULL,
            timestamp TIMESTAMPTZ NOT NULL,
            status_code SMALLINT,
            response_time DOUBLE PRECISION,
            status TEXT NOT NULL CHECK (status IN ('UP', 'DOWN')),
            performance TEXT CHECK (performance IN ('FAST', 'MODERATE', 'SLOW')),
            error TEXT
        )
        """
    )


    connection.execute("""
        CREATE TABLE IF NOT EXISTS monitor_cycles (
            run_id text PRIMARY KEY, completed timestamptz NOT NULL DEFAULT clock_timestamp()
        );
        CREATE TABLE IF NOT EXISTS private_monitors (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, owner text NOT NULL,
            url text NOT NULL, active boolean NOT NULL DEFAULT true,
            last_check timestamptz, status text, response_time float8
        );
        CREATE UNIQUE INDEX IF NOT EXISTS active_target ON private_monitors(owner,url) WHERE active;
        CREATE TABLE IF NOT EXISTS request_limits (
            owner text PRIMARY KEY, minute timestamptz, requests integer
        );
        CREATE TABLE IF NOT EXISTS incident_state (
            target text PRIMARY KEY, failures integer NOT NULL, opened boolean NOT NULL
        );
        CREATE TABLE IF NOT EXISTS notifications (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            target text NOT NULL, event text NOT NULL,
            created timestamptz DEFAULT now(), sent timestamptz
        )
    """)


def insert_results(connection, results):
    """Insert all results in the current transaction."""
    with connection.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO monitoring_results
                (url, timestamp, status_code, response_time, status, performance, error)
            VALUES
                (%(url)s, %(timestamp)s, %(status_code)s, %(response_time)s,
                 %(status)s, %(performance)s, %(error)s)
            """,
            results,
        )


def save_results(results, *, initialize=False):
    """Commit one cycle as a batch, or roll it back if a database error occurs."""
    with connect() as connection:
        if initialize:
            initialize_table(connection)
        insert_results(connection, results)


def query(sql, parameters):
    with connect() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(sql, parameters)
            return cursor.fetchall()


def fetch_results(limit=50, offset=0, url=None, start=None, end=None, status=None):
    return query("""
        SELECT * FROM monitoring_results
        WHERE (%(url)s::text IS NULL OR url = %(url)s)
          AND (%(status)s::text IS NULL OR status = %(status)s)
          AND (%(start)s::timestamptz IS NULL OR timestamp >= %(start)s)
          AND (%(end)s::timestamptz IS NULL OR timestamp < %(end)s)
        ORDER BY timestamp DESC, id DESC LIMIT %(limit)s OFFSET %(offset)s
    """, locals())


def analytics(limit, offset, start=None):
    return query("""
        SELECT url, count(*) AS checks, count(response_time) AS timed,
               count(*) FILTER (WHERE status='DOWN') AS failures,
               100::float8 * count(*) FILTER (WHERE status='UP') / count(*) AS uptime,
               avg(response_time) AS average, min(response_time) AS minimum,
               max(response_time) AS maximum,
               percentile_cont(0.95) WITHIN GROUP (ORDER BY response_time) AS p95,
               max(timestamp) AS last_check,
               (array_agg(status ORDER BY timestamp DESC, id DESC))[1] AS status
        FROM monitoring_results WHERE %s::timestamptz IS NULL OR timestamp >= %s::timestamptz
        GROUP BY url ORDER BY url LIMIT %s OFFSET %s
    """, (start, start, limit, offset))
