#!/usr/bin/env python3
"""Make one 30–60 s experiment clip for clean01 (P1).

Usage (from the project root):
    .venv\\Scripts\\python.exe tools\\preprocess.py --id clean01 ^
        --start 138.24 --end 197.54 --fade-ms 10 ^
        --title "One night" --artist "加賀谷玲"

Reads  曲目/<id>/00_source.mp3 (or another supported 00_source.* audio)
Writes 曲目/<id>/00_audio.wav (44.1 kHz / stereo / PCM16, 10 ms fades)
       曲目/<id>/00_meta.json

The full source stays untouched as 00_source.mp3.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import soundfile as sf


ROOT = Path(__file__).resolve().parents[1]
TARGET_SR = 44_100


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dbfs(value: float) -> float:
    return float(20.0 * math.log10(max(value, 1e-12)))


def main() -> int:
    parser = argparse.ArgumentParser(description="Decode/crop a small experiment clip.")
    parser.add_argument("--id", default="clean01")
    parser.add_argument("--start", type=float, required=True, help="clip start in seconds")
    parser.add_argument("--end", type=float, required=True, help="clip end in seconds")
    parser.add_argument("--fade-ms", type=float, default=10.0)
    parser.add_argument("--title", default="")
    parser.add_argument("--artist", default="")
    parser.add_argument("--why", default="steady-energy passage; start at the quietest 100 ms window near 138.2 s; end at the lowest-RMS 100 ms point near 197.5 s",
                        help="short note stored in meta.excerpt.why")
    args = parser.parse_args()

    folder = ROOT / "曲目" / args.id
    candidates = sorted(folder.glob("00_source.*"))
    if not candidates:
        raise SystemExit(f"source not found (expected 00_source.*): {folder}")
    source = candidates[0]
    audio_out = folder / "00_audio.wav"
    meta_out = folder / "00_meta.json"
    if not source.exists():
        raise SystemExit(f"source not found: {source}")
    if args.end <= args.start:
        raise SystemExit("--end must be larger than --start")

    info = sf.info(str(source))
    data, sr = sf.read(str(source), dtype="float32", always_2d=True)
    source_frames = int(data.shape[0])
    source_duration = source_frames / sr

    note = ""
    if sr != TARGET_SR:
        from scipy.signal import resample_poly

        g = math.gcd(TARGET_SR, sr)
        data = resample_poly(data, TARGET_SR // g, sr // g, axis=0).astype("float32")
        note = f"resampled {sr} -> {TARGET_SR} Hz"
        sr = TARGET_SR

    start = max(0.0, args.start)
    end = min(source_duration, args.end)
    if end - start < 1.0:
        raise SystemExit("selected clip is shorter than 1 second")
    a = int(round(start * sr))
    b = int(round(end * sr))
    clip = data[a:b].copy()

    fade_frames = min(int(round(args.fade_ms * sr / 1000.0)), len(clip) // 2)
    if fade_frames > 0:
        ramp = (0.5 - 0.5 * np.cos(np.pi * np.linspace(0.0, 1.0, fade_frames,
                                                         dtype="float32")))
        clip[:fade_frames] *= ramp[:, None]
        clip[-fade_frames:] *= ramp[::-1, None]

    sf.write(str(audio_out), clip, sr, subtype="PCM_16")
    check, check_sr = sf.read(str(audio_out), dtype="float32", always_2d=True)
    if check_sr != sr or check.shape[0] != len(clip):
        raise SystemExit("written WAV failed the round-trip check")

    peak = float(np.max(np.abs(clip))) if clip.size else 0.0
    rms = float(np.sqrt(np.mean(np.square(clip)))) if clip.size else 0.0
    source_peak = float(np.max(np.abs(data))) if data.size else 0.0
    # 50 ms RMS envelope: report the first/last frame above a conservative -50 dBFS.
    frame = max(1, int(0.05 * sr))
    nframes = len(clip) // frame
    env = (np.sqrt(np.mean(np.square(clip[:nframes * frame].reshape(nframes, frame, -1)), axis=(1, 2)))
           if nframes else np.array([], dtype="float32"))
    active = np.flatnonzero(env > 10 ** (-50.0 / 20.0)) if nframes else np.array([], dtype=int)
    leading_silence = float(active[0] * frame / sr) if len(active) else None
    trailing_silence = float((len(clip) - (active[-1] + 1) * frame) / sr) if len(active) else None

    meta = {
        "schemaVersion": "2.1",
        "id": args.id,
        "title": args.title,
        "artist": args.artist,
        "source": {
            "file": source.name,
            "format": info.format,
            "subtype": info.subtype,
            "sample_rate_hz": int(info.samplerate),
            "channels": int(info.channels),
            "frames": int(info.frames),
            "duration_s": round(source_duration, 6),
            "peak_dbfs": round(dbfs(source_peak), 3),
            "sha256": sha256_file(source),
        },
        "excerpt": {
            "start_s": round(start, 6),
            "end_s": round(end, 6),
            "duration_s": round(len(clip) / sr, 6),
            "frames": int(len(clip)),
            "fade_ms": float(args.fade_ms),
            "why": args.why,
        },
        "audio": {
            "file": "00_audio.wav",
            "sample_rate_hz": int(sr),
            "channels": int(clip.shape[1]),
            "frames": int(len(clip)),
            "duration_s": round(len(clip) / sr, 6),
            "subtype": "PCM_16",
            "peak_dbfs": round(dbfs(peak), 3),
            "rms_dbfs": round(dbfs(rms), 3),
            "clipped_samples": int(np.count_nonzero(np.abs(clip) >= 0.999)),
            "leading_silence_s": None if leading_silence is None else round(leading_silence, 3),
            "trailing_silence_s": None if trailing_silence is None else round(trailing_silence, 3),
        },
        "notes": [
            "Full source is kept untouched as 00_source.mp3.",
            "This clip is the single experimental clip for P1/P2; no gold standard exists yet.",
            "Audio is user-provided. Keep it local; do not redistribute without permission.",
        ],
    }
    if note:
        meta["notes"].append(note)
    meta_out.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"source: {source}  ({source_duration:.3f} s, {info.samplerate} Hz, {info.channels} ch)")
    print(f"clip  : {start:.3f}–{end:.3f} s -> {audio_out} ({len(clip) / sr:.3f} s)")
    print(f"audio : {sr} Hz, {clip.shape[1]} ch, peak {dbfs(peak):.2f} dBFS, rms {dbfs(rms):.2f} dBFS")
    print(f"meta  : {meta_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
