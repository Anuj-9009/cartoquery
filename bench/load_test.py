"""Concurrent load & latency benchmark for CartoQuery spatial query pipeline."""

from __future__ import annotations

import asyncio
import os
import sys
import time
import httpx

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.main import app, query_cache, rate_limiter

PROMPTS = [
    "Map flood-risk corridors with a 1.5 km buffer around rivers in Bhubaneswar and evaluate nearby hospitals and shelters",
    "Analyze EV charging hubs within 1200m of metro transit stations in Noida with density grid",
    "Show parks and green corridors with 1 km buffers around transit stations in Bengaluru",
    "Generate a 2 km Yamuna river buffer in New Delhi and measure distance to hospitals",
    "Bhubaneswar hospitals density grid across the city",
    "Noida sector 24 emergency shelters near parks 800m buffer",
]


async def run_benchmark(total_requests: int = 240, concurrency: int = 24) -> None:
    query_cache.clear()
    rate_limiter._buckets.clear()
    rate_limiter.capacity = 10_000.0

    transport = httpx.ASGITransport(app=app)
    latencies_ms = []
    cache_hits = 0
    errors = 0
    sem = asyncio.Semaphore(concurrency)

    async with httpx.AsyncClient(transport=transport, base_url="http://cartoquery.local") as client:
        async def worker(idx: int):
            nonlocal cache_hits, errors
            prompt = PROMPTS[idx % len(PROMPTS)]
            async with sem:
                t0 = time.perf_counter()
                r = await client.post("/api/query", json={"prompt": prompt}, headers={"X-Client-Id": f"worker-{idx % concurrency}"})
                dt = (time.perf_counter() - t0) * 1000.0
                if r.status_code == 200:
                    latencies_ms.append(dt)
                    if r.json()["trace"]["cache_hit"]:
                        cache_hits += 1
                else:
                    errors += 1

        t_start = time.perf_counter()
        await asyncio.gather(*(worker(i) for i in range(total_requests)))
        elapsed = time.perf_counter() - t_start

    latencies_ms.sort()
    n = len(latencies_ms)
    p50 = latencies_ms[int(0.50 * (n - 1))]
    p95 = latencies_ms[int(0.95 * (n - 1))]
    p99 = latencies_ms[int(0.99 * (n - 1))]
    rps = total_requests / elapsed

    print(f"Total requests : {total_requests} (concurrency={concurrency}, errors={errors})")
    print(f"Elapsed time   : {elapsed:.3f} s")
    print(f"Throughput     : {rps:.1f} req/s")
    print(f"Latency p50    : {p50:.2f} ms")
    print(f"Latency p95    : {p95:.2f} ms")
    print(f"Latency p99    : {p99:.2f} ms")
    print(f"Cache hit rate : {(cache_hits / max(1, n)) * 100:.1f}% ({cache_hits}/{n})")


if __name__ == "__main__":
    asyncio.run(run_benchmark())
