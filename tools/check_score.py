#!/usr/bin/env python3
"""Reconcile 60_score_code.json with 43_score_hands.mid (Gate G22b support).

Usage:
    .venv\\Scripts\\python.exe tools\\check_score.py --id clean01
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import mido


ROOT = Path(__file__).resolve().parents[1]


def midi_tick_notes(path: Path) -> list[dict]:
    midi = mido.MidiFile(str(path))
    active: dict[tuple[int, int], list] = defaultdict(list)
    notes: list[dict] = []
    # Track iteration keeps msg.time as delta ticks (iterating a MidiFile would
    # convert msg.time to seconds).
    for track in midi.tracks:
        tick = 0
        for msg in track:
            tick += int(msg.time)
            if msg.type == "note_on" and msg.velocity > 0:
                active[(msg.channel, msg.note)].append((tick, msg.velocity))
            elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
                key = (msg.channel, msg.note)
                if active.get(key):
                    on, vel = active[key].pop(0)
                    notes.append({"on_tick": on, "off_tick": tick, "pitch": msg.note, "velocity": vel})
    return sorted(notes, key=lambda n: (n["on_tick"], n["pitch"], n["off_tick"]))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--id", default="clean01")
    args = parser.parse_args()
    folder = ROOT / "曲目" / args.id
    code_doc = json.loads((folder / "60_score_code.json").read_text(encoding="utf-8"))
    qmap = json.loads((folder / "60_quantize_map.json").read_text(encoding="utf-8"))
    perf = json.loads((folder / "20_perf_primary.json").read_text(encoding="utf-8"))
    structure = json.loads((folder / "41_structure.json").read_text(encoding="utf-8"))
    midi_notes = midi_tick_notes(folder / "43_score_hands.mid")

    failures: list[str] = []

    def check(ok: bool, label: str) -> None:
        print(("[PASS] " if ok else "[FAIL] ") + label)
        if not ok:
            failures.append(label)

    check(code_doc.get("div") == 480, "div is 480 (not 100)")
    check(len(code_doc.get("code", [])) == code_doc.get("noteCount"), "code length equals noteCount")
    check(len(code_doc.get("eventIds", [])) == code_doc["noteCount"], "eventIds length equals noteCount")
    check(len(set(code_doc.get("eventIds", []))) == code_doc["noteCount"], "eventIds are unique")
    edit_revision = int(code_doc.get("editRevision", 0))
    if edit_revision == 0:
        check(code_doc.get("noteCount") == len(perf["notes"]), "noteCount equals performance note count")
    else:
        print(f"[INFO] human edits applied; editRevision={edit_revision}; raw performance count was {len(perf['notes'])}")

    code_events = []
    onset_keys = []
    tick = 0
    for i, row in enumerate(code_doc["code"]):
        dt, pitch, dur, vel, hand = row
        if dt < 0 or dur <= 0:
            failures.append(f"code row {i} has negative dt or non-positive dur")
        tick += dt
        code_events.append({"on_tick": tick, "off_tick": tick + dur, "pitch": pitch,
                            "velocity": vel, "hand": hand})
        onset_keys.append((tick, pitch))
    check(onset_keys == sorted(onset_keys), "code is ordered by (onset tick, pitch)")
    code_events.sort(key=lambda n: (n["on_tick"], n["pitch"], n["off_tick"]))

    a = [(n["on_tick"], n["off_tick"], n["pitch"], n["velocity"]) for n in code_events]
    b = [(n["on_tick"], n["off_tick"], n["pitch"], n["velocity"]) for n in midi_notes]
    check(a == b, f"decoded code equals 43_score_hands.mid ({len(a)} vs {len(b)} notes)")

    # No two notes of the same pitch overlap; no zero-length notes.
    by_pitch: dict[int, list] = defaultdict(list)
    for n in code_events:
        by_pitch[n["pitch"]].append((n["on_tick"], n["off_tick"]))
    overlap = 0
    for ls in by_pitch.values():
        ls.sort()
        for (x1, y1), (x2, y2) in zip(ls, ls[1:]):
            if x2 < y1:
                overlap += 1
    check(overlap == 0, f"no same-pitch overlaps ({overlap})")
    check(all(n["off_tick"] > n["on_tick"] for n in code_events), "all durations > 0")
    check(all(n["hand"] in ("", "L", "R") for n in code_events),
          "hand values are '', 'L' or 'R' (unknown is ''; no midi>=split hard split)")
    check(code_doc.get("durationMs") == int(round(float(structure["scoreEndS"]) * 1000)),
          f"durationMs matches structure scoreEndS ({code_doc.get('durationMs')} ms)")
    pickup_ticks = int(code_doc.get("pickupTicks") or 0)
    pickup_beats = pickup_ticks // code_doc["div"]
    expected_beats = ((code_doc.get("measureCount", 0) - (1 if pickup_ticks else 0)) *
                      code_doc["timeSigNum"][0] + pickup_beats)
    check(len(code_doc.get("beatTimes", [])) == expected_beats,
          f"beatTimes cover measureCount bars including pickup ({expected_beats})")
    check(code_doc.get("totalTicks") == len(code_doc.get("beatTimes", [])) * code_doc["div"],
          "totalTicks equals beatTimes length * PPQ 480")
    check(pickup_ticks == 0 or 0 < pickup_ticks < code_doc["timeSigNum"][0] * code_doc["div"],
          "pickup is a partial measure before the first full bar")
    if edit_revision == 0:
        check(len(qmap.get("events", [])) == code_doc["noteCount"], "quantize map covers every note")
        # Every code event has an event_id and a source note; all source indices appear once.
        src_indices = [e["sourceIndex"] for e in qmap["events"]]
        if perf.get("transcriptionMode") == "guitar" and len(src_indices) < len(perf["notes"]):
            # Guitar mode may deliberately drop a lower-confidence duplicate
            # when two same-pitch attacks snap onto the same onset cell. The
            # quantize map's overlapDropped count records that decision.
            dropped = int((qmap.get("stats") or {}).get("overlapDropped") or 0)
            check(len(set(src_indices)) == len(src_indices) and
                  all(0 <= i < len(perf["notes"]) for i in src_indices) and
                  len(perf["notes"]) - len(src_indices) == dropped,
                  "kept guitar notes are unique source notes; intentional onset-collision drops are counted")
        else:
            check(len(set(src_indices)) == len(src_indices) == len(perf["notes"]),
                  "all original notes are accounted for exactly once")
        check(qmap["stats"]["overlapSamePitch"] == 0, "quantize map reports zero overlaps")
    else:
        print("[SKIP] 60_quantize_map.json is the pre-edit quantization audit; current notes are validated by code/MIDI")

    print()
    print("RESULT: " + ("PASS" if not failures else f"FAIL ({len(failures)})"))
    for f in failures:
        print("  - " + f)
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
