# -*- coding: utf-8 -*-
"""Download missing auto-downloadable model weights for the local engine page.

Only the known cache files are handled here (Beat This!, the six-stem
HTDemucs_6s guitar checkpoint and the SynthTab guitar-tab checkpoint).
Bundled package weights and Python packages
still need the installer, so this module never runs pip while the bridge is
serving from its own .venv.
"""

from __future__ import annotations

import copy
import hashlib
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path

import requests

import engine_status


WEIGHT_INFO = {
    "beat_this_weights": {
        "label": "Beat This! 节拍权重",
        "relative": "checkpoints/beat_this-final0.ckpt",
        "url": "https://cloud.cp.jku.at/public.php/dav/files/7ik4RrBKTS273gp/final0.ckpt",
        "bytes": 81_058_141,
        "sha256": "8c328b45f59d8dd3dff219253ff6a8d6482be57d0133a29140e2febbf8eb8331",
    },
    "demucs6s_weights": {
        "label": "HTDemucs_6s 吉他六轨分离权重",
        "relative": engine_status.DEMUCS6S_RELATIVE,
        # The Hugging Face mirror is usually fastest from the product's main
        # network region; failure/no progress rotates to the canonical host.
        "urls": [
            "https://hf-mirror.com/adefossez/HTDemucs-6s/resolve/3c5ee475be622df764938de97e4281a7b07ffa58/5c90dfd2.safetensors",
            "https://huggingface.co/adefossez/HTDemucs-6s/resolve/3c5ee475be622df764938de97e4281a7b07ffa58/5c90dfd2.safetensors",
        ],
        "bytes": 54_885_744,
        "sha256": "d2a1745f0744721f6b8ca5bf469b67c651ea5ed1b52998cab033b2158609d411",
    },
    "synthtab_weights": {
        "label": "SynthTab 吉他六弦/品位模型权重",
        "relative": engine_status.SYNTHTAB_RELATIVE,
        # Plain FP32 ONNX export derived from the official GuitarSet-finetuned
        # checkpoint.  The release asset is not bundled in the source ZIP.
        "urls": [
            # Public release-asset API URL first: with Accept octet-stream it
            # redirects to the GitHub CDN and was fastest/reliable in a local
            # live probe. Mirrors are transport only; the same SHA256 below is
            # enforced for whichever URL succeeds. Direct GitHub can be slow or
            # unreachable on some networks (the first live one-URL repair timed
            # out); keep it and the mirrors as fallbacks.
            "https://api.github.com/repos/Newbee-byte-web/sonora-score/releases/assets/920576395",
            "https://ghproxy.net/https://github.com/Newbee-byte-web/sonora-score/releases/download/v1.7.0/synthtab_guitarset_fp32.onnx",
            "https://github.com/Newbee-byte-web/sonora-score/releases/download/v1.7.0/synthtab_guitarset_fp32.onnx",
        ],
        "bytes": 52_567_478,
        "sha256": "52a81db20509f4c28f3177bf7ce96034952fb3eb090e24dd0d56e98010b308ae",
    },
}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class RepairError(Exception):
    pass


