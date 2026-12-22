# -*- coding: utf-8 -*-
"""Unit/integration tests for the engine-weight repair manager (no real network)."""

from __future__ import annotations

import hashlib
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import engine_status
from engine_repair import EngineRepairManager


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


def wait_status(manager: EngineRepairManager, wanted: tuple[str, ...], timeout: float = 12.0) -> dict:
    deadline = time.time() + timeout
    snap = manager.snapshot()
    while time.time() < deadline:
        if snap.get("status") in wanted:
            return snap
        time.sleep(0.05)
        snap = manager.snapshot()
    return snap


class RangeServer(ThreadingHTTPServer):
    allow_reuse_address = True


def make_server(files: dict[str, bytes], gate: threading.Event | None = None,
                requests_seen: list[tuple[str, str]] | None = None,
                drop_first_at: int | None = None):
    dropped = {"done": False}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def do_GET(self):
            payload = files.get(self.path)
            if payload is None:
                self.send_error(404)
                return
            rng = self.headers.get("Range") or ""
            if requests_seen is not None:
                requests_seen.append((self.path, rng))
            if gate is not None:
                gate.wait(8)
            start, end = 0, len(payload) - 1
            status = 200
            if rng.startswith("bytes="):
                start = int(rng.split("=", 1)[1].split("-", 1)[0])
                if start >= len(payload):
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{len(payload)}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                status = 206
            self.send_response(status)
            chunk = payload[start:end + 1]
            declared_length = len(chunk)
            if drop_first_at is not None and not dropped["done"] and start == 0:
                # Advertise the full body but close early once; requests raises
                # an incomplete-read error and the manager should Range resume.
                dropped["done"] = True
                chunk = chunk[:drop_first_at]
                self.close_connection = True
            self.send_header("Content-Length", str(declared_length))
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{len(payload)}")
            self.end_headers()
            self.wfile.write(chunk)

    return RangeServer(("127.0.0.1", 0), Handler)


