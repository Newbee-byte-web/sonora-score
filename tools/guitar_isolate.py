#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""HTDemucs_6s guitar isolation for mixed music (local CPU inference).

Weights are not bundled.  The one-click model repair (or a manual Hugging Face
download) places the pinned ``5c90dfd2.safetensors`` at the deterministic local
cache path below.  This module also knows how to rebuild the tiny HF cache
metadata files (yaml/ref) around that downloaded checkpoint.
"""
from __future__ import annotations

import hashlib
import os
import random
from pathlib import Path

import numpy as np
import soundfile as sf


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("drums", "bass", "other", "vocals", "guitar", "piano")
MODEL_NAME = "htdemucs_6s"
HF_REPO = "adefossez/HTDemucs-6s"
REVISION = "3c5ee475be622df764938de97e4281a7b07ffa58"
WEIGHT_FILE = "5c90dfd2.safetensors"
YAML_FILE = "htdemucs_6s.yaml"
WEIGHT_BYTES = 54_885_744
WEIGHT_SHA256 = "d2a1745f0744721f6b8ca5bf469b67c651ea5ed1b52998cab033b2158609d411"
YAML_TEXT = "models: ['5c90dfd2']\n"
# Three tiny time shifts are averaged by Demucs.  On the synthetic mixed QA
# probe this was steadier than one draw; seed makes it reproducible.
SHIFTS = 3
RANDOM_SEED = 0


def _torch_hub_dir() -> Path:
    """Mirror engine_status._torch_hub_dir without importing torch for health."""
    torch_home = os.environ.get("TORCH_HOME")
    if torch_home:
        return Path(torch_home).expanduser() / "hub"
    xdg = os.environ.get("XDG_CACHE_HOME")
    if xdg:
        return Path(xdg).expanduser() / "torch" / "hub"
    return Path.home() / ".cache" / "torch" / "hub"


def cache_dir(hub_dir: str | Path | None = None) -> Path:
    return (Path(hub_dir) if hub_dir is not None else _torch_hub_dir()) / "demucs_hf"


def _repo_dir(cache: Path | None = None) -> Path:
    return (cache if cache is not None else cache_dir()) / "models--adefossez--HTDemucs-6s"


def weight_path(hub_dir: str | Path | None = None) -> Path:
    return _repo_dir(cache_dir(hub_dir)) / "snapshots" / REVISION / WEIGHT_FILE


def ensure_cache_metadata(hub_dir: str | Path | None = None) -> Path:
    """Ensure Python's huggingface_hub cache can resolve the repaired weight.

    engine_repair places/downloads the large safetensors file at the same path;
    the 21-byte yaml and 40-byte ref are just metadata and are generated here.
    """
    cache = cache_dir(hub_dir)
    repo = _repo_dir(cache)
    snap = repo / "snapshots" / REVISION
    snap.mkdir(parents=True, exist_ok=True)
    (repo / "refs").mkdir(parents=True, exist_ok=True)
    (repo / "refs" / "main").write_text(REVISION, encoding="ascii")
    yaml = snap / YAML_FILE
    if not yaml.exists():
        yaml.write_text(YAML_TEXT, encoding="ascii")
    path = snap / WEIGHT_FILE
    if not path.is_file() or path.stat().st_size != WEIGHT_BYTES:
        raise FileNotFoundError(
            "HTDemucs_6s 吉他分离权重未安装。请到 Sonora 转谱引擎页点“一键补全”，"
            "或在 Sonora 已停止时重跑 安装Sonora.cmd / 安装 Sonora 后重试。")
    return path


def cache_status(hub_dir: str | Path | None = None) -> dict:
    path = weight_path(hub_dir)
    present = path.is_file() and path.stat().st_size == WEIGHT_BYTES
    return {"present": present, "bytes": path.stat().st_size if path.is_file() else 0,
            "path": str(path)}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def separate(audio_path: str | Path, *, device: str = "cpu", shifts: int | None = None,
             seed: int | None = None) -> tuple[dict, dict[str, np.ndarray]]:
    """Run pinned HTDemucs_6s on a 44.1 kHz local file.

    Returns (info, stems) where stems[name] is float32 [samples, channels] (44.1k).
    The caller owns the returned arrays and should release them after use.
    """
    import torch

    ensure_cache_metadata()
    os.environ["HF_HUB_CACHE"] = str(cache_dir())
    # The checkpoint and tiny metadata are already verified locally.  Offline
    # lookup avoids a 20s network metadata timeout while still letting
    # huggingface_hub resolve the snapshot from this cache.
    os.environ["HF_HUB_OFFLINE"] = "1"
    from demucs.api import Separator

    y, sr = sf.read(str(audio_path), dtype="float32", always_2d=True)
    if sr != 44100:
        raise SystemExit(f"HTDemucs_6s 需要 44.1 kHz 本地 WAV，收到 {sr} Hz。")
    if y.shape[1] == 1:
        y = np.repeat(y, 2, axis=1)
    if y.shape[1] > 2:
        y = y[:, :2]
    wav = torch.from_numpy(np.ascontiguousarray(y.T)).float()
    use_shifts = SHIFTS if shifts is None else int(shifts)
    use_seed = RANDOM_SEED if seed is None else int(seed)
    loaded = Separator(model=MODEL_NAME, device=device, shifts=use_shifts, overlap=0.25,
                       split=True, jobs=1, progress=False)
    # Demucs applies random 0–0.5s shifts (even for shifts=1), using both
    # torch and Python RNG.  Pin both so the same upload gives the same stem.
    torch.manual_seed(use_seed)
    random.seed(use_seed)  # demucs.apply chooses its small time shift with Python random
    with torch.inference_mode():
        _original, out = loaded.separate_tensor(wav, sr)
    stems = {}
    energies = {}
    for name in SOURCES:
        arr = np.asarray(out[name].detach().cpu().numpy().T, dtype=np.float32)
        stems[name] = arr
        energies[name] = float(np.mean(arr.astype(np.float64) ** 2))
    total = sum(energies.values()) or 1.0
    info = {
        "schemaVersion": 1,
        "method": "Demucs HTDemucs_6s",
        "modelRepo": HF_REPO,
        "revision": REVISION,
        "modelName": MODEL_NAME,
        "sources": list(SOURCES),
        "guitarStem": "guitar",
        "device": device,
        "shifts": use_shifts,
        "randomSeed": use_seed,
        "overlap": 0.25,
        "sampleRate": sr,
        "channels": int(y.shape[1]),
        "sourceEnergy": {k: round(v, 8) for k, v in energies.items()},
        "sourceEnergyShare": {k: round(v / total, 6) for k, v in energies.items()},
        "guitarEnergyShare": round(energies["guitar"] / total, 6),
        "note": "HTDemucs_6s 的六条输出；guitar 轨用于吉他转谱，其余五轨只用于判断串音/误音，不进入谱面。",
    }
    return info, stems


def write_guitar_stem(stems: dict[str, np.ndarray], out_path: Path) -> None:
    y = np.asarray(stems["guitar"], dtype=np.float32)
    if y.ndim == 1:
        y = np.stack([y, y], axis=1)
    peak = float(np.max(np.abs(y))) if y.size else 0.0
    if peak > 1.0:
        y = np.clip(y, -1.0, 1.0)
    sf.write(str(out_path), y, 44100, subtype="PCM_16")


__all__ = ["SOURCES", "MODEL_NAME", "HF_REPO", "REVISION", "WEIGHT_FILE",
           "WEIGHT_BYTES", "WEIGHT_SHA256", "cache_dir", "weight_path",
           "ensure_cache_metadata", "cache_status", "sha256_file", "separate",
           "write_guitar_stem"]