class EngineRepairManager:
    """One background repair at a time; progress is available without network calls."""

    def __init__(self, hub_dir: str | Path | None = None, weights: dict | None = None,
                 session_factory=None):
        self.hub_dir = Path(hub_dir) if hub_dir is not None else engine_status._torch_hub_dir()
        self.weights = copy.deepcopy(weights) if weights is not None else WEIGHT_INFO
        self.session_factory = session_factory or requests.Session
        self.lock = threading.RLock()
        self._thread = None
        self._state = self._base("idle", "当前没有正在进行的补全任务。")

    @staticmethod
    def _base(status: str, message: str) -> dict:
        return {
            "status": status,
            "message": message,
            "error": "",
            "phase": "",
            "currentId": "",
            "currentLabel": "",
            "targets": [],
            "completedBytes": 0,
            "totalBytes": 0,
            "startedAt": None,
            "finishedAt": None,
        }

    def _missing(self) -> tuple[list[str], list[str], dict]:
        snapshot = engine_status.collect_engine_status(torch_hub_dir=self.hub_dir)
        weighted: list[str] = []
        manual: list[str] = []
        for mode in snapshot.get("modes", []):
            for req in mode.get("requirements", []):
                if req.get("ready"):
                    continue
                rid = str(req.get("id") or "")
                label = str(req.get("label") or rid or "未知组件")
                if req.get("kind") == "weight" and rid in self.weights:
                    if rid not in weighted:
                        weighted.append(rid)
                elif label not in manual:
                    manual.append(label)
        return weighted, manual, snapshot

    def snapshot(self) -> dict:
        """Return the last task plus lightweight live missing-weight hints."""
        with self.lock:
            state = copy.deepcopy(self._state)
        missing, manual, _snap = self._missing()
        state["missingWeightIds"] = missing
        state["manualRequired"] = manual
        if state["status"] == "idle":
            if missing and not manual:
                state["message"] = "缺失的是可自动下载的模型权重，可以一键补全。"
            elif not missing and not manual:
                state["status"] = "ready"
                state["message"] = "模型组件已经齐全，无需补全。"
            else:
                state["message"] = "除权重外还缺少需要安装器处理的组件。"
        return state

    def start(self) -> dict:
        """Start a repair for missing auto weights, or return why it cannot."""
        with self.lock:
            if self._state.get("status") == "running":
                return copy.deepcopy(self._state)
            missing, manual, _snap = self._missing()
            if manual:
                labels = "、".join(manual)
                self._state = self._base(
                    "needs_installer",
                    f"还缺少需要安装器处理的组件：{labels}。请关闭 Sonora 服务窗口，再双击安装Sonora.cmd。",
                )
                self._state["manualRequired"] = manual
                return copy.deepcopy(self._state)
            if not missing:
                self._state = self._base("ready", "模型组件已经齐全，无需补全。")
                return copy.deepcopy(self._state)
            targets = [{
                "id": wid,
                "label": self.weights[wid]["label"],
                "bytes": int(self.weights[wid]["bytes"]),
            } for wid in missing]
            total = sum(item["bytes"] for item in targets)
            state = self._base("running", "正在准备下载缺失的模型权重…")
            state.update({
                "targets": targets,
                "completedBytes": 0,
                "totalBytes": total,
                "phase": "preparing",
                "startedAt": _now(),
            })
            self._state = state
            thread = threading.Thread(target=self._run, args=(targets,), daemon=True,
                                      name="sonora-engine-repair")
            self._thread = thread
            thread.start()
            return copy.deepcopy(self._state)

    def _progress(self, completed: int, **extra) -> None:
        with self.lock:
            if self._state.get("status") != "running":
                return
            self._state["completedBytes"] = max(0, int(completed))
            for key, value in extra.items():
                self._state[key] = value

    def _run(self, targets: list[dict]) -> None:
        total = sum(item["bytes"] for item in targets)
        completed_before = 0
        try:
            for target in targets:
                info = self.weights[target["id"]]
                dest = self.hub_dir / info["relative"]
                self._progress(completed_before, phase="preparing", currentId=target["id"],
                               currentLabel=info["label"], message=f"正在补全：{info['label']}")
                self._download(info, dest, completed_before)
                completed_before += int(info["bytes"])
                self._progress(completed_before, phase="downloaded", currentId="")
            missing, manual, _snap = self._missing()
            if missing or manual:
                raise RepairError("下载完成但组件仍不完整：" + "、".join(missing + manual))
            with self.lock:
                self._state.update({
                    "status": "completed",
                    "phase": "done",
                    "message": "缺失权重已补全，可以重新检测。",
                    "completedBytes": total,
                    "totalBytes": total,
                    "finishedAt": _now(),
                    "currentId": "",
                    "currentLabel": "",
                })
        except Exception as exc:  # keep the reason for the UI and log; partial .part can resume
            if not isinstance(exc, RepairError):
                traceback.print_exc()
            else:
                print(f"[engine-repair] {exc}", flush=True)
            with self.lock:
                self._state.update({
                    "status": "failed",
                    "phase": "failed",
                    "message": "补全失败：" + (str(exc) or exc.__class__.__name__),
                    "error": str(exc) or exc.__class__.__name__,
                    "finishedAt": _now(),
                    "currentId": "",
                    "currentLabel": "",
                })

    def _download(self, info: dict, dest: Path, completed_before: int) -> None:
        expected = int(info["bytes"])
        digest = str(info.get("sha256") or "")
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")
        if part.exists() and part.stat().st_size > expected:
            part.unlink()
        no_progress = 0
        url_idx = 0
        urls = list(info.get("urls") or [info["url"]])
        last_error = ""
        while True:
            existing = part.stat().st_size if part.exists() else 0
            if existing == expected:
                break
            before = existing
            headers = {"User-Agent": "Sonora-local-repair/1",
                       "Accept": "application/octet-stream"}
            if existing:
                headers["Range"] = f"bytes={existing}-"
            session = self.session_factory()
            try:
                try:
                    response = session.get(urls[url_idx % len(urls)], headers=headers, stream=True,
                                           timeout=(15, 60), allow_redirects=True)
                    with response:
                        if response.status_code == 416 and existing:
                            # A stale partial might confuse a changed upstream file:
                            # try again from zero when it is not actually complete.
                            part.unlink(missing_ok=True)
                        else:
                            response.raise_for_status()
                            if response.status_code == 206 and existing:
                                mode = "ab"
                                written = existing
                            else:
                                if response.status_code == 206:
                                    raise RepairError("服务器返回了意外的断点续传响应。")
                                mode = "wb"
                                written = 0
                            with part.open(mode) as fh:
                                last = 0.0
                                for chunk in response.iter_content(chunk_size=64 * 1024):
                                    if not chunk:
                                        continue
                                    fh.write(chunk)
                                    written += len(chunk)
                                    if written > expected:
                                        raise RepairError("下载内容超过预期大小，已停止。")
                                    now = time.monotonic()
                                    if now - last >= 0.25:
                                        self._progress(completed_before + written,
                                                       phase="downloading")
                                        last = now
                            self._progress(completed_before + written, phase="downloading")
                except requests.RequestException as exc:
                    # Large model hosts can drop a long stream. Keep the .part
                    # file and reconnect with Range instead of failing the click.
                    last_error = str(exc) or exc.__class__.__name__
                    print(f"[engine-repair] {info['label']} network interruption: {last_error}",
                          flush=True)
            finally:
                close = getattr(session, "close", None)
                if callable(close):
                    close()
            after = part.stat().st_size if part.exists() else 0
            self._progress(completed_before + after, phase="downloading")
            if after > before:
                no_progress = 0
            else:
                no_progress += 1
                if len(urls) > 1:
                    url_idx += 1
            if after >= expected:
                break
            if no_progress >= 4:
                raise RepairError(
                    f"{info['label']} 连续多次没有下载进展：{last_error or '连接中断'}。"
                    f"已保留 {after} 字节，可点重试继续断点续传。")
            if after < expected:
                self._progress(completed_before + after, phase="retrying")
                print(f"[engine-repair] {info['label']} retrying from byte {after} / {expected}",
                      flush=True)
                time.sleep(min(2 * max(1, no_progress), 6))
        existing = part.stat().st_size if part.exists() else 0
        if existing != expected:
            raise RepairError(f"{info['label']} 只下载了 {existing} / {expected} 字节，可重试接着下载。")
        self._verify(part, digest)
        part.replace(dest)
        self._progress(completed_before + expected, phase="downloaded")

    @staticmethod
    def _verify(path: Path, expected_sha256: str) -> None:
        if not expected_sha256:
            return
        digest = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != expected_sha256:
            path.unlink(missing_ok=True)
            raise RepairError("下载文件校验失败，请重试。")


__all__ = ["EngineRepairManager", "WEIGHT_INFO", "RepairError"]