def main() -> int:
    beat_data = (b"BEAT-FAKE-" * 42000)
    hd_data = (b"HDEMUCS-FAKE-" * 48000)
    st_data = (b"SYNTHTAB-FAKE-" * 42000)
    blobs = {"/beat": beat_data, "/hd": hd_data, "/st": st_data}

    # 1) actual manager flow: start -> progress -> complete -> readiness
    with tempfile.TemporaryDirectory(prefix="sonora-repair-hub-") as tmp:
        gate = threading.Event()
        seen = []
        httpd = make_server(blobs, gate, seen)
        server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        server_thread.start()
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        weights = {
            "beat_this_weights": {
                "label": "Beat This! 节拍权重", "relative": "checkpoints/beat_this-final0.ckpt",
                "url": base + "/beat", "bytes": len(beat_data),
                "sha256": hashlib.sha256(beat_data).hexdigest(),
            },
            "demucs6s_weights": {
                "label": "HTDemucs_6s 吉他六轨分离权重", "relative": "demucs_hf/models--adefossez--HTDemucs-6s/snapshots/3c5ee475be622df764938de97e4281a7b07ffa58/5c90dfd2.safetensors",
                "url": base + "/hd", "bytes": len(hd_data),
                "sha256": hashlib.sha256(hd_data).hexdigest(),
            },
            "synthtab_weights": {
                "label": "SynthTab 吉他六弦/品位模型权重", "relative": engine_status.SYNTHTAB_RELATIVE,
                "url": base + "/st", "bytes": len(st_data),
                "sha256": hashlib.sha256(st_data).hexdigest(),
            },
        }
        manager = EngineRepairManager(hub_dir=tmp, weights=weights)
        initial = manager.snapshot()
        check(initial["status"] == "idle" and set(initial["missingWeightIds"]) ==
              {"beat_this_weights", "demucs6s_weights", "synthtab_weights"},
              "idle snapshot reports the three missing automatic weights")
        check(initial["totalBytes"] == 0 and initial["manualRequired"] == [],
              "idle snapshot has no manual-installer requirement")
        started = manager.start()
        check(started["status"] == "running" and len(started["targets"]) == 3 and
              started["totalBytes"] == len(beat_data) + len(hd_data) + len(st_data),
              "start begins a progress-tracked repair for all three weights")
        check(manager.start()["status"] == "running", "a second start is idempotent while running")
        time.sleep(0.15)
        gate.set()
        done = wait_status(manager, ("completed", "failed"))
        check(done["status"] == "completed" and done["completedBytes"] == done["totalBytes"] and
              done["phase"] == "done", "download reaches completed with full byte progress")
        check(done.get("finishedAt") and done.get("startedAt") and not done.get("error"),
              "completed snapshot has timestamps and no error")
        check((Path(tmp) / weights["beat_this_weights"]["relative"]).read_bytes() == beat_data and
              (Path(tmp) / weights["demucs6s_weights"]["relative"]).read_bytes() == hd_data and
              (Path(tmp) / weights["synthtab_weights"]["relative"]).read_bytes() == st_data,
              "all expected cache paths contain the downloaded bytes")
        after = engine_status.collect_engine_status(torch_hub_dir=tmp)
        check(all(mode["ready"] for mode in after["modes"]), "engine probe reports both modes ready after repair")
        check(manager.snapshot()["missingWeightIds"] == [], "snapshot clears missing weight ids after completion")
        httpd.shutdown()
        httpd.server_close()

    # 2) interrupted .part resumes with an HTTP Range request
    with tempfile.TemporaryDirectory(prefix="sonora-repair-resume-") as tmp:
        gate = threading.Event()
        gate.set()
        seen = []
        httpd = make_server(blobs, gate, seen)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        weights = {
            "beat_this_weights": {
                "label": "Beat This! 节拍权重", "relative": "checkpoints/beat_this-final0.ckpt",
                "url": base + "/beat", "bytes": len(beat_data),
                "sha256": hashlib.sha256(beat_data).hexdigest(),
            },
            "demucs6s_weights": {
                "label": "HTDemucs_6s 吉他六轨分离权重", "relative": "demucs_hf/models--adefossez--HTDemucs-6s/snapshots/3c5ee475be622df764938de97e4281a7b07ffa58/5c90dfd2.safetensors",
                "url": base + "/hd", "bytes": len(hd_data),
                "sha256": hashlib.sha256(hd_data).hexdigest(),
            },
            "synthtab_weights": {
                "label": "SynthTab 吉他六弦/品位模型权重", "relative": engine_status.SYNTHTAB_RELATIVE,
                "url": base + "/st", "bytes": len(st_data),
                "sha256": hashlib.sha256(st_data).hexdigest(),
            },
        }
        part = Path(tmp) / weights["beat_this_weights"]["relative"]
        part = part.with_name(part.name + ".part")
        part.parent.mkdir(parents=True, exist_ok=True)
        part.write_bytes(beat_data[:123456])
        manager = EngineRepairManager(hub_dir=tmp, weights=weights)
        check(manager.start()["status"] == "running", "repair starts with a partial file on disk")
        done = wait_status(manager, ("completed", "failed"))
        check(done["status"] == "completed", "partial download resumes and completes")
        check(("/beat", "bytes=123456-") in seen, "partial beat weight sends a Range resume request")
        check((Path(tmp) / weights["beat_this_weights"]["relative"]).read_bytes() == beat_data,
              "resumed file bytes match the original")
        httpd.shutdown()
        httpd.server_close()

    # 3) checksum errors fail safely and do not promote the corrupt file
    with tempfile.TemporaryDirectory(prefix="sonora-repair-badsha-") as tmp:
        gate = threading.Event(); gate.set()
        httpd = make_server(blobs, gate)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        weights = {
            "beat_this_weights": {
                "label": "Beat This! 节拍权重", "relative": "checkpoints/beat_this-final0.ckpt",
                "url": base + "/beat", "bytes": len(beat_data), "sha256": "0" * 64,
            },
            "demucs6s_weights": {
                "label": "HTDemucs_6s 吉他六轨分离权重", "relative": "demucs_hf/models--adefossez--HTDemucs-6s/snapshots/3c5ee475be622df764938de97e4281a7b07ffa58/5c90dfd2.safetensors",
                "url": base + "/hd", "bytes": len(hd_data),
                "sha256": hashlib.sha256(hd_data).hexdigest(),
            },
            "synthtab_weights": {
                "label": "SynthTab 吉他六弦/品位模型权重", "relative": engine_status.SYNTHTAB_RELATIVE,
                "url": base + "/st", "bytes": len(st_data),
                "sha256": hashlib.sha256(st_data).hexdigest(),
            },
        }
        manager = EngineRepairManager(hub_dir=tmp, weights=weights)
        manager.start()
        bad = wait_status(manager, ("failed", "completed"))
        check(bad["status"] == "failed" and "校验失败" in (bad.get("error") or ""),
              "bad checksum fails with a readable verification error")
        check(not (Path(tmp) / weights["beat_this_weights"]["relative"]).exists(),
              "bad checksum file is not promoted to the engine cache")
        httpd.shutdown(); httpd.server_close()

    # 4) non-auto missing components are routed to the installer, no network thread
    with tempfile.TemporaryDirectory(prefix="sonora-repair-manual-") as tmp:
        manager = EngineRepairManager(hub_dir=tmp, weights={})
        check(manager.snapshot()["manualRequired"] and manager.snapshot()["missingWeightIds"] == [],
              "non-auto missing components are classified as manual-installer work")
        result = manager.start()
        check(result["status"] == "needs_installer" and "安装Sonora.cmd" in result["message"],
              "manual components return installer guidance instead of downloading")
        check(result["targets"] == [] and manager.snapshot()["status"] == "needs_installer",
              "needs_installer state exposes no fake download progress")

    # 4b) a dropped transfer resumes automatically without requiring another click
    with tempfile.TemporaryDirectory(prefix="sonora-repair-drop-") as tmp:
        gate = threading.Event(); gate.set()
        seen = []
        httpd = make_server(blobs, gate, seen, drop_first_at=98765)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        weights = {
            "beat_this_weights": {
                "label": "Beat This! 节拍权重", "relative": "checkpoints/beat_this-final0.ckpt",
                "url": base + "/beat", "bytes": len(beat_data),
                "sha256": hashlib.sha256(beat_data).hexdigest(),
            },
            "demucs6s_weights": {
                "label": "HTDemucs_6s 吉他六轨分离权重", "relative": "demucs_hf/models--adefossez--HTDemucs-6s/snapshots/3c5ee475be622df764938de97e4281a7b07ffa58/5c90dfd2.safetensors",
                "url": base + "/hd", "bytes": len(hd_data),
                "sha256": hashlib.sha256(hd_data).hexdigest(),
            },
            "synthtab_weights": {
                "label": "SynthTab 吉他六弦/品位模型权重", "relative": engine_status.SYNTHTAB_RELATIVE,
                "url": base + "/st", "bytes": len(st_data),
                "sha256": hashlib.sha256(st_data).hexdigest(),
            },
        }
        manager = EngineRepairManager(hub_dir=tmp, weights=weights)
        manager.start()
        resumed = wait_status(manager, ("completed", "failed"))
        check(resumed["status"] == "completed", "a dropped transfer auto-retries to completion")
        resume_ranges = [rng for path, rng in seen if path == "/beat" and rng.startswith("bytes=")]
        check(any(int(rng.split("=", 1)[1].split("-", 1)[0]) > 0 for rng in resume_ranges),
              "automatic retry resumes from the last saved byte range")
        check((Path(tmp) / weights["beat_this_weights"]["relative"]).read_bytes() == beat_data,
              "automatically resumed file passes validation with full bytes")
        httpd.shutdown(); httpd.server_close()

    # 5) already-ready case is a no-op
    with tempfile.TemporaryDirectory(prefix="sonora-repair-ready-") as tmp:
        for rel, data in [("checkpoints/beat_this-final0.ckpt", beat_data),
                          ("demucs_hf/models--adefossez--HTDemucs-6s/snapshots/3c5ee475be622df764938de97e4281a7b07ffa58/5c90dfd2.safetensors", hd_data),
                          (engine_status.SYNTHTAB_RELATIVE, st_data)]:
            p = Path(tmp) / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
        manager = EngineRepairManager(hub_dir=tmp)
        check(manager.start()["status"] == "ready", "ready engine is a no-op with no download")
        check(manager.snapshot()["status"] == "ready" and manager.snapshot()["targets"] == [],
              "ready snapshot stays clear")

    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    if failed:
        print("FAILED:", failed)
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
