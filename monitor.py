import argparse
import asyncio
import time
import os
import uuid
from urllib.parse import urlsplit
from datetime import datetime, timezone

import httpx
import psycopg

import database
import alerts
from targets import normalize, verified, public_address, pinned_status


websites = [
    "https://saarohi.vercel.app",
    "https://example.com",
    "https://www.python.org"
]


async def check_website(client, url):

    timestamp = datetime.now(timezone.utc).isoformat()

    try:
        # Start timer
        start = time.perf_counter()

        # Send HTTP request
        response = await client.get(url, timeout=5)

        # Calculate response time
        end = time.perf_counter()
        elapsed_time = (end - start) * 1000

        # Check availability
        if response.is_success:
            status = "UP"
        else:
            status = "DOWN"

        # Classify performance
        if elapsed_time < 200:
            performance = "FAST"
        elif elapsed_time <= 500:
            performance = "MODERATE"
        else:
            performance = "SLOW"

        return {
            "url": url,
            "timestamp": timestamp,
            "status_code": response.status_code,
            "response_time": round(elapsed_time, 2),
            "status": status,
            "performance": performance,
            "error": None
        }

    except httpx.RequestError as error:
        return {
            "url": url,
            "timestamp": timestamp,
            "status_code": None,
            "response_time": None,
            "status": "DOWN",
            "performance": None,
            "error": str(error) or type(error).__name__
        }


async def check_private(row):
    ident, owner, url = row
    host = urlsplit(normalize(url)).hostname
    if not await asyncio.to_thread(verified, owner, host):
        return ident, "UNVERIFIED", None
    start = time.perf_counter()
    try:
        address = await asyncio.to_thread(public_address, host)
        code = await asyncio.wait_for(pinned_status(url, address), timeout=8)
        elapsed = round((time.perf_counter() - start) * 1000, 2)
        return ident, "UP" if 200 <= code < 300 else "DOWN", elapsed
    except (httpx.HTTPError, OSError, ValueError, asyncio.TimeoutError):
        return ident, "DOWN", None


async def public_checks(client):
    batch_start = time.perf_counter()
    results = await asyncio.gather(*(check_website(client, url) for url in websites))
    total_time = (time.perf_counter() - batch_start) * 1000
    # Display results
    for result in results:

        print(f"Website: {result['url']}")
        print(f"Timestamp: {result['timestamp']}")
        print(f"Status: {result['status']}")
        print(f"Status Code: {result['status_code']}")

        if result["error"]:
            print(f"Error: {result['error']}")
        else:
            print(f"Response Time: {result['response_time']} ms")
            print(f"Performance: {result['performance']}")

        print("-" * 40)

    print(f"Total monitoring time: {total_time:.2f} ms")

    return results


def claim(conn, run_id):
    # A transaction-level lock also works through Neon transaction pooling.
    if not conn.execute("SELECT pg_try_advisory_xact_lock(78421931)").fetchone()[0]:
        return False
    return not conn.execute("""
        SELECT 1 FROM monitor_cycles WHERE run_id=%s
        OR completed > now() - interval '45 seconds' LIMIT 1
    """, (run_id,)).fetchone()


async def cycle(client):
    run_id = os.getenv("PULSE_RUN_ID") or str(uuid.uuid4())
    results = None
    try:
        with database.connect() as conn:
            database.initialize_table(conn)
            if not claim(conn, run_id):
                print("Skipped overlapping, recent or repeated cycle.")
                return True
            targets = conn.execute(
                "SELECT id, owner, url FROM private_monitors WHERE active"
            ).fetchall()
            results, private = await asyncio.gather(
                public_checks(client), asyncio.gather(*(check_private(row) for row in targets))
            )
            database.insert_results(conn, results)
            for row in results:
                alerts.record(conn, row["url"], row["status"])
            for ident, status, latency in private:
                updated = conn.execute("""
                    UPDATE private_monitors SET last_check=clock_timestamp(),
                        status=%s, response_time=%s WHERE id=%s AND active
                """, (status, latency, ident)).rowcount
                if updated and status != "UNVERIFIED":
                    alerts.record(conn, f"Private monitor #{ident}", status)
            conn.execute("INSERT INTO monitor_cycles(run_id) VALUES (%s)", (run_id,))
        print(f"Saved {len(results)} public checks.")
    except psycopg.Error:
        if results is None:
            await public_checks(client)
        print("Database unavailable or transaction failed. Check database settings.")
        return False

    if alerts.configured():
        try:
            with database.connect() as conn:
                alerts.deliver(conn)
        except psycopg.Error:
            print("Notification delivery pending.")
    return True


async def main(*, once=False):
    async with httpx.AsyncClient(follow_redirects=True) as client:
        while True:
            print("========== PULSE MONITOR ==========")
            saved = await cycle(client)
            if once:
                return saved
            print("Waiting 60 seconds...")
            await asyncio.sleep(60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Monitor websites and save the results.")
    parser.add_argument("--once", action="store_true", help="Run one monitoring cycle.")
    args = parser.parse_args()
    try:
        saved = asyncio.run(main(once=args.once))
        raise SystemExit(0 if saved else 1)
    except KeyboardInterrupt:
        print("\nMonitoring stopped.")
