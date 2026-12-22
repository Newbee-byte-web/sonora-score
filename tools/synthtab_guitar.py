#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SynthTab guitar-tablature model (official GuitarSet-finetuned weights).

This is the clean-guitar path introduced after the v1.6 feedback: instead of
detecting pitches and guessing fingerings afterwards, a CNN predicts one of
21 classes (silence or frets 0..19) for each of the six strings on every CQT
frame.  We decode those frames to note events here.

Upstream: https://github.com/yongyizang/SynthTab (ICASSP 2024)
Checkpoint: demo_embedding/pretrained_models/finetuned/GuitarSet.pt
  Git blob 472a0f6bec165852fc4ed65ad0d34e566ce08578
  original SHA256 03c9486d1481472cde8668c04411be2e4314c7e4549268d194aa587aecd1b9c2
The product cache stores a fresh FP32 ONNX export (no pickled classes/functions),
loaded through the already-installed onnxruntime CPU engine.  It produces the
same frame labels as the Torch weights on our evaluation and runs about twice
as fast.  Upstream repository LICENSE is CC BY 4.0.  SynthTab's synthetic
*dataset* is separately marked CC BY-NC 4.0, so check upstream terms before
commercial redistribution.

The frame classifier cannot see a re-attack when the same fret stays selected.
Basic Pitch note events (already a Sonar dependency) supply only those missing
onset boundaries; all pitch/string/fret decisions stay with SynthTab.
"""
from __future__ import annotations

import hashlib
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
from torch import nn
import torch.nn.functional as F


ROOT = Path(__file__).resolve().parents[1]
UPSTREAM_REPO = "yongyizang/SynthTab"
UPSTREAM_REVISION = "6136f79d04d8627f1fec57d31cd5667db9854bbc"
UPSTREAM_CHECKPOINT = "demo_embedding/pretrained_models/finetuned/GuitarSet.pt"
UPSTREAM_CHECKPOINT_GIT_BLOB = "472a0f6bec165852fc4ed65ad0d34e566ce08578"
UPSTREAM_CHECKPOINT_SHA256 = "03c9486d1481472cde8668c04411be2e4314c7e4549268d194aa587aecd1b9c2"
WEIGHT_RELATIVE = Path("guitar_models") / "synthtab_guitarset_fp32.onnx"
WEIGHT_BYTES = 52_567_478
WEIGHT_SHA256 = "52a81db20509f4c28f3177bf7ce96034952fb3eb090e24dd0d56e98010b308ae"
WEIGHT_LICENSE = "CC BY 4.0 (upstream SynthTab repository LICENSE; dataset separately CC BY-NC 4.0)"
MODEL_PARAMETERS = 13_141_374

SAMPLE_RATE = 22050
HOP_LENGTH = 512
N_BINS = 192
BINS_PER_OCTAVE = 24
FRAME_WIDTH = 9
TUNING = (40, 45, 50, 55, 59, 64)
NUM_FRETS = 20  # classes 0..19 are frets; class 20 is silence
MODEL_MAX_FRET = 19

# Decoding values selected on six held-out-by-split GuitarSet recordings.
DECODE_DEFAULTS = {
    "threshold": 0.30,
    "minimum_note_frames": 4,
    "minimum_confidence": 0.50,
    "onset_split_min_separator_s": 0.12,
    "onset_helper_min_confidence": 0.20,
}


def weight_path(hub_dir: str | Path | None = None) -> Path:
    if hub_dir is None:
        from guitar_isolate import _torch_hub_dir
        hub_dir = _torch_hub_dir()
    return Path(hub_dir) / WEIGHT_RELATIVE


def weight_status(hub_dir: str | Path | None = None) -> dict:
    path = weight_path(hub_dir)
    try:
        present = path.is_file() and path.stat().st_size == WEIGHT_BYTES
    except OSError:
        present = False
    return {"present": present, "bytes": path.stat().st_size if path.is_file() else 0,
            "expectedBytes": WEIGHT_BYTES, "path": str(path)}


class _OutputLayer(nn.Module):
    """Parameter-name-compatible wrapper for SoftmaxGroups' linear layer."""
    def __init__(self, dim_in: int = 512, dim_out: int = 126):
        super().__init__()
        self.output_layer = nn.Linear(dim_in, dim_out)

    def forward(self, x):
        return self.output_layer(x)


