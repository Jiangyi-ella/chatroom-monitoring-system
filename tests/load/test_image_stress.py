"""Image flow stress test example.

Run (after starting FastAPI):
    pytest -s tests/load/test_image_stress.py
"""

import asyncio
import time

import httpx
import pytest


BASE_URL = "http://127.0.0.1:8000"
CONCURRENCY = 50
TOTAL_REQUESTS = 500


async def _one_request(client: httpx.AsyncClient, idx: int) -> int:
    payload = {"image_uri": f"file://load_test_{idx}.jpg"}
    resp = await client.post(f"{BASE_URL}/review/text/image", json=payload, timeout=10)
    return resp.status_code


@pytest.mark.skip(reason="Manual stress test example; requires running backend service.")
@pytest.mark.asyncio
async def test_image_stream_pressure():
    sem = asyncio.Semaphore(CONCURRENCY)

    async def worker(client: httpx.AsyncClient, idx: int):
        async with sem:
            return await _one_request(client, idx)

    start = time.perf_counter()
    async with httpx.AsyncClient() as client:
        tasks = [worker(client, i) for i in range(TOTAL_REQUESTS)]
        results = await asyncio.gather(*tasks)
    elapsed = time.perf_counter() - start

    success = sum(1 for code in results if code == 200)
    qps = TOTAL_REQUESTS / elapsed

    print(f"total={TOTAL_REQUESTS}, success={success}, elapsed={elapsed:.2f}s, qps={qps:.2f}")
    assert success / TOTAL_REQUESTS >= 0.99
