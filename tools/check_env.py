#!/usr/bin/env python3
"""P0 environment and smoke check for 跟弹学习页_v2.

Run from the project root:
    .venv\\Scripts\\python.exe tools\\check_env.py

Exit code 0 = all required checks passed (a GPU is optional).
"""

from __future__ import annotations

import importlib.metadata as metadata
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


REQUIRED = ("numpy", "scipy", "soundfile", "mido", "mir_eval")
failures: list[str] = []


def fail(message: str) -> None:
    failures.append(message)
    print(f"[FAIL] {message}")


def check_python() -> None:
    print("== Environment ==")
    print(f"python      : {sys.version.split()[0]}")
    print(f"executable  : {sys.executable}")
    print(f"platform    : {platform.platform()}")
    print(f"cpu_count   : {os.cpu_count()}")
    if sys.version_info < (3, 10):
        fail(f"Python {sys.version.split()[0]} is older than 3.10")


def check_gpu() -> None:
    """GPU is informational only: the CPU path must remain usable."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        print("gpu         : not detected (OK: CPU mode is supported)")
        return
    try:
        result = subprocess.run(
            [exe, "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        gpu = result.stdout.strip().splitlines()
        if result.returncode == 0 and gpu:
            print("gpu         : " + " | ".join(gpu) + "  (optional)")
        else:
            print("gpu         : nvidia-smi returned no GPU (OK: CPU mode is supported)")
    except Exception as exc:  # GPU is optional; never fail the gate for it
        print(f"gpu         : query skipped ({exc})")


def check_packages() -> None:
    print("\n== Python packages ==")
    for name in REQUIRED:
        try:
            module = __import__(name)
            version = metadata.version(name)
            print(f"[PASS] import {name:<10} {version}  ({module.__file__})")
        except Exception as exc:
            fail(f"cannot import {name}: {exc}")


def check_audio_roundtrip() -> None:
    print("\n== Smoke tests ==")
    try:
        import numpy as np
        import soundfile as sf

        with tempfile.TemporaryDirectory(prefix="跟弹_p0_audio_") as td:
            path = Path(td) / "smoke.wav"
            sample_rate = 44_100
            frames = sample_rate // 4
            t = np.arange(frames, dtype="float32") / sample_rate
            signal = (0.1 * np.sin(2 * np.pi * 440.0 * t)).astype("float32")
            sf.write(path, signal, sample_rate, subtype="PCM_16")
            y, read_sr = sf.read(path, dtype="float32")
            assert read_sr == sample_rate
            assert y.shape[0] == frames
            assert float(np.max(np.abs(y))) > 0.05

        formats = getattr(sf, "available_formats", lambda: {})()
        mp3 = "yes" if "MP3" in formats else "no"
        print(f"[PASS] soundfile WAV roundtrip: {sample_rate} Hz, {frames} frames; MP3 support: {mp3}")
    except Exception as exc:
        fail(f"soundfile WAV roundtrip failed: {exc}")


def check_midi_roundtrip() -> None:
    try:
        import mido

        midi = mido.MidiFile(ticks_per_beat=480)
        track = mido.MidiTrack()
        midi.tracks.append(track)
        track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(120), time=0))
        track.append(mido.Message("note_on", note=60, velocity=80, time=0))
        track.append(mido.Message("note_off", note=60, velocity=0, time=480))

        with tempfile.TemporaryDirectory(prefix="跟弹_p0_midi_") as td:
            path = Path(td) / "smoke.mid"
            midi.save(path)
            back = mido.MidiFile(path)
            messages = [msg for tr in back.tracks for msg in tr if not msg.is_meta]
            note_ons = [msg for msg in messages if msg.type == "note_on" and msg.velocity > 0]
            assert back.ticks_per_beat == 480
            assert len(note_ons) == 1 and note_ons[0].note == 60

        print("[PASS] mido MIDI roundtrip: one note, PPQ 480")
    except Exception as exc:
        fail(f"mido MIDI roundtrip failed: {exc}")


def check_mir_eval() -> None:
    try:
        import mir_eval

        assert hasattr(mir_eval.transcription, "precision_recall_f1_overlap")
        print("[PASS] mir_eval.transcription.precision_recall_f1_overlap available")
    except Exception as exc:
        fail(f"mir_eval transcription helper missing: {exc}")


def check_project_dirs() -> None:
    print("\n== Project directories ==")
    root = Path(__file__).resolve().parents[1]
    for name in ("曲目", "eval", "tools", "dist", "logs"):
        path = root / name
        if path.is_dir():
            print(f"[PASS] {path}")
        else:
            fail(f"missing directory: {path}")


def main() -> int:
    print("P0 environment check — 跟弹学习页_v2")
    print("-" * 56)
    check_python()
    check_gpu()
    check_packages()
    print()
    check_audio_roundtrip()
    check_midi_roundtrip()
    check_mir_eval()
    check_project_dirs()
    print("\n" + "=" * 56)
    if failures:
        print(f"RESULT: FAIL ({len(failures)} problem(s))")
        for item in failures:
            print(f"  - {item}")
        return 1
    print("RESULT: PASS — P0 environment is ready (CPU path).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
