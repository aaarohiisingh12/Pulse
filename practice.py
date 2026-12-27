import asyncio
import time

async def task(name, seconds):
    print(f"{name} started")
    await asyncio.sleep(seconds)
    print(f"{name} finished")


async def main():
    start = time.perf_counter()

    await asyncio.gather(
        task("A", 2),
        task("B", 3),
        task("C", 4)
    )

    end = time.perf_counter()

    print(f"Total time: {end - start:.2f} seconds")


asyncio.run(main())