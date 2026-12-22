# -*- coding: utf-8 -*-
"""Cheap, filesystem-based readiness checks for Sonora's two local engines.

This module deliberately does not import torch/Transkun/Basic Pitch or run any
inference.  It only verifies that the required Python packages can be located
and that the known model files exist, so the engine page can report readiness
quickly and without side effects.
"""

from __future__ import annotations

from datetime import datetime
from importlib.util import find_spec
import os
from pathlib import Path


MODE_ORDER = ("piano", "guitar")

# Display metadata mirrored in the front-end.  The health response is the
# source of truth for `ready`/`missing`; these fields only describe intent.
MODE_DISPLAY = {
    "piano": {
        "badge": "默认 · 更精细",
        "engine": "Transkun 2 + Beat This!",
        "bestFor": "清晰的钢琴独奏录音",
        "description": "Transkun 2 识别钢琴音符，Beat This! 估计节拍；保留踏板与钢琴细节，量化到五线谱、卷帘与 MIDI。",
    },
    "guitar": {
        "badge": "吉他 · 六线谱",
        "engine": "HDEMUCS other 声部 + Guitar-tuned Basic Pitch ONNX + TabSampler 指法解码",
        "bestFor": "清晰的原声/电吉他独奏，或以吉他为主的伴奏录音",
        "description": "以吉他为主的独奏保留原音频，混合录音提取 HDEMUCS other 声部；Basic Pitch 采用吉他高精度阈值，TabSampler 推断六弦品位，输出吉他卷帘、高音谱号八度低吉他五线谱与弦品简谱。",
    },
}

PACKAGE_LABELS = {
    "torch": "PyTorch",
    "torchaudio": "torchaudio",
    "transkun": "Transkun 2",
    "beat_this": "Beat This!",
    "basic_pitch": "Basic Pitch",
    "onnxruntime": "ONNX Runtime",
    "librosa": "librosa",
    "music21": "music21",
    "verovio": "Verovio",
}

# Package checks are per engine.  We only include packages that are directly
# needed for that engine's path; lower-level numerical libraries are covered by
# the lock file and by an actual transcribe attempt.
MODE_PACKAGES = {
    "piano": ("torch", "transkun", "beat_this", "music21", "verovio"),
    "guitar": ("torch", "torchaudio", "basic_pitch", "onnxruntime", "librosa",
                "beat_this", "music21", "verovio"),
}

MODE_WEIGHTS = {
    "piano": ("transkun_weights", "beat_this_weights"),
    "guitar": ("hdemucs_weights", "basic_pitch_weights", "beat_this_weights"),
}


def _torch_hub_dir(torch_hub_dir: str | Path | None = None) -> Path:
    """Return the directory torch.hub uses for cached downloads.

    torch.hub.get_dir() uses TORCH_HOME when set, otherwise XDG_CACHE_HOME or
    ~/.cache/torch; the `hub` directory is appended once.  We reproduce that
    without importing torch, keeping this health probe cheap.
    """
    if torch_hub_dir is not None:
        return Path(torch_hub_dir)
    torch_home = os.environ.get("TORCH_HOME")
    if torch_home:
        return Path(torch_home).expanduser() / "hub"
    xdg = os.environ.get("XDG_CACHE_HOME")
    if xdg:
        return Path(xdg).expanduser() / "torch" / "hub"
    return Path.home() / ".cache" / "torch" / "hub"


def _package_dir(name: str) -> Path | None:
    try:
        spec = find_spec(name)
    except (ImportError, ValueError, AttributeError):
        return None
    if spec is None:
        return None
    locations = list(spec.submodule_search_locations or [])
    for location in locations:
        candidate = Path(location)
        if candidate.is_dir():
            return candidate
    origin = getattr(spec, "origin", None)
    if origin and origin not in ("built-in", "frozen"):
        candidate = Path(origin).parent
        if candidate.is_dir():
            return candidate
    return None


