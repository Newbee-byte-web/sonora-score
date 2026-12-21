# -*- coding: utf-8 -*-
"""Fast unit checks for job snapshot recovery in the local Sonora worker.

This uses a temporary folder under logs/web and stubs the real transcription
function, so it doesn't run the model and never touches clean01 or official pages.
Run from the project root:
    .venv\\Scripts\\python.exe web\\job_manager_test.py
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
if str(WEB) not in sys.path:
    sys.path.insert(0, str(WEB))

import bridge_server  # noqa: E402


passed = 0
failed: list[str] = []


def check(condition: bool, label: str) -> None:
    global passed
    if condition:
        passed += 1
        print(f"[PASS] {label}")
    else:
        failed.append(label)
        print(f"[FAIL] {label}")


def make_job(job_id: str, score_id: str, status: str, title: str, upload_rel: str | None = None) -> dict:
    job = {
        "jobId": job_id, "scoreId": score_id, "status": status, "progress": 0 if status == "queued" else 44,
        "stage": status, "stageLabel": "旧任务", "createdAt": "2026-12-20T00:00:00",
        "updatedAt": "2026-12-20T00:00:00", "title": title, "artist": "",
        "sourceFilename": "recover.wav", "audioBytes": 1234, "sourceFormat": "WAV",
        "model": bridge_server.MODEL_ID, "error": None, "result": None,
        "ownerId": "u_lin", "ownerEmail": "demo@sonora.app",
        "logFile": f"logs/web/jobs/{score_id}.log",
    }
    if upload_rel:
        job["uploadPath"] = upload_rel
    return job


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="_job_manager_test_", dir=str(ROOT / "logs" / "web")))
    old_jobs_dir = bridge_server.JOBS_DIR
    old_upload_dir = bridge_server.UPLOAD_DIR
    old_transcribe = bridge_server.transcribe_job.transcribe_new_audio
    manager = None
    try:
        jobs_dir = tmp / "jobs"
        upload_dir = tmp / "uploads"
        jobs_dir.mkdir(parents=True)
        upload_dir.mkdir(parents=True)
        queued_upload = upload_dir / "queued.wav"
        queued_upload.write_bytes(b"RIFF" + b"0" * 120)
        missing_upload_rel = str((tmp / "missing.wav").relative_to(ROOT)).replace("\\", "/")

        def rel(path: Path) -> str:
            return str(path.relative_to(ROOT)).replace("\\", "/")

        q_job = make_job("job_q_1", "web_q_1", "queued", "Queued After Restart", rel(queued_upload))
        p_job = make_job("job_p_1", "web_p_1", "processing", "Interrupted Job")
        q_missing = make_job("job_q_2", "web_q_2", "queued", "Missing Upload", missing_upload_rel)
        for job in (q_job, p_job, q_missing):
            (jobs_dir / f"{job['jobId']}.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")

        bridge_server.JOBS_DIR = jobs_dir
        bridge_server.UPLOAD_DIR = upload_dir
        called = {"count": 0}

        def stub_transcribe(upload_path, title=None, score_id=None, log_path=None, progress=None, cancel_event=None, mode=None):
            called["count"] += 1
            if progress:
                progress("fake", 50, "stub stage")
            time.sleep(0.05)
            return {"scoreId": score_id, "title": title, "durationSec": 3.0, "noteCount": 1,
                    "measureCount": 1, "bpm": 60.0, "key": "C major", "playerUrl": "fake.html", "midiUrl": "fake.mid"}

        bridge_server.transcribe_job.transcribe_new_audio = stub_transcribe
        manager = bridge_server.JobManager()

        # A previous processing job must not stay stuck at 44%.
        p = manager.snapshot("job_p_1")
        check(bool(p) and p["status"] == "error" and "重启" in p.get("error", ""), "previous processing job is marked interrupted after restart")
        check(bool(p) and p.get("interrupted") is True, "interrupted job records the restart flag")

        # A queued job with its saved upload is re-enqueued and completed.
        deadline = time.time() + 4
        ready = None
        while time.time() < deadline:
            ready = manager.snapshot("job_q_1")
            if ready and ready.get("status") in ("ready", "error"):
                break
            time.sleep(0.05)
        check(bool(ready) and ready["status"] == "ready", "queued job is re-run after server restart")
        check(bool(ready) and (ready.get("result") or {}).get("title") == "Queued After Restart", "restarted queued job stores its result")
        check(called["count"] == 1, "recovery stub was called exactly once")
        cleanup_deadline = time.time() + 1
        while queued_upload.exists() and time.time() < cleanup_deadline:
            time.sleep(0.02)
        check(not queued_upload.exists(), "worker removes the temporary upload after the recovered job is ready")

        missing = manager.snapshot("job_q_2")
        check(bool(missing) and missing["status"] == "error" and "找不到" in missing.get("error", ""),
              "queued job with a missing upload is marked error, not retried forever")

        # A legitimate cancelled state survives reload untouched.
        cancelled = make_job("job_c_1", "web_c_1", "cancelled", "Cancelled Old Job")
        (jobs_dir / "job_c_1.json").write_text(json.dumps(cancelled, ensure_ascii=False), encoding="utf-8")
        manager2 = bridge_server.JobManager()
        c = manager2.snapshot("job_c_1")
        check(bool(c) and c["status"] == "cancelled", "existing terminal/cancelled records survive reload")
        manager2.stop()
        manager2 = None

        # Graceful stop must cancel the active job but keep queued uploads for next start.
        stop_jobs = tmp / "stop_jobs"
        stop_uploads = tmp / "stop_uploads"
        stop_jobs.mkdir(); stop_uploads.mkdir()
        bridge_server.JOBS_DIR = stop_jobs
        bridge_server.UPLOAD_DIR = stop_uploads
        owner = {"id": "u_lin", "email": "demo@sonora.app"}

        def slow_stub(upload_path, title=None, score_id=None, log_path=None, progress=None, cancel_event=None, mode=None):
            if progress:
                progress("fake", 22, "slow stub")
            while not (cancel_event and cancel_event.is_set()):
                time.sleep(0.01)
            raise bridge_server.transcribe_job.JobCancelled()

        bridge_server.transcribe_job.transcribe_new_audio = slow_stub
        manager3 = bridge_server.JobManager()
        j1 = manager3.create(b"RIFF" + b"0" * 120, "stop1.wav", "Stop Active", bridge_server.MODEL_ID, owner)
        wait_deadline = time.time() + 3
        while time.time() < wait_deadline:
            cur = manager3.snapshot(j1["jobId"])
            if cur and cur.get("status") == "processing":
                break
            time.sleep(0.02)
        j2 = manager3.create(b"RIFF" + b"1" * 120, "stop2.wav", "Keep Queued", bridge_server.MODEL_ID, owner)
        time.sleep(0.08)
        manager3.stop(timeout=5)
        stopped_active = manager3.snapshot(j1["jobId"])
        stopped_queued = manager3.snapshot(j2["jobId"])
        queued_upload = ROOT / stopped_queued["uploadPath"]
        check(stopped_active.get("status") == "cancelled", "graceful stop cancels the active job")
        check(stopped_queued.get("status") == "queued", "graceful stop leaves queued job queued")
        check(queued_upload.is_file(), "graceful stop preserves the queued upload for the next start")
        manager3 = None

        bridge_server.transcribe_job.transcribe_new_audio = stub_transcribe
        manager4 = bridge_server.JobManager()
        wait_deadline = time.time() + 4
        resumed2 = None
        while time.time() < wait_deadline:
            resumed2 = manager4.snapshot(j2["jobId"])
            if resumed2 and resumed2.get("status") in ("ready", "error"):
                break
            time.sleep(0.05)
        check(bool(resumed2) and resumed2.get("status") == "ready",
              "queued upload preserved by graceful stop is re-run on the next start")
        manager4.stop()
        manager4 = None
    finally:
        if manager is not None:
            manager.stop()
        bridge_server.JOBS_DIR = old_jobs_dir
        bridge_server.UPLOAD_DIR = old_upload_dir
        bridge_server.transcribe_job.transcribe_new_audio = old_transcribe
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    if failed:
        print("FAILED:", "; ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