class SynthTabGuitarNet(nn.Module):
    """TabCNN with model_complexity=4, trained by SynthTab on GuitarSet.

    We accept already windowed CQT tensors [N, 1, 192, 9].  Parameter names
    match the official state dict exactly; only the inference-time layers are
    kept (dropout disabled in eval).
    """
    def __init__(self):
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv2d(1, 128, (3, 3)),
            nn.ReLU(inplace=True),
            nn.Conv2d(128, 256, (3, 3)),
            nn.ReLU(inplace=True),
            nn.Conv2d(256, 256, (3, 3)),
            nn.ReLU(inplace=True),
            nn.MaxPool2d((2, 2)),
            nn.Dropout(0.25),
        )
        self.dense = nn.Sequential(
            nn.Linear(256 * 93 * 1, 512),
            nn.ReLU(inplace=True),
            nn.Dropout(0.50),
            _OutputLayer(512, 126),
        )

    def forward(self, windows):
        embeddings = self.conv(windows).flatten(1)
        return self.dense(embeddings)


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_model(path: str | Path | None = None):
    """Load the FP32 ONNX runtime session (CPU, no pickled Python objects)."""
    import onnxruntime as ort
    path = Path(path) if path is not None else weight_path()
    if not path.is_file():
        raise FileNotFoundError(
            "吉他六弦/品位模型 SynthTab 权重未安装（约52.6 MB）。请到 Sonora 转谱引擎页点“一键补全”，"
            "或在 Sonora 已停止时重跑 安装Sonora.cmd 后重试。")
    if path.stat().st_size != WEIGHT_BYTES:
        raise ValueError(
            f"SynthTab 权重大小不符（{path.stat().st_size} != {WEIGHT_BYTES}）。请重新在引擎页一键补全。")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 0
    options.inter_op_num_threads = 1
    return ort.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])


def cqt_features(audio: np.ndarray) -> np.ndarray:
    """Match amt-tools CQT(sample_rate=22050,hop=512,n_bins=192,bpo=24) input.

    Features are magnitude VQT with gamma=0, peak-referenced dB normalized to
    the training range [0,1], float32 [192 frames, T].  Audio is already mono
    at 22.05 kHz.  Peak normalization is kept for parity with the published
    evaluation pipeline; dB normalization makes it gain-invariant downstream.
    """
    import librosa
    audio = librosa.util.normalize(np.asarray(audio, dtype=np.float32), norm=np.inf)
    vqt = librosa.vqt(y=audio, sr=SAMPLE_RATE, hop_length=HOP_LENGTH,
                      fmin=librosa.note_to_hz("C1"), n_bins=N_BINS,
                      bins_per_octave=BINS_PER_OCTAVE, gamma=0)
    mag = np.abs(vqt)
    db = librosa.amplitude_to_db(mag, ref=np.max)
    return (db / 80.0 + 1.0).astype(np.float32)


