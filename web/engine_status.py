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
        "badge": "钢琴 · 独立工作区",
        "engine": "Transkun 2 + Beat This!",
        "bestFor": "优先用较纯净的钢琴独奏录音；尽量避开人声、吉他、鼓或其它乐器",
        "description": "请尽量找较纯净的钢琴曲目。Transkun 2 识别钢琴音符，Beat This! 估计节拍；保留踏板与钢琴细节，量化到五线谱、卷帘与 MIDI。含人声/鼓/其它乐器的混音不能保证准确。",
    },
    "guitar": {
        "badge": "吉他 · 独立工作区",
        "engine": "干净吉他：SynthTab TabCNNx4 直接六弦/品位模型；混音回退：HTDemucs_6s + Basic Pitch + TabSampler",
        "bestFor": "优先用较纯净的吉他独奏/清唱伴奏录音；混音准确率明显较低",
        "description": "请尽量找较纯净的吉他曲目。六轨能量显示吉他 ≥97% 时用 SynthTab 吉他模型直接识别每弦每品并补回重复拨弦；吉他不可闻或以人声/钢琴/鼓为主时不要期待吉他谱。含其它乐器的混音改走 HTDemucs_6s 独立吉他轨 + 串音剔除 + Basic Pitch + TabSampler 保守回退。",
    },
}

PACKAGE_LABELS = {
    "torch": "PyTorch",
    "torchaudio": "torchaudio",
    "transkun": "Transkun 2",
    "beat_this": "Beat This!",
    "basic_pitch": "Basic Pitch",
    "demucs": "Demucs HTDemucs_6s",
    "huggingface_hub": "Hugging Face Hub",
    "safetensors": "safetensors",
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
    "guitar": ("torch", "torchaudio", "demucs", "huggingface_hub", "safetensors",
                "basic_pitch", "onnxruntime", "librosa", "beat_this", "music21", "verovio"),
}

MODE_WEIGHTS = {
    "piano": ("transkun_weights", "beat_this_weights"),
    "guitar": ("demucs6s_weights", "synthtab_weights", "basic_pitch_weights", "beat_this_weights"),
}
DEMUCS6S_RELATIVE = (
    "demucs_hf/models--adefossez--HTDemucs-6s/snapshots/"
    "3c5ee475be622df764938de97e4281a7b07ffa58/5c90dfd2.safetensors"
)
# Plain FP32 ONNX export derived from SynthTab's official GuitarSet checkpoint.
# Installed by engine_repair under the same Torch Hub cache.
SYNTHTAB_RELATIVE = "guitar_models/synthtab_guitarset_fp32.onnx"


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
    demucs6s_ckpt = hub / DEMUCS6S_RELATIVE
    synthtab_ckpt = hub / SYNTHTAB_RELATIVE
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
            "id": "demucs6s_weights", "label": "HTDemucs_6s 吉他六轨分离权重",
            "location": "Torch Hub / demucs_hf 缓存", "paths": [demucs6s_ckpt],
            "primary": demucs6s_ckpt,
        },
        {
            "id": "synthtab_weights", "label": "SynthTab 吉他六弦/品位模型权重",
            "location": "Torch Hub / guitar_models 缓存", "paths": [synthtab_ckpt],
            "primary": synthtab_ckpt,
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
