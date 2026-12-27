import argparse
import asyncio
import time
from datetime import datetime, timezone

import httpx
import psycopg

from database import save_results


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


async def main(*, once=False):
    table_initialized = False

    async with httpx.AsyncClient(follow_redirects=True) as client:

        while True:

            print("\n========== PULSE MONITOR ==========\n")

            # Start batch timer
            batch_start = time.perf_counter()

            # Prepare monitoring tasks
            tasks = [
                check_website(client, url)
                for url in websites
            ]

            # Execute requests concurrently
            results = await asyncio.gather(*tasks)

            # Calculate total monitoring time
            batch_end = time.perf_counter()
            total_time = (batch_end - batch_start) * 1000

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

            try:
                # Psycopg calls are synchronous, so run them off the event loop.
                await asyncio.to_thread(
                    save_results, results, initialize=not table_initialized
                )
            except psycopg.Error as error:
                code = f", SQLSTATE {error.sqlstate}" if error.sqlstate else ""
                print(f"Database write failed ({type(error).__name__}{code}). "
                      "This cycle was not saved. Check PostgreSQL and your .env settings.")
                saved = False
            else:
                table_initialized = True
                saved = True
                print(f"Saved {len(results)} results to PostgreSQL.")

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
