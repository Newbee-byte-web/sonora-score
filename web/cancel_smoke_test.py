# -*- coding: utf-8 -*-
"""Real cancellation test against the local Sonora app server.

Run against a running server (default http://127.0.0.1:8765), project root:
    .venv\\Scripts\\python.exe web\\cancel_smoke_test.py
For an isolated server use --base http://127.0.0.1:8877.

It uploads the 15 s Bridge E2E clip twice: cancels the queued second job, then
cancels the first job while Transkun is actually running. It checks API
ownership, cancelled status, temp upload cleanup and activeJobs -> 0.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from auth_smoke_test import Client


ROOT = Path(__file__).resolve().parents[1]
CLIP = ROOT / "logs" / "web" / "Bridge E2E 15s.wav"
MODEL = "transkun-2+beat-this"
passed = 0
failed: list[str] = []


def check(condition: bool, label: str) -> None:
    global passed
    if condition:
        passed += 1
        print(f"[PASS] {label}", flush=True)
    else:
        failed.append(label)
        print(f"[FAIL] {label}", flush=True)


def multipart_upload(client: Client, filename: str, title: str) -> dict:
    boundary = "----SonoraCancelTest" + str(time.time_ns())
    chunks = []
    for name, value in (("model", MODEL), ("title", title), ("originalFilename", filename)):
        chunks.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode())
    chunks.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"{filename}\"\r\n"
        f"Content-Type: audio/wav\r\n\r\n".encode()
    )
    chunks.append(CLIP.read_bytes())
    chunks.append(f"\r\n--{boundary}--\r\n".encode())
    body = b"".join(chunks)
    request = urllib.request.Request(
        client.base + "/api/v1/jobs", data=body, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "Accept": "application/json"},
    )
    with client.opener.open(request, timeout=60) as response:
        return json.load(response)


def get_job(client: Client, job_id: str) -> tuple[int, dict]:
    status, body, _ = client.request("/api/v1/jobs/" + job_id)
    return status, body


def wait_job(client: Client, job_id: str, predicate, timeout: float) -> dict | None:
    deadline = time.time() + timeout
    latest = None
    while time.time() < deadline:
        status, latest = get_job(client, job_id)
        if status == 200 and predicate(latest):
            return latest
        time.sleep(0.5)
    return latest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8765")
    args = parser.parse_args()
    base = args.base.rstrip("/")
    if not CLIP.is_file():
        print("Missing test clip:", CLIP)
        return 1

    demo = Client(base)
    status, body, _ = demo.request("/api/auth/login", {"email": "demo@sonora.app", "password": "demo1234"})
    if status != 200:
        print("Demo login failed:", status, body)
        return 1

    # A second account must not see or cancel this account's job.
    other = Client(base)
    other_email = f"cancel-other-{time.time_ns()}@sonora.app"
    status, body, _ = other.request("/api/auth/register", {"name": "Other", "email": other_email, "password": "OtherPass123"})
    check(status == 201, "isolated second account registers for ownership checks")

    nonce = str(time.time_ns())
    first = multipart_upload(demo, "Cancel E2E 15s.wav", "Cancel E2E first " + nonce)
    second = multipart_upload(demo, "Cancel E2E 15s.wav", "Cancel E2E second " + nonce)
    job1, job2 = first["jobId"], second["jobId"]
    score1, score2 = first["scoreId"], second["scoreId"]
    check(first.get("ok") and first.get("status") == "queued", "first real job is queued")
    check(second.get("ok") and job2 != job1, "second real job is queued behind the first")

    status, body = get_job(other, job1)
    check(status == 404, "another account cannot read this job")
    status, body, _ = other.request("/api/v1/jobs/" + job1 + "/cancel", method="POST")
    check(status == 404, "another account cannot cancel this job")

    # Cancel the second job while it is still queued.
    status, body, _ = demo.request("/api/v1/jobs/" + job2 + "/cancel", method="POST")
    check(status == 200 and body.get("status") == "cancelled", "queued job cancellation returns cancelled immediately")
    status, queued_cancel = get_job(demo, job2)
    check(status == 200 and queued_cancel.get("status") == "cancelled", "queued cancelled job stays cancelled in job state")

    # Wait for the first real CPU job to enter Transkun, then cancel mid-process.
    running = wait_job(demo, job1, lambda j: j.get("status") == "processing" and j.get("stage") == "transkun", 150)
    check(bool(running) and running.get("stage") == "transkun", "first real job reached Transkun before cancellation")
    if running and running.get("stage") == "transkun":
        started = time.time()
        status, body, _ = demo.request("/api/v1/jobs/" + job1 + "/cancel", method="POST")
        check(status == 200 and body.get("status") == "processing", "mid-run cancel acknowledges the running job")
        cancelled = wait_job(demo, job1, lambda j: j.get("status") == "cancelled", 30)
        check(bool(cancelled) and cancelled.get("status") == "cancelled", "running job transitions to cancelled")
        check(bool(cancelled) and cancelled.get("result") is None, "cancelled job has no result")
        print(f"  cancellation settled in {time.time() - started:.2f}s", flush=True)
        status, body, _ = demo.request("/api/v1/jobs/" + job1 + "/cancel", method="POST")
        check(status == 409, "cancelling an already terminal job returns 409")
        check(not (ROOT / "dist" / "jobs" / f"{score1}.html").exists(), "cancelled job did not publish a player page")
        check(not (ROOT / "dist" / "jobs" / f"{score1}.mid").exists(), "cancelled job did not publish a MIDI file")
        time.sleep(0.7)
        status, final1 = get_job(demo, job1)
        upload_path = final1.get("uploadPath")
        check(bool(upload_path) and not (ROOT / upload_path).exists(), "cancelled job's temporary upload was removed")
    status, health, _ = demo.request("/api/v1/health")
    check(status == 200 and health.get("activeJobs") == 0, "activeJobs returns to 0 after cancellation")

    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    if failed:
        print("FAILED:", "; ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