def infer_probs(session, audio: np.ndarray, *, batch_size: int = 128) -> tuple[np.ndarray, np.ndarray]:
    """Return [T,6,21] softmax probabilities and frame-center times in seconds."""
    import librosa
    feats = cqt_features(audio)  # [192,T]
    t = feats.shape[1]
    padded = np.pad(feats, ((0, 0), (FRAME_WIDTH // 2, FRAME_WIDTH // 2)), mode="constant")
    # [192,T,9] -> [T,192,9] -> [T,1,192,9]
    windows = np.lib.stride_tricks.sliding_window_view(padded, FRAME_WIDTH, axis=1).transpose(1, 0, 2)
    pieces = []
    for start in range(0, t, max(1, int(batch_size))):
        batch = np.ascontiguousarray(windows[start:start + batch_size])[:, None, :, :].astype(np.float32)
        logits = session.run(["logits"], {"windows": batch})[0].astype(np.float32).reshape(-1, 6, NUM_FRETS + 1)
        logits -= logits.max(axis=-1, keepdims=True)
        weights = np.exp(logits)
        pieces.append((weights / weights.sum(axis=-1, keepdims=True)).astype(np.float32))
    probs = np.concatenate(pieces, axis=0).astype(np.float32)
    times = librosa.frames_to_time(np.arange(t), sr=SAMPLE_RATE, hop_length=HOP_LENGTH)
    return probs, times


def _onset_map(raw_onsets, minimum_confidence: float) -> dict[int, list[float]]:
    """Basic Pitch is used only to locate repeated-attack boundaries."""
    by_pitch: dict[int, list[float]] = defaultdict(list)
    for event in raw_onsets or []:
        if isinstance(event, dict):
            start = float(event.get("onset", event.get("start", 0.0)))
            pitch = int(event.get("pitch", 0))
            amp = float(event.get("confidence", event.get("amplitude", event.get("amp", 1.0))))
        else:
            start, _end, pitch, amp = event[:4]
            start, pitch, amp = float(start), int(pitch), float(amp)
        if amp >= float(minimum_confidence):
            by_pitch[pitch].append(start)
    return {p: sorted(set(v)) for p, v in by_pitch.items()}


def decode_probs(probs: np.ndarray, times: np.ndarray, raw_onsets=None, *,
                 threshold: float | None = None,
                 minimum_note_frames: int | None = None,
                 minimum_confidence: float | None = None,
                 onset_split_min_separator_s: float | None = None,
                 onset_helper_min_confidence: float | None = None) -> tuple[list[dict], dict]:
    """Decode frame probabilities to note events, splitting repeated attacks.

    Returns ``(notes, stats)``.  ``notes`` use the same field names as the
    existing guitar note contract (plus model evidence).  Onset helper events
    never add a pitch/fret: they can only split an existing SynthTab run when
    the same sounding pitch is already selected on its string.
    """
    d = dict(DECODE_DEFAULTS)
    overrides = {
        "threshold": threshold, "minimum_note_frames": minimum_note_frames,
        "minimum_confidence": minimum_confidence,
        "onset_split_min_separator_s": onset_split_min_separator_s,
        "onset_helper_min_confidence": onset_helper_min_confidence,
    }
    for k, v in overrides.items():
        if v is not None:
            d[k] = v
    th = float(d["threshold"]); min_frames = int(d["minimum_note_frames"])
    min_conf = float(d["minimum_confidence"]); sep = float(d["onset_split_min_separator_s"])
    if probs.ndim != 3 or probs.shape[1:] != (6, NUM_FRETS + 1) or len(times) != len(probs):
        raise ValueError(f"unexpected SynthTab probability shape {probs.shape}")
    seq_all = np.argmax(probs, axis=-1)
    conf = np.max(probs, axis=-1)
    hop = float(times[1] - times[0]) if len(times) > 1 else HOP_LENGTH / SAMPLE_RATE
    by_pitch = _onset_map(raw_onsets, float(d["onset_helper_min_confidence"]))
    notes: list[dict] = []
    stats = {"rawFrameRuns": 0, "droppedBelowThresholdOrShort": 0,
             "splitPointsFromOnsetHelper": 0, "droppedSubRuns": 0}
    for s in range(6):
        seq = seq_all[:, s]
        active = (seq < NUM_FRETS) & (conf[:, s] >= th)
        # one-frame same-fret hole = decode flicker, not a new note
        for i in range(1, len(active) - 1):
            if not active[i] and active[i - 1] and active[i + 1] and seq[i - 1] == seq[i + 1]:
                active[i] = True
                seq[i] = seq[i - 1]
        chunks = []
        start = 0
        for i in range(1, len(active) + 1):
            if i == len(active) or active[i] != active[start] or (active[start] and seq[i] != seq[start]):
                if active[start]:
                    chunks.append([start, i, int(seq[start])])
                start = i
        stats["rawFrameRuns"] += len(chunks)
        for st, en, fret in chunks:
            if fret > MODEL_MAX_FRET:
                stats["droppedBelowThresholdOrShort"] += 1
                continue
            pitch = TUNING[s] + fret
            cuts = []
            for onset in by_pitch.get(pitch, []):
                if times[st] + sep < onset < times[en - 1] - sep * 0.5:
                    ix = int(round(onset / hop))
                    ix = max(st + min_frames, min(en - min_frames, ix))
                    if st + min_frames <= ix <= en - min_frames:
                        cuts.append(ix)
            cuts = sorted(set(cuts))
            stats["splitPointsFromOnsetHelper"] += len(cuts)
            bounds = [st] + cuts + [en]
            for a, b in zip(bounds, bounds[1:]):
                if b - a < min_frames:
                    stats["droppedSubRuns"] += 1
                    continue
                frame_conf = conf[a:b, s]
                mean_conf = float(np.mean(frame_conf))
                if mean_conf < min_conf:
                    stats["droppedSubRuns"] += 1
                    continue
                mean_conf = max(0.0, min(1.0, mean_conf))
                notes.append({
                    "pitch": int(pitch), "onset_s": round(float(times[a]), 6),
                    "offset_s": round(float(times[b - 1] + hop), 6),
                    "velocity": int(max(1, min(127, round(mean_conf * 127)))),
                    "confidence": round(mean_conf, 5),
                    "string": s, "fret": int(fret), "stringNumber": 6 - s,
                    "positionPosterior": round(mean_conf, 5), "alternatives": [],
                    "frameCount": b - a,
                    "confidenceKind": "mean_frame_softmax",
                })
    notes.sort(key=lambda n: (n["onset_s"], n["pitch"], n["offset_s"], n["string"], n["fret"]))
    for i, n in enumerate(notes):
        n["noteId"] = f"g{i:04d}"
    return notes, stats


def transcribe_pure(audio_path: str | Path, raw_onsets, *, weights: str | Path | None = None,
                    decode_overrides: dict | None = None) -> tuple[list[dict], dict]:
    """Load model, infer on one clean guitar recording, decode note events."""
    import librosa
    model = load_model(weights)
    audio, sr = librosa.load(str(audio_path), sr=SAMPLE_RATE, mono=True, res_type="kaiser_best")
    if sr != SAMPLE_RATE:
        raise ValueError(f"unexpected sample rate {sr}")
    probs, times = infer_probs(model, audio)
    opts = dict(decode_overrides or {})
    notes, stats = decode_probs(probs, times, raw_onsets, **opts)
    stats["modelParameters"] = MODEL_PARAMETERS
    stats["frameCount"] = int(len(times))
    return notes, stats


__all__ = ["UPSTREAM_REPO", "UPSTREAM_REVISION", "UPSTREAM_CHECKPOINT", "WEIGHT_RELATIVE",
           "WEIGHT_BYTES", "WEIGHT_SHA256", "weight_path", "weight_status", "load_model",
           "cqt_features", "infer_probs", "decode_probs", "transcribe_pure", "DECODE_DEFAULTS"]
