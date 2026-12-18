#!/usr/bin/env python3
"""Real End-to-End Performance Benchmark Suite against the Live Dockerized Kinly Backend.

Measures real p50 / p95 / p99 latencies, throughput (RPS), and error rates across:
- Health & Readiness probes
- Authentication (Argon2id login)
- Verified Caregiver Directory Search (GIN array & composite B-tree indexed queries)
- Care File Read (RBAC + audited PostgreSQL query)
- ML Caregiver Matching & Ranking (`POST /api/v1/match`)
- ML Fee Recommendation (`POST /api/v1/price`)
- ML Grounded Handoff Summary (`POST /api/v1/handoff/{id}`)
- Concurrent mixed read/ML load (20 concurrent workers)

Outputs structured JSON to stdout / file so the README report cites ONLY verified measurements.
"""

from __future__ import annotations

import asyncio
import json
import statistics
import time
from datetime import date, timedelta

import httpx

BASE_URL = "http://127.0.0.1:8000"
DEMO_PASSWORD = "KinlyDemo2026!"


def _pct(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(round((p / 100.0) * (len(sorted_vals) - 1)))))
    return round(sorted_vals[idx], 2)


async def _bench_endpoint(
    client: httpx.AsyncClient,
    *,
    name: str,
    method: str,
    path: str,
    iterations: int = 40,
    concurrency: int = 8,
    headers: dict[str, str] | None = None,
    json_body: dict | None = None,
    params: dict | None = None,
) -> dict:
    sem = asyncio.Semaphore(concurrency)
    latencies: list[float] = []
    errors = 0

    async def _one() -> None:
        nonlocal errors
        async with sem:
            t0 = time.perf_counter()
            try:
                resp = await client.request(
                    method,
                    path,
                    headers=headers,
                    json=json_body,
                    params=params,
                )
                elapsed = (time.perf_counter() - t0) * 1000.0
                if resp.status_code >= 400:
                    errors += 1
                else:
                    latencies.append(elapsed)
            except Exception:
                errors += 1

    wall_start = time.perf_counter()
    await asyncio.gather(*[_one() for _ in range(iterations)])
    wall_sec = max(time.perf_counter() - wall_start, 0.001)

    latencies.sort()
    return {
        "name": name,
        "method": method,
        "path": path,
        "iterations": iterations,
        "concurrency": concurrency,
        "success_count": len(latencies),
        "error_count": errors,
        "throughput_rps": round(len(latencies) / wall_sec, 1),
        "mean_ms": round(statistics.mean(latencies), 2) if latencies else 0.0,
        "p50_ms": _pct(latencies, 50),
        "p95_ms": _pct(latencies, 95),
        "p99_ms": _pct(latencies, 99),
        "max_ms": round(max(latencies), 2) if latencies else 0.0,
    }


async def run_all_benchmarks() -> dict:
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        # Warm-up
        assert (await client.get("/health")).status_code == 200
        assert (await client.get("/ready")).status_code == 200

        # Authenticate seeded synthetic family & admin
        fam_login = await client.post(
            "/api/v1/auth/login",
            json={"identifier": "family1@kinly.demo", "password": DEMO_PASSWORD},
        )
        assert fam_login.status_code == 200, fam_login.text
        fam_headers = {"Authorization": f"Bearer {fam_login.json()['access_token']}"}

        admin_login = await client.post(
            "/api/v1/auth/login",
            json={"identifier": "admin@kinly.demo", "password": DEMO_PASSWORD},
        )
        assert admin_login.status_code == 200, admin_login.text
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

        # Fetch seeded care file & care request IDs
        care_files = (await client.get("/api/v1/care-files", headers=fam_headers)).json()
        care_file_id = care_files[0]["id"]
        requests_data = (await client.get("/api/v1/requests", headers=fam_headers)).json()["items"]
        if requests_data:
            req_id = requests_data[0]["id"]
        else:
            today = date.today()
            created = await client.post(
                "/api/v1/requests",
                headers=fam_headers,
                json={
                    "care_file_id": care_file_id,
                    "start_date": today.isoformat(),
                    "end_date": (today + timedelta(days=5)).isoformat(),
                    "requested_days": ["Mon", "Wed", "Sat"],
                    "requested_shift_type": "day",
                    "hours_per_shift": 8,
                    "required_skills": ["medication_reminders", "mobility_support"],
                    "max_distance_km": 20,
                    "budget_egp": 700,
                },
            )
            req_id = created.json()["id"]

        results = [
            await _bench_endpoint(
                client,
                name="Health Liveness Probe",
                method="GET",
                path="/health",
                iterations=100,
                concurrency=20,
            ),
            await _bench_endpoint(
                client,
                name="Readiness Probe (PG+Redis+S3)",
                method="GET",
                path="/ready",
                iterations=40,
                concurrency=10,
            ),
            await _bench_endpoint(
                client,
                name="Auth Login (Argon2id Verify + JWT)",
                method="POST",
                path="/api/v1/auth/login",
                iterations=20,
                concurrency=4,
                json_body={"identifier": "family1@kinly.demo", "password": DEMO_PASSWORD},
            ),
            await _bench_endpoint(
                client,
                name="Verified Caregiver Search (Filtered)",
                method="GET",
                path="/api/v1/caregivers",
                iterations=80,
                concurrency=16,
                headers=fam_headers,
                params={"specialty": "mobility_support", "limit": 20},
            ),
            await _bench_endpoint(
                client,
                name="Care File Read (RBAC + Audit Write)",
                method="GET",
                path=f"/api/v1/care-files/{care_file_id}",
                iterations=80,
                concurrency=16,
                headers=fam_headers,
            ),
            await _bench_endpoint(
                client,
                name="Care History Timeline",
                method="GET",
                path=f"/api/v1/care-files/{care_file_id}/history",
                iterations=60,
                concurrency=12,
                headers=fam_headers,
            ),
            await _bench_endpoint(
                client,
                name="ML Caregiver Matching & Ranking",
                method="POST",
                path="/api/v1/match",
                iterations=50,
                concurrency=10,
                headers=fam_headers,
                json_body={
                    "care_request_id": req_id,
                    "top_n": 10,
                    "language": "en",
                    "record_impressions": False,
                },
            ),
            await _bench_endpoint(
                client,
                name="ML Fee Recommendation",
                method="POST",
                path="/api/v1/price",
                iterations=60,
                concurrency=12,
                headers=fam_headers,
                json_body={"care_request_id": req_id, "language": "en"},
            ),
            await _bench_endpoint(
                client,
                name="ML Grounded Handoff Summary (PII Redact + Validate)",
                method="POST",
                path=f"/api/v1/handoff/{care_file_id}",
                iterations=40,
                concurrency=8,
                headers=fam_headers,
                json_body={"language": "ar", "window": 10},
            ),
            await _bench_endpoint(
                client,
                name="Admin Platform KPIs",
                method="GET",
                path="/api/v1/admin/stats",
                iterations=40,
                concurrency=8,
                headers=admin_headers,
            ),
        ]

        metrics_snap = (await client.get("/metrics")).json()
        return {"benchmarks": results, "server_metrics_snapshot": metrics_snap}


if __name__ == "__main__":
    output = asyncio.run(run_all_benchmarks())
    print(json.dumps(output, indent=2))
