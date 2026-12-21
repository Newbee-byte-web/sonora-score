#!/usr/bin/env python3
"""Build the P2 minimal piano-roll payload (60_roll.json) from notes JSON.

Usage:
    .venv\\Scripts\\python.exe tools\\build_roll.py --id clean01

Reads  曲目/<id>/20_perf_primary.json
       曲目/<id>/00_meta.json (for title / audio duration)
Writes 曲目/<id>/60_roll.json

60_roll.json is the P2-only milliseconds format; the P3 score code (ticks, PPQ 480)
is a different file (60_score_code.json).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the P2 roll payload.")
    parser.add_argument("--id", default="clean01")
    parser.add_argument("--force", action="store_true", help="allow notes ending after the audio duration")
    args = parser.parse_args()

    folder = ROOT / "曲目" / args.id
    src = folder / "20_perf_primary.json"
    meta_path = folder / "00_meta.json"
    out = folder / "60_roll.json"
    if not src.exists():
        raise SystemExit(f"notes JSON not found: {src}")

    notes_doc = json.loads(src.read_text(encoding="utf-8"))
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    audio_ms = meta.get("audio", {}).get("duration_s")
    if audio_ms is None:
        audio_ms = max((float(n["offset_s"]) for n in notes_doc["notes"]), default=0.0) * 1000
    duration_ms = int(round(float(audio_ms) * 1000))

    notes = []
    for i, n in enumerate(notes_doc["notes"]):
        on_ms = int(round(float(n["onset_s"]) * 1000))
        off_ms = int(round(float(n["offset_s"]) * 1000))
        pitch = int(round(float(n["pitch"])))
        vel = int(round(float(n.get("velocity") or 64)))
        if on_ms < 0:
            raise SystemExit(f"note #{i} has negative onset: {n}")
        if off_ms <= on_ms:
            raise SystemExit(f"note #{i} has off <= on: {on_ms}, {off_ms}")
        if off_ms > duration_ms:
            if args.force:
                off_ms = duration_ms
            else:
                raise SystemExit(f"note #{i} ends after audio ({off_ms} > {duration_ms})")
        if not (21 <= pitch <= 108):
            raise SystemExit(f"note #{i} pitch out of 88-key range: {pitch}")
        notes.append({"onMs": on_ms, "offMs": off_ms, "pitch": pitch, "vel": vel})

    notes.sort(key=lambda n: (n["onMs"], n["pitch"], n["offMs"]))
    roll = {
        "schemaVersion": "2.1",
        "id": args.id,
        "title": meta.get("title") or notes_doc.get("title") or args.id,
        "artist": meta.get("artist") or "",
        "audioFile": "00_audio.wav",
        "source": "20_perf_primary.json",
        "durationMs": duration_ms,
        "noteCount": len(notes),
        "notes": notes,
    }
    out.write_text(json.dumps(roll, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{args.id}: {len(notes)} notes, duration {duration_ms} ms -> {out}")
    print(f"first: {notes[0] if notes else None}")
    print(f"last : {notes[-1] if notes else None}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
