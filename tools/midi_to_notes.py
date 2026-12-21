#!/usr/bin/env python3
"""Convert a Transkun output MIDI into the canonical notes JSON (P2).

Usage:
    .venv\\Scripts\\python.exe tools\\midi_to_notes.py --id clean01 ^
        --runtime-seconds 36.6 --device cpu

Reads  曲目/<id>/20_perf_primary.mid  (+ 00_meta.json if present)
Writes 曲目/<id>/20_perf_primary.json

The JSON fields used by tools/eval.py are:
    notes: [{pitch, onset_s, offset_s, velocity}, ...]
Sustain pedal CC64 on/off intervals are stored separately as [[on_s, off_s], ...].
Pedal extension of note offsets is NOT applied (keeps the P1 pilot convention).
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import mido

from eval import load_notes  # same folder; used as the single MIDI->notes reader


ROOT = Path(__file__).resolve().parents[1]


def _pedal_intervals(path: Path) -> list[list[float]]:
    midi = mido.MidiFile(str(path))
    t = 0.0
    down: float | None = None
    intervals: list[list[float]] = []
    for msg in midi:
        t += float(msg.time)  # delta seconds while iterating a MidiFile
        if msg.type == "control_change" and msg.control == 64:
            if msg.value >= 64 and down is None:
                down = t
            elif msg.value < 64 and down is not None:
                if t > down:
                    intervals.append([round(down, 6), round(t, 6)])
                down = None
    if down is not None and midi.length > down:
        intervals.append([round(down, 6), round(float(midi.length), 6)])
    return intervals


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert a performance MIDI to canonical notes JSON.")
    parser.add_argument("--id", default="clean01")
    parser.add_argument("--runtime-seconds", type=float, default=None)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--model", default="Transkun V2 (pip transkun 2.0.1 default checkpoint)")
    args = parser.parse_args()

    folder = ROOT / "曲目" / args.id
    midi_path = folder / "20_perf_primary.mid"
    out_path = folder / "20_perf_primary.json"
    meta_path = folder / "00_meta.json"
    if not midi_path.exists():
        raise SystemExit(f"MIDI not found: {midi_path}")

    notes = load_notes(midi_path)
    notes = [
        {"pitch": int(round(n["pitch"])),
         "onset_s": round(float(n["onset_s"]), 6),
         "offset_s": round(float(n["offset_s"]), 6),
         "velocity": int(n["velocity"]) if n.get("velocity") is not None else None}
        for n in notes
    ]
    pedal = _pedal_intervals(midi_path)
    duration_s = None
    title = ""
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        duration_s = meta.get("audio", {}).get("duration_s")
        title = meta.get("title", "")

    payload = {
        "schemaVersion": "2.1",
        "id": args.id,
        "title": title,
        "audio": "00_audio.wav",
        "sourceMidi": "20_perf_primary.mid",
        "model": args.model,
        "device": args.device,
        "runtimeSeconds": args.runtime_seconds,
        "audioDurationSeconds": duration_s,
        "pedalExtensionApplied": False,
        "noteCount": len(notes),
        "notes": notes,
        "pedal": pedal,
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    last_off = max((n["offset_s"] for n in notes), default=0.0)
    print(f"{args.id}: {len(notes)} notes, {len(pedal)} pedal intervals, "
          f"last offset {last_off:.3f} s -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
