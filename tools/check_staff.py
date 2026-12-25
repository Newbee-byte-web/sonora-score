#!/usr/bin/env python3
"""Check the staff view's MusicXML semantics against 60_score_code.json.

Usage:
    .venv\\Scripts\\python.exe tools\\check_staff.py --id clean01

MusicXML splits notes at barlines/voices and marks them with ties.  This
merges tie chains and checks every sounding (start, end, pitch) against
the score code.  The treble/bass split is display-only, at MIDI 60.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from music21 import converter


ROOT = Path(__file__).resolve().parents[1]


def merged_notes(part) -> tuple[list[tuple[float, float, int]], int, int]:
    """Return (start_q, end_q, midi), orphan_count, still_open_count."""
    notes = sorted(part.flatten().notes, key=lambda n: (round(float(n.offset), 4), n.pitch.midi))
    open_by_pitch: dict[int, list] = {}
    merged: list[tuple[float, float, int]] = []
    orphan = 0
    for n in notes:
        start = round(float(n.offset), 4)
        # Add the exact fractions before rounding. For triplet chains,
        # round(start) + round(1/3) accumulates 1e-4 errors; the written
        # endpoint (start + quarterLength) is the correct reconciliation.
        end = round(float(n.offset) + float(n.quarterLength), 4)
        tt = n.tie.type if n.tie else None
        key = int(n.pitch.midi)
        if tt == "start":
            if key in open_by_pitch:
                orphan += 1
            open_by_pitch[key] = [start, end, key]
        elif tt in ("continue", "stop"):
            if key not in open_by_pitch:
                orphan += 1
                continue
            open_by_pitch[key][1] = end
            if tt == "stop":
                merged.append(tuple(open_by_pitch.pop(key)))
        else:
            if key in open_by_pitch:
                orphan += 1
            merged.append((start, end, key))
    merged.extend(tuple(v) for v in open_by_pitch.values())
    return sorted(merged), orphan, len(open_by_pitch)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--id", default="clean01")
    args = parser.parse_args()
    folder = ROOT / "曲目" / args.id
    score_doc = json.loads((folder / "60_score_code.json").read_text(encoding="utf-8"))
    pages = json.loads((folder / "60_staff_pages.json").read_text(encoding="utf-8"))
    musicxml = folder / "43_score_hands.musicxml"
    score = converter.parse(str(musicxml))
    failures: list[str] = []

    def check(ok: bool, label: str) -> None:
        print(("[PASS] " if ok else "[FAIL] ") + label)
        if not ok:
            failures.append(label)

    check(len(score.parts) == 2, f"MusicXML has 2 display staves (found {len(score.parts)})")
    expected_by_staff = [[], []]
    ornaments = score_doc.get("ornaments") or {}
    event_ids = score_doc.get("eventIds") or []
    tick = 0
    for i, (dt, midi, dur, vel, hand) in enumerate(score_doc["code"]):
        tick += dt
        ornament = ornaments.get(event_ids[i]) if i < len(event_ids) else None
        start_q = round(tick / float(score_doc["div"]), 4)
        end_q = start_q if isinstance(ornament, dict) and ornament.get("kind") == "grace" else round((tick + int(dur)) / float(score_doc["div"]), 4)
        expected_by_staff[0 if int(midi) >= 60 else 1].append(
            (start_q, end_q, int(midi)))
    total = 0
    for i, part in enumerate(score.parts[:2]):
        merged, orphan, still_open = merged_notes(part)
        total += len(merged)
        check(orphan == 0 and still_open == 0, f"staff {i + 1}: tie chains are complete")
        check(merged == sorted(expected_by_staff[i]),
              f"staff {i + 1}: {len(merged)} merged notes equal score code")
    check(total == score_doc["noteCount"], f"both staves total {total} = {score_doc['noteCount']} notes")
    check(pages.get("displaySplitPitch") == 60, "display split pitch = 60 in 60_staff_pages.json")
    check(pages.get("notesOnTop") == len(expected_by_staff[0]) and
          pages.get("notesOnBottom") == len(expected_by_staff[1]),
          "staff page metadata counts match the display split")
    check(pages.get("pageCount") == len(pages.get("pages", [])) and pages.get("pageCount", 0) > 0,
          f"staff pages JSON has {pages.get('pageCount')} rendered pages")
    check(all("<svg" in s and "</svg>" in s for s in pages.get("pages", [])),
          "every staff page is SVG markup")

    print()
    print("RESULT: " + ("PASS" if not failures else f"FAIL ({len(failures)})"))
    for f in failures:
        print("  - " + f)
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