def _file_bytes(path: Path | None) -> int:
    if path is None:
        return 0
    try:
        return path.stat().st_size if path.is_file() else 0
    except OSError:
        return 0


def _weight_items(hub: Path) -> list[dict]:
    """Describe the known model weights without exposing absolute home paths."""
    transkun_dir = _package_dir("transkun")
    basic_pitch_dir = _package_dir("basic_pitch")
    transkun_pt = transkun_dir / "pretrained" / "2.0.pt" if transkun_dir else None
    transkun_conf = transkun_dir / "pretrained" / "2.0.conf" if transkun_dir else None
    beat_ckpt = hub / "checkpoints" / "beat_this-final0.ckpt"
    hdemucs_ckpt = hub / "torchaudio" / "models" / "hdemucs_high_trained.pt"
    basic_pitch_onnx = (basic_pitch_dir / "saved_models" / "icassp_2022" / "nmp.onnx"
                        if basic_pitch_dir else None)

    entries = [
        {
            "id": "transkun_weights", "label": "Transkun 2 权重", "location": "Transkun 包内默认权重",
            "paths": [p for p in (transkun_pt, transkun_conf) if p is not None],
            "primary": transkun_pt,
        },
        {
            "id": "beat_this_weights", "label": "Beat This! 节拍权重", "location": "Torch Hub 缓存",
            "paths": [beat_ckpt], "primary": beat_ckpt,
        },
        {
        "id": "hdemucs_weights", "label": "HDEMUCS 声部分离权重", "location": "Torch Hub 缓存",
            "paths": [hdemucs_ckpt], "primary": hdemucs_ckpt,
        },
        {
            "id": "basic_pitch_weights", "label": "Basic Pitch ONNX 模型", "location": "Basic Pitch 包内",
            "paths": [p for p in (basic_pitch_onnx,) if p is not None],
            "primary": basic_pitch_onnx,
        },
    ]
    result = []
    for entry in entries:
        paths = [p for p in entry["paths"] if p is not None]
        present = bool(paths) and all(p.is_file() for p in paths)
        result.append({
            "id": entry["id"],
            "label": entry["label"],
            "location": entry["location"],
            "present": present,
            "bytes": _file_bytes(entry.get("primary")) if present else 0,
        })
    return result


def collect_engine_status(torch_hub_dir: str | Path | None = None) -> dict:
    """Return a JSON-serialisable readiness snapshot for the engine page."""
    hub = _torch_hub_dir(torch_hub_dir)
    weights = _weight_items(hub)
    by_weight = {item["id"]: item for item in weights}
    modules_ok = {name: bool(_package_dir(name)) for name in PACKAGE_LABELS}

    modes = []
    for mode_id in MODE_ORDER:
        requirements = []
        missing = []
        for package in MODE_PACKAGES[mode_id]:
            ready = modules_ok.get(package, False)
            label = PACKAGE_LABELS.get(package, package)
            requirements.append({"kind": "package", "id": package, "label": label, "ready": ready})
            if not ready:
                missing.append(label)
        for weight_id in MODE_WEIGHTS[mode_id]:
            item = by_weight[weight_id]
            requirements.append({
                "kind": "weight", "id": weight_id, "label": item["label"],
                "ready": item["present"], "bytes": item["bytes"],
            })
            if not item["present"]:
                missing.append(item["label"])
        meta = MODE_DISPLAY[mode_id]
        modes.append({
            "id": mode_id,
            "name": {"piano": "钢琴独奏", "guitar": "吉他六线谱"}[mode_id],
            **meta,
            "ready": not missing,
            "missing": missing,
            "requirements": requirements,
        })

    total_bytes = sum(item["bytes"] for item in weights)
    return {
        "checkedAt": datetime.now().isoformat(timespec="seconds"),
        "probeMethod": "local package + weight-file check (no inference started)",
        "modes": modes,
        "cache": {"label": "本地模型权重缓存", "totalBytes": total_bytes, "items": weights},
    }


__all__ = ["collect_engine_status"]
