# -*- coding: utf-8 -*-
"""Sonora local app server: static front-end + accounts + one CPU transcription worker.

Usage (from project root):
    .venv\\Scripts\\python.exe web\\bridge_server.py
    # open http://127.0.0.1:8765/web/

The same process (stdlib ThreadingHTTPServer) serves:
- `/web/` and `/dist/` static files (whitelisted folders only);
- `/api/auth/*` real accounts (SQLite) with PBKDF2 passwords + HttpOnly cookies;
- `/api/scores` per-user library sync;
- `/api/v1/*` the local Transkun + Beat This! transcription job queue.

It is still a local-first service: default bind 127.0.0.1, one CPU worker, no email/OAuth.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import math
import os
import queue
import re
import secrets
import shutil
import sys
import threading
import time
import traceback
import webbrowser
from datetime import datetime
from email.parser import BytesParser
from email.policy import default as DEFAULT_EMAIL_POLICY
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from auth_service import AuthError, AuthService, SESSION_TTL_SECONDS
import environment_check
import engine_status
import engine_repair
import transcribe_job


ROOT = Path(__file__).resolve().parents[1]
JOBS_DIR = ROOT / "logs" / "web" / "jobs"
UPLOAD_DIR = ROOT / "logs" / "web" / "uploads"
DB_PATH = ROOT / "logs" / "web" / "sonora.sqlite3"
SERVICE_NAME = "sonora-local-bridge"
SERVICE_VERSION = "0.12.4"
MODEL_ID = "transkun-2+beat-this"
MAX_UPLOAD_BYTES = 320 * 1024 * 1024
MAX_AUDIO_SECONDS = transcribe_job.MAX_DURATION_SECONDS
MAX_ACTIVE_JOBS_PER_USER = 3
MAX_ACTIVE_JOBS_TOTAL = 12
ALLOWED_EXTENSIONS = transcribe_job.ALLOWED_EXTENSIONS
STATIC_PREFIXES = ("/web/", "/dist/")


def portable_profile() -> str:
    return os.environ.get("SONORA_PORTABLE_PROFILE", "").strip().lower()


def portable_piano_only() -> bool:
    return portable_profile() == "piano"
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}
MIME_OVERRIDES = {
    ".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8", ".md": "text/markdown; charset=utf-8",
    ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".wav": "audio/wav", ".mp3": "audio/mpeg", ".mid": "audio/midi", ".midi": "audio/midi",
}


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


class JobManager:
    """In-memory job table with one worker and disk snapshots for restart visibility."""

    def __init__(self):
        self.lock = threading.RLock()
        self.jobs: dict[str, dict] = {}
        self.q: queue.Queue[tuple[str, str]] = queue.Queue()
        self.cancel_events: dict[str, threading.Event] = {}
        self.stopping = False
        JOBS_DIR.mkdir(parents=True, exist_ok=True)
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        self._load_persisted()
        self.worker = threading.Thread(target=self._worker, name="sonora-transcription-worker", daemon=True)
        self.worker.start()

    def _persist_locked(self, job: dict) -> None:
        path = JOBS_DIR / f"{job['jobId']}.json"
        try:
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(job, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            tmp.replace(path)
        except OSError:
            pass

    def _load_persisted(self):
        """Load previous job records. Queued jobs can resume; mid-run jobs are marked interrupted."""
        upload_root = UPLOAD_DIR.resolve()
        keep_uploads: set[str] = set()

        def upload_file(job: dict) -> Path | None:
            rel = job.get("uploadPath") or ""
            if not rel:
                return None
            candidate = (ROOT / rel).resolve()
            return candidate if candidate.is_file() and candidate.is_relative_to(upload_root) else None

        for path in sorted(JOBS_DIR.glob("job_*.json")):
            try:
                job = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            job_id = job.get("jobId")
            if not job_id:
                continue
            self.jobs[job_id] = job
            status = job.get("status")
            if status == "queued":
                upload = upload_file(job)
                if upload is not None:
                    keep_uploads.add(str(upload))
                    job.update(stageLabel="服务重启后已重新排队", updatedAt=now_iso(), resumedAfterRestart=True)
                    self.q.put((job_id, str(upload)))
                else:
                    job.update(status="error", stage="error", stageLabel="转谱中断",
                               error="服务重启且找不到待处理的上传文件，请重新提交。",
                               interrupted=True, finishedAt=now_iso(), updatedAt=now_iso())
                self._persist_locked(job)
            elif status == "processing":
                upload = upload_file(job)
                if upload is not None:
                    try:
                        upload.unlink()
                    except OSError:
                        pass
                job.update(status="error", stage="error", stageLabel="转谱中断",
                           error="转谱服务在任务运行时重启，任务已中断。请回到工作台重新提交。",
                           interrupted=True, finishedAt=now_iso(), updatedAt=now_iso())
                self._persist_locked(job)
            else:
                # Terminal jobs don't need their upload scratch copy anymore.
                upload = upload_file(job)
                if upload is not None:
                    try:
                        upload.unlink()
                    except OSError:
                        pass

        # Remove upload scratch files left behind by a hard process death.
        try:
            for leftover in upload_root.iterdir():
                if leftover.is_file() and str(leftover) not in keep_uploads:
                    leftover.unlink(missing_ok=True)
        except OSError:
            pass

    def _update(self, job_id: str, **fields) -> None:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return
            job.update(fields)
            job["updatedAt"] = now_iso()
            self._persist_locked(job)

    def snapshot(self, job_id: str) -> dict | None:
        with self.lock:
            job = self.jobs.get(job_id)
            return json.loads(json.dumps(job, ensure_ascii=False)) if job else None

    def list(self, user: dict | None = None, limit: int = 20) -> list[dict]:
        with self.lock:
            rows = list(self.jobs.values())
            if user is not None:
                rows = [j for j in rows if j.get("ownerId") == user.get("id") or
                        (not j.get("ownerId") and j.get("ownerEmail") == user.get("email"))]
            rows = sorted(rows, key=lambda j: j.get("createdAt", ""), reverse=True)[:limit]
            return [json.loads(json.dumps({k: v for k, v in job.items() if k != "result"}, ensure_ascii=False))
                    for job in rows]

    def active_count(self) -> int:
        with self.lock:
            return sum(1 for j in self.jobs.values() if j.get("status") in ("queued", "processing"))

    def create(self, upload_bytes: bytes, filename: str, title: str, model: str, owner: dict,
               transcription_mode: str = "piano", start_seconds: float | None = None,
               end_seconds: float | None = None) -> dict:
        if model != MODEL_ID:
            raise ValueError("不支持的模型：" + model)
        transcription_mode = str(transcription_mode or "piano").strip().lower()
        if transcription_mode not in transcribe_job.TRANSCRIPTION_MODES:
            raise ValueError("不支持的转谱模式：" + transcription_mode)
        if portable_piano_only() and transcription_mode != "piano":
            raise ValueError("这是离线钢琴便携包，只包含钢琴转谱引擎；吉他转谱请使用完整版。")
        safe_name = Path(filename or "upload.wav").name
        ext = Path(safe_name).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            ext = ".wav"
        with self.lock:
            active = [j for j in self.jobs.values() if j.get("status") in ("queued", "processing")]
            if sum(1 for j in active if j.get("ownerId") == owner.get("id")) >= MAX_ACTIVE_JOBS_PER_USER:
                raise ValueError(f"每个账号最多同时保留 {MAX_ACTIVE_JOBS_PER_USER} 个排队或转谱中的任务，请等待完成或取消后再试。")
            if len(active) >= MAX_ACTIVE_JOBS_TOTAL:
                raise ValueError(f"本机转谱队列已满（{MAX_ACTIVE_JOBS_TOTAL} 个），请稍后再试。")
            for _ in range(10):
                job_id = "job_" + datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + secrets.token_hex(3)
                if job_id not in self.jobs:
                    break
            score_id = transcribe_job.new_score_id()
            while (ROOT / "曲目" / score_id).exists():
                score_id = transcribe_job.new_score_id()
        upload_path = UPLOAD_DIR / (job_id + ext)
        upload_path.write_bytes(upload_bytes)
        display_title = (title or "").strip()[:80] or Path(safe_name).stem[:80] or "Untitled"
        job = {
            "jobId": job_id, "scoreId": score_id, "status": "queued", "progress": 0,
            "stage": "queued", "stageLabel": "已排队，等待转谱槽位",
            "createdAt": now_iso(), "updatedAt": now_iso(),
            "title": display_title, "artist": "", "sourceFilename": safe_name,
            "audioBytes": len(upload_bytes), "sourceFormat": ext.lstrip(".").upper(),
            "model": model, "transcriptionMode": transcription_mode, "error": None, "result": None,
            "startSeconds": start_seconds, "endSeconds": end_seconds,
            "ownerId": owner.get("id"), "ownerEmail": owner.get("email"),
            "uploadPath": str(upload_path.relative_to(ROOT)).replace("\\", "/"),
            "logFile": f"logs/web/jobs/{score_id}.log",
        }
        with self.lock:
            self.jobs[job_id] = job
            self._persist_locked(job)
        self.q.put((job_id, str(upload_path)))
        return job

    def cancel(self, job_id: str, user: dict | None = None) -> tuple[str, dict | None]:
        """Mark queued jobs cancelled, or request cancellation of the current subprocess."""
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return "not_found", None
            if user is not None and job.get("ownerId") != user.get("id"):
                return "not_found", None
            status = job.get("status")
            if status in ("ready", "error", "cancelled"):
                return "terminal", json.loads(json.dumps(job, ensure_ascii=False))
            if status == "queued":
                job.update(status="cancelled", stage="cancelled", stageLabel="已取消",
                           finishedAt=now_iso(), cancelRequestedAt=now_iso(), updatedAt=now_iso())
                self._persist_locked(job)
                return "cancelled", json.loads(json.dumps(job, ensure_ascii=False))
            if status == "processing":
                if not job.get("cancelRequestedAt"):
                    job.update(cancelRequestedAt=now_iso(), stageLabel="正在取消…", updatedAt=now_iso())
                    self._persist_locked(job)
                event = self.cancel_events.get(job_id)
                if event:
                    event.set()
                return "cancelling", json.loads(json.dumps(job, ensure_ascii=False))
            return "unknown", json.loads(json.dumps(job, ensure_ascii=False))

    def _worker(self):
        while True:
            item = self.q.get()
            if item is None:
                self.q.task_done()
                break
            job_id, upload_path = item
            cleanup_upload = True
            job_mode = "piano"
            last_stage = {"code": "queued"}
            try:
                with self.lock:
                    job = self.jobs.get(job_id)
                    stopping = self.stopping
                if stopping:
                    # Leave persisted queued jobs for the next server start.
                    cleanup_upload = False
                    continue
                if not job or job.get("status") != "queued":
                    continue
                event = threading.Event()
                with self.lock:
                    self.cancel_events[job_id] = event
                self._update(job_id, status="processing", stage="starting", progress=2,
                             stageLabel="正在启动转谱任务", startedAt=now_iso())
                title = job.get("title") or "Untitled"
                score_id = job["scoreId"]
                job_mode = job.get("transcriptionMode") or "piano"
                log_path = ROOT / "logs" / "web" / "jobs" / f"{score_id}.log"

                def progress(stage: str, percent: int, label: str):
                    last_stage["code"] = stage
                    self._update(job_id, status="processing", stage=stage,
                                 progress=int(percent), stageLabel=label)

                result = transcribe_job.transcribe_new_audio(
                    upload_path, title=title, score_id=score_id,
                    log_path=log_path, progress=progress, cancel_event=event,
                    mode=job_mode,
                    start_seconds=job.get("startSeconds"),
                    end_seconds=job.get("endSeconds"),
                )
                if isinstance(result.get("report"), dict):
                    result["report"]["sourceFilename"] = job.get("sourceFilename") or ""
                    result["report"]["sourceFormat"] = job.get("sourceFormat") or ""
                self._update(job_id, status="ready", stage="done", progress=100,
                             stageLabel="转谱完成", result=result, finishedAt=now_iso(),
                             error=None, failure=None)
            except transcribe_job.JobCancelled:
                self._update(job_id, status="cancelled", stage="cancelled",
                             stageLabel="已取消", finishedAt=now_iso(), error=None, failure=None)
            except transcribe_job.JobError as exc:
                failure = transcribe_job.explain_job_failure(str(exc), last_stage.get("code", "unknown"), job_mode)
                self._update(job_id, status="error", stage="error", error=str(exc), failure=failure,
                             stageLabel="转谱失败", finishedAt=now_iso())
            except Exception as exc:  # defensive: worker must survive one failed job
                traceback.print_exc()
                failure = transcribe_job.explain_job_failure(f"内部错误：{exc}", last_stage.get("code", "unknown"), job_mode)
                self._update(job_id, status="error", stage="error", error=f"内部错误：{exc}",
                             failure=failure, stageLabel="转谱失败", finishedAt=now_iso())
            finally:
                with self.lock:
                    self.cancel_events.pop(job_id, None)
                if cleanup_upload:
                    try:
                        Path(upload_path).unlink(missing_ok=True)
                    except OSError:
                        pass
                self.q.task_done()

    def stop(self, timeout: float = 8.0) -> None:
        """Ask the worker to stop; terminate the active subprocess, keep queued jobs for restart."""
        with self.lock:
            self.stopping = True
            events = list(self.cancel_events.values())
        for event in events:
            event.set()
        self.q.put(None)
        self.worker.join(timeout=timeout)


def _configured_extra_origins() -> set[str]:
    return {o.strip().rstrip("/") for o in os.environ.get("SONORA_ALLOWED_ORIGINS", "").split(",") if o.strip()}


def make_handler(manager: JobManager, token: str, auth: AuthService, static_root: Path = ROOT,
                 static_enabled: bool = True):
    repair_manager = engine_repair.EngineRepairManager()

    class Handler(BaseHTTPRequestHandler):
        server_version = "SonoraApp/0.12.4"
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            print(f"[sonora] {self.address_string()} {fmt % args}", flush=True)

        # ---------- response helpers ----------
        def _origin_allowed(self, origin: str) -> bool:
            """Allow same-origin, loopback app origins and an optional explicit allowlist."""
            if not origin:
                return False
            try:
                parsed = urlparse(origin)
                if parsed.scheme not in ("http", "https"):
                    return False
                host = urlparse("//" + (self.headers.get("Host") or ""))
                if parsed.netloc.lower() == host.netloc.lower():
                    return True
                loop = {"127.0.0.1", "localhost", "::1"}
                if parsed.hostname in loop and host.hostname in loop and parsed.port == host.port:
                    return True
                # Compatibility with the old static preview on 4321 + bridge on 8765.
                if parsed.scheme == "http" and parsed.hostname in loop and parsed.port == 4321:
                    return True
                return origin.rstrip("/") in _configured_extra_origins()
            except Exception:
                return False

        def _cors(self):
            origin = self.headers.get("Origin") or ""
            if origin and self._origin_allowed(origin):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Credentials", "true")
                self.send_header("Vary", "Origin")
            elif not origin:
                self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")
            self.send_header("Access-Control-Max-Age", "600")

        def _json(self, status: int, data: dict, extra_headers: list[tuple[str, str]] | None = None):
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra_headers or []):
                self.send_header(k, v)
            self._cors()
            self.end_headers()
            self.wfile.write(body)

        def _error(self, status: int, message: str):
            self._json(status, {"ok": False, "error": message})

        def _origin_ok(self) -> bool:
            origin = self.headers.get("Origin") or ""
            return not origin or self._origin_allowed(origin)

        def _has_bearer(self) -> bool:
            if not token:
                return True
            if self.headers.get("Authorization", "") == "Bearer " + token:
                return True
            # A signed-in browser session is enough when an optional bridge token is configured.
            return self._current_user() is not None

        # ---------- session helpers ----------
        def _session_token(self) -> str | None:
            raw = self.headers.get("Cookie") or ""
            if not raw:
                return None
            cookie = SimpleCookie()
            try:
                cookie.load(raw)
            except Exception:
                return None
            m = cookie.get("sonora_session")
            return m.value if m else None

        def _current_user(self) -> dict | None:
            return auth.get_session_user(self._session_token())

        def _require_user(self) -> dict | None:
            user = self._current_user()
            if not user:
                self._error(401, "需要登录后才能使用这个接口。")
                return None
            return user

        def _cookie_for(self, token_value: str, max_age: int) -> str:
            secure = "; Secure" if (self.headers.get("X-Forwarded-Proto") or "").lower() == "https" else ""
            return f"sonora_session={token_value}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}{secure}"

        # ---------- JSON body ----------
        def _read_json_body(self, limit: int = 64 * 1024) -> dict:
            try:
                length = int(self.headers.get("Content-Length", "0") or 0)
            except ValueError:
                raise ValueError("Content-Length 不合法。")
            if length <= 0:
                raise ValueError("请求体为空。")
            if length > limit:
                raise ValueError("请求体太大。")
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw.decode("utf-8"))
            except Exception:
                raise ValueError("请求体必须是 JSON。")
            if not isinstance(data, dict):
                raise ValueError("请求体必须是 JSON 对象。")
            return data

        # ---------- static files ----------
        def _serve_static(self, path: str) -> bool:
            if path in ("/", "/web"):
                self.send_response(302)
                self.send_header("Location", "/web/")
                self.send_header("Content-Length", "0")
                self._cors()
                self.end_headers()
                return True
            if path == "/favicon.ico":
                target = static_root / "favicon.ico"
                if not target.is_file():
                    self.send_response(204)
                    self.send_header("Content-Length", "0")
                    self._cors()
                    self.end_headers()
                    return True
            elif not path.startswith(STATIC_PREFIXES):
                return False
            else:
                target = (static_root / unquote(path).lstrip("/")).resolve()
                if not (target.is_relative_to((static_root / "web").resolve())
                        or target.is_relative_to((static_root / "dist").resolve())):
                    return False
            if target.is_dir():
                target = target / "index.html"
            if not target.is_file():
                return False
            data = target.read_bytes()
            ctype = MIME_OVERRIDES.get(target.suffix.lower()) or mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            for k, v in SECURITY_HEADERS.items():
                self.send_header(k, v)
            self._cors()
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return True

        # ---------- OPTIONS ----------
        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self._cors()
            self.end_headers()

        # ---------- GET ----------
        def do_GET(self):
            parsed_path = urlparse(self.path).path
            path = parsed_path.rstrip("/") or "/"
            if not path.startswith("/api/"):
                if static_enabled and self._serve_static(parsed_path):
                    return
                self.send_error(404, "Not found")
                return

            if path == "/api/auth/me":
                user = self._current_user()
                if not user:
                    self._error(401, "未登录或会话已过期。")
                    return
                self._json(200, {"ok": True, "user": user})
                return

            if not self._has_bearer():
                self._error(401, "需要有效的 API 密钥。")
                return

            if path == "/api/scores":
                user = self._require_user()
                if not user:
                    return
                self._json(200, {"ok": True, "scores": auth.list_scores(user)})
                return

            if path == "/api/v1/health":
                engine_snapshot = engine_status.collect_engine_status()
                modes = engine_snapshot["modes"]
                if portable_piano_only():
                    # The offline piano profile genuinely does not ship guitar
                    # dependencies/weights.  Do not emit a misleading list of
                    # "missing" components or a repair prompt on startup.
                    modes = [mode for mode in modes if mode.get("id") == "piano"]
                    cache = dict(engine_snapshot["cache"])
                    cache["items"] = [item for item in cache.get("items", [])
                                      if item.get("id") in ("transkun_weights", "beat_this_weights")]
                    cache["totalBytes"] = sum(int(item.get("bytes") or 0) for item in cache["items"])
                    engine_snapshot["cache"] = cache
                payload = {
                    "ok": True, "serviceName": SERVICE_NAME, "version": SERVICE_VERSION,
                    "engineReady": any(mode.get("ready") for mode in modes), "models": [{
                        "id": MODEL_ID, "name": "Transkun 2 + Beat This!",
                        "description": "Sonora 本地桥接服务：提供钢琴与吉他两个独立转谱工作区的后端能力",
                        "durationMode": "raw+pedal",
                    }],
                    "transcriptionModes": modes,
                    "engineCache": engine_snapshot["cache"],
                    "engineProbe": {"checkedAt": engine_snapshot["checkedAt"],
                                    "method": engine_snapshot["probeMethod"]},
                    "limits": {"maxUploadBytes": MAX_UPLOAD_BYTES, "maxAudioSeconds": MAX_AUDIO_SECONDS,
                               "concurrency": 1, "maxActiveJobsPerUser": MAX_ACTIVE_JOBS_PER_USER,
                               "maxActiveJobsTotal": MAX_ACTIVE_JOBS_TOTAL},
                    "features": ["accounts", "scores_sync", "audio_upload", "background_jobs",
                                 "job_cancel", "job_resume", "player_page", "midi_export",
                                 "guitar_transcription", "guitar_string_fret", "guitar_views",
                                 "guitar_mix_isolation", "guitar_play_hints",
                                 "clean_guitar_synthtab", "guitar_playback_samples",
                                 "split_workbench", "separate_piano_guitar_workspaces",
                                 "guitar_demo_audio",
                                 "piano_long_audio_10min", "piano_duration_refinement",
                                 "piano_roll_rounded_visuals",
                                 "piano_transcription_interval", "public_domain_score_library",
                                 "piano_hand_assignment", "piano_benchmark_suite", "piano_triplet_grace_quantization",
                                 "environment_checkup", "engine_repair",
                                 *(["offline_piano_portable", "no_setup_or_weight_download"]
                                   if portable_piano_only() else [])],
                    "activeJobs": manager.active_count(),
                    "authRequiredForJobs": True,
                }
                self._json(200, payload)
                return

            if path == "/api/v1/checkup":
                try:
                    snapshot = environment_check.build_environment_checkup(
                        port=getattr(self.server, "server_port", None))
                    snapshot["serviceName"] = SERVICE_NAME
                    snapshot["version"] = SERVICE_VERSION
                    self._json(200, snapshot)
                except Exception as exc:
                    traceback.print_exc()
                    self._error(500, f"环境体检失败：{exc}")
                return

            if path == "/api/v1/engine/repair":
                user = self._require_user()
                if not user:
                    return
                try:
                    self._json(200, {"ok": True, "repair": repair_manager.snapshot()})
                except Exception as exc:
                    traceback.print_exc()
                    self._error(500, f"读取补全状态失败：{exc}")
                return

            if path == "/api/v1/models":
                self._json(200, {"ok": True, "models": [{
                    "id": MODEL_ID, "name": "Transkun 2 + Beat This!",
                    "description": "Sonora 本地桥接服务：同一连接下提供钢琴独奏与吉他六线谱两种模式",
                }]})
                return

            if path == "/api/v1/engine/log":
                user = self._require_user()
                if not user:
                    return
                log_job = None
                for job in manager.list(user, limit=20):
                    rel = job.get("logFile")
                    if not rel:
                        continue
                    candidate = (ROOT / rel).resolve()
                    if not candidate.is_relative_to((ROOT / "logs" / "web" / "jobs").resolve()):
                        continue
                    if candidate.is_file():
                        log_job = (job, candidate)
                        break
                if not log_job:
                    self._error(404, "还没有可查看的转谱日志。先在工作台跑一次转谱，再回来查看。")
                    return
                job, log_path = log_job
                try:
                    size = log_path.stat().st_size
                    with log_path.open("rb") as fh:
                        if size > 16000:
                            fh.seek(size - 16000)
                        raw = fh.read()
                    tail = raw.decode("utf-8", "replace")
                except OSError as err:
                    self._error(500, f"读取转谱日志失败：{err}")
                    return
                self._json(200, {
                    "ok": True, "jobId": job.get("jobId"), "scoreId": job.get("scoreId"),
                    "title": job.get("title"), "status": job.get("status"),
                    "logFile": job.get("logFile"), "sizeBytes": size,
                    "truncated": size > 16000, "tail": tail,
                })
                return

            if path == "/api/v1/jobs":
                user = self._require_user()
                if not user:
                    return
                self._json(200, {"ok": True, "jobs": manager.list(user)})
                return

            match = re.fullmatch(r"/api/v1/jobs/([A-Za-z0-9_]+)", path)
            if match:
                user = self._require_user()
                if not user:
                    return
                job = manager.snapshot(match.group(1))
                if not job or job.get("ownerId") != user["id"]:
                    self._error(404, "找不到这个转谱任务。")
                    return
                self._json(200, job)
                return

            self._error(404, "接口不存在。")

        # ---------- multipart upload ----------
        def _parse_multipart(self) -> tuple[dict, dict]:
            content_type = self.headers.get("Content-Type", "")
            if not content_type.startswith("multipart/form-data"):
                raise ValueError("请求需要 multipart/form-data。")
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length <= 0:
                raise ValueError("请求体为空。")
            if length > MAX_UPLOAD_BYTES + 2 * 1024 * 1024:
                raise ValueError("上传文件超过 320 MB 上限。")
            body = self.rfile.read(length)
            header = ("Content-Type: " + content_type + "\r\nMIME-Version: 1.0\r\n\r\n").encode("latin-1")
            msg = BytesParser(policy=DEFAULT_EMAIL_POLICY).parsebytes(header + body)
            if not msg.is_multipart():
                raise ValueError("无法解析上传表单。")
            fields: dict[str, str] = {}
            files: dict[str, tuple[str, bytes]] = {}
            for part in msg.iter_parts():
                name = part.get_param("name", header="content-disposition")
                if not name:
                    continue
                payload = part.get_payload(decode=True) or b""
                filename = part.get_filename()
                if filename is not None:
                    files[str(name)] = (filename, payload)
                else:
                    fields[str(name)] = payload.decode("utf-8", "replace")
            return fields, files

        # ---------- auth JSON posts ----------
        def _handle_auth_post(self, path: str):
            try:
                if path == "/api/auth/logout":
                    auth.logout(self._session_token())
                    self._json(200, {"ok": True}, [("Set-Cookie", self._cookie_for("", 0))])
                    return
                data = self._read_json_body()
                if path == "/api/auth/register":
                    user = auth.register(str(data.get("name") or ""), str(data.get("email") or ""),
                                         str(data.get("password") or ""))
                    # auto-login after registration
                    user2, token = auth.login(user["email"], str(data.get("password") or ""),
                                              self.headers.get("User-Agent", "sonora-web"))
                    self._json(201, {"ok": True, "user": user2},
                               [("Set-Cookie", self._cookie_for(token, SESSION_TTL_SECONDS))])
                    return
                if path == "/api/auth/login":
                    user, token = auth.login(str(data.get("email") or ""), str(data.get("password") or ""),
                                             self.headers.get("User-Agent", "sonora-web"))
                    self._json(200, {"ok": True, "user": user},
                               [("Set-Cookie", self._cookie_for(token, SESSION_TTL_SECONDS))])
                    return
                self._error(404, "认证接口不存在。")
            except AuthError as exc:
                self._error(exc.status, exc.message)
            except ValueError as exc:
                self._error(400, str(exc))

        # ---------- POST ----------
        def do_POST(self):
            if not self._origin_ok():
                self._error(403, "来源不被允许。")
                return
            path = urlparse(self.path).path.rstrip("/") or "/"

            if path.startswith("/api/auth/"):
                self._handle_auth_post(path)
                return

            if not self._has_bearer():
                self._error(401, "需要有效的 API 密钥。")
                return

            if path == "/api/scores":
                user = self._require_user()
                if not user:
                    return
                try:
                    payload = self._read_json_body(256 * 1024)
                    project = auth.save_score(user, payload)
                    self._json(201, {"ok": True, "score": project})
                except AuthError as exc:
                    self._error(exc.status, exc.message)
                except ValueError as exc:
                    self._error(400, str(exc))
                return

            if path == "/api/v1/engine/repair":
                user = self._require_user()
                if not user:
                    return
                try:
                    repair = repair_manager.start()
                    if repair.get("status") == "needs_installer":
                        self._json(409, {"ok": False, "error": repair.get("message") or
                                         "需要关闭服务后运行安装器修复。", "repair": repair})
                    else:
                        self._json(202 if repair.get("status") == "running" else 200,
                                   {"ok": True, "repair": repair})
                except Exception as exc:
                    traceback.print_exc()
                    self._error(500, f"启动补全失败：{exc}")
                return

            if path == "/api/v1/jobs":
                user = self._require_user()
                if not user:
                    return
                try:
                    fields, files = self._parse_multipart()
                    if "audio" not in files:
                        raise ValueError("缺少 audio 文件字段。")
                    filename, payload = files["audio"]
                    if len(payload) < 100:
                        raise ValueError("音频文件为空或过小。")
                    model = (fields.get("model") or MODEL_ID).strip()
                    transcription_mode = (fields.get("transcriptionMode") or "piano").strip()
                    title = fields.get("title") or Path(filename).stem
                    original = fields.get("originalFilename") or filename
                    clip_values = {}
                    for field_name, label in (("startSeconds", "起点"), ("endSeconds", "终点")):
                        raw_value = fields.get(field_name)
                        if raw_value in (None, ""):
                            clip_values[field_name] = None
                            continue
                        try:
                            value = float(raw_value)
                        except (TypeError, ValueError) as exc:
                            raise ValueError(f"转谱区间{label}必须是秒数。") from exc
                        if not math.isfinite(value) or value < 0:
                            raise ValueError(f"转谱区间{label}必须是有限的非负秒数。")
                        clip_values[field_name] = value
                    if (clip_values["startSeconds"] is not None and clip_values["endSeconds"] is not None
                            and clip_values["endSeconds"] <= clip_values["startSeconds"]):
                        raise ValueError("转谱区间终点必须在起点之后。")
                    job = manager.create(payload, filename, title, model, user,
                                         transcription_mode=transcription_mode,
                                         start_seconds=clip_values["startSeconds"],
                                         end_seconds=clip_values["endSeconds"])
                    job["sourceFilename"] = Path(original).name[:180]
                    job["sourceFormat"] = Path(original).suffix.lstrip(".").upper() or job["sourceFormat"]
                    manager._update(job["jobId"], sourceFilename=job["sourceFilename"], sourceFormat=job["sourceFormat"])
                    response = {"ok": True, "jobId": job["jobId"], "scoreId": job["scoreId"],
                                "status": job["status"], "progress": job["progress"],
                                "stage": job["stage"], "stageLabel": job["stageLabel"],
                                "model": job["model"],
                                "transcriptionMode": job.get("transcriptionMode", "piano"),
                                "startSeconds": job.get("startSeconds"),
                                "endSeconds": job.get("endSeconds"),
                                "createdAt": job["createdAt"]}
                    self._json(202, response)
                except ValueError as exc:
                    self._error(400, str(exc))
                except Exception as exc:
                    traceback.print_exc()
                    self._error(500, f"服务内部错误：{exc}")
                return

            match = re.fullmatch(r"/api/v1/jobs/([A-Za-z0-9_]+)/rerun", path)
            if match:
                user = self._require_user()
                if not user:
                    # This endpoint has a JSON body. Do not reuse the
                    # connection when rejecting before consuming it.
                    self.close_connection = True
                    return
                try:
                    data = self._read_json_body(64 * 1024)
                    new_mode = str(data.get("transcriptionMode") or "piano").strip().lower()
                    if new_mode not in transcribe_job.TRANSCRIPTION_MODES:
                        raise ValueError("不支持的转谱模式：" + new_mode)
                    old = manager.snapshot(match.group(1))
                    owns = old and (old.get("ownerId") == user.get("id") or
                                    (not old.get("ownerId") and old.get("ownerEmail") == user.get("email")))
                    if not old or not owns:
                        self._error(404, "找不到这个转谱任务。")
                        return
                    if old.get("status") != "ready" or not old.get("result"):
                        self._error(409, "只有已完成的转谱才能用原音频重跑。")
                        return
                    score_id = str(old.get("scoreId") or "")
                    score_folder = (ROOT / "曲目" / score_id).resolve()
                    if (not re.fullmatch(r"web_[0-9]{8}_[0-9]{6}_[0-9a-f]{4}", score_id)
                            or not score_folder.is_relative_to((ROOT / "曲目").resolve())
                            or not score_folder.is_dir()):
                        self._error(409, "原音频文件已不在，无法自动重跑。请重新上传音频。")
                        return
                    candidates = [score_folder / "00_audio.wav", *sorted(score_folder.glob("00_source.*"))]
                    source = next((path for path in candidates if path.is_file()), None)
                    if source is None:
                        self._error(409, "原音频文件已不在，无法自动重跑。请重新上传音频。")
                        return
                    audio_bytes = source.read_bytes()
                    if len(audio_bytes) < 100:
                        self._error(409, "原音频文件为空，请重新上传音频。")
                        return
                    new_job = manager.create(audio_bytes, "sonora-rerun.wav", old.get("title") or "重新转谱",
                                             MODEL_ID, user, transcription_mode=new_mode)
                    manager._update(new_job["jobId"],
                                    sourceFilename=old.get("sourceFilename") or source.name,
                                    sourceFormat="WAV",
                                    rerunOf=old.get("jobId"),
                                    reusedAudio=source.name)
                    response = {"ok": True, "jobId": new_job["jobId"], "scoreId": new_job["scoreId"],
                                "status": new_job["status"], "progress": new_job["progress"],
                                "stage": new_job["stage"], "stageLabel": new_job["stageLabel"],
                                "model": new_job["model"], "transcriptionMode": new_job["transcriptionMode"],
                                "title": new_job["title"], "sourceFilename": new_job["sourceFilename"],
                                "reusedAudio": source.name, "rerunOf": old.get("jobId")}
                    self._json(202, response)
                except ValueError as exc:
                    self._error(400, str(exc))
                except Exception as exc:
                    traceback.print_exc()
                    self._error(500, f"服务内部错误：{exc}")
                return

            match = re.fullmatch(r"/api/v1/jobs/([A-Za-z0-9_]+)/cancel", path)
            if match:
                user = self._require_user()
                if not user:
                    return
                result, job = manager.cancel(match.group(1), user)
                if result == "not_found":
                    self._error(404, "找不到这个转谱任务。")
                elif result == "terminal":
                    self._error(409, "任务已经结束，不能取消。")
                else:
                    self._json(200, {"ok": True, "status": (job or {}).get("status"),
                                     "progress": (job or {}).get("progress"),
                                     "stage": (job or {}).get("stage"),
                                     "stageLabel": (job or {}).get("stageLabel")})
                return

            self._error(404, "接口不存在。")

        # ---------- DELETE ----------
        def do_DELETE(self):
            if not self._origin_ok():
                self._error(403, "来源不被允许。")
                return
            path = urlparse(self.path).path.rstrip("/") or "/"
            if not self._has_bearer():
                self._error(401, "需要有效的 API 密钥。")
                return
            match = re.fullmatch(r"/api/scores/([A-Za-z0-9_.-]+)", path)
            if match:
                user = self._require_user()
                if not user:
                    return
                deleted = auth.delete_score(user, match.group(1))
                if not deleted:
                    self._error(404, "找不到这张谱。")
                else:
                    self._json(200, {"ok": True, "deleted": match.group(1)})
                return
            self._error(404, "接口不存在。")

    return Handler


def main() -> int:
    parser = argparse.ArgumentParser(description="Sonora local app server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--token", default=os.environ.get("SONORA_BRIDGE_TOKEN", ""))
    parser.add_argument("--db", type=Path, default=Path(os.environ.get("SONORA_DB", str(DB_PATH))))
    parser.add_argument("--no-static", action="store_true", help="serve API only (old bridge mode)")
    parser.add_argument("--open", action="store_true", help="open the Sonora UI in the default browser after start")
    args = parser.parse_args()
    auth = AuthService(args.db)
    manager = JobManager()
    handler = make_handler(manager, args.token, auth, static_enabled=not args.no_static)
    static_note = "static /web/ + /dist/" if not args.no_static else "API only"
    server = ThreadingHTTPServer((args.host, args.port), handler)
    server.daemon_threads = True
    display_host = "127.0.0.1" if args.host in ("0.0.0.0", "::", "") else args.host
    print(f"Sonora app server: http://{args.host}:{args.port}/web/  ({static_note})", flush=True)
    print(f"accounts: sqlite {args.db} • jobs: {MODEL_ID} on CPU, one worker • limits {MAX_UPLOAD_BYTES} B / {MAX_AUDIO_SECONDS:.0f}s", flush=True)
    print(f"Open http://{display_host}:{args.port}/web/ · demo@sonora.app / demo1234", flush=True)
    if args.open:
        open_url = f"http://{display_host}:{args.port}/web/"
        if portable_piano_only():
            open_url += "#/app/piano"
        threading.Timer(0.7, lambda: webbrowser.open(open_url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Sonora server…", flush=True)
    finally:
        manager.stop()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
