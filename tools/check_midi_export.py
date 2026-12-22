#!/usr/bin/env python3
"""Validate the exported score MIDI against 60_score_code.json."""

from __future__ import annotations

import hashlib
import io
import json
from collections import defaultdict
from pathlib import Path

import mido

from export_midi import (build_score_midi, duration_ms_by_score_key,
                          refine_event_durations, score_events)


ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "曲目" / "clean01"
MIDI = FOLDER / "44_score_export.mid"
MAIN_MIDI = ROOT / "dist" / "跟弹学习页_v2.mid"
DOCS_MIDI = ROOT / "docs" / "跟弹学习页_v2.mid"


def abs_messages(track):
    tick = 0
    for msg in track:
        tick += msg.time
        yield tick, msg


def note_list(track):
    active: dict[int, list[tuple[int, int]]] = defaultdict(list)
    notes = []
    for tick, msg in abs_messages(track):
        if msg.type == "note_on" and msg.velocity > 0:
            active[int(msg.note)].append((tick, int(msg.velocity)))
        elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
            q = active.get(int(msg.note))
            if not q:
                raise AssertionError(f"note_off without note_on for pitch {msg.note} at tick {tick}")
            on, vel = q.pop(0)
            notes.append((on, int(msg.note), tick, vel))
    if any(active.values()):
        raise AssertionError("unclosed note_on in MIDI")
    return notes


def main() -> int:
    checks = []

    def check(ok: bool, label: str) -> None:
        checks.append(ok)
        print(("[PASS] " if ok else "[FAIL] ") + label)

    score = json.loads((FOLDER / "60_score_code.json").read_text(encoding="utf-8"))
    log = json.loads((FOLDER / "60_export_log.json").read_text(encoding="utf-8"))
    roll = json.loads((FOLDER / "61_roll_pedal.json").read_text(encoding="utf-8"))
    qmap = json.loads((FOLDER / "60_quantize_map.json").read_text(encoding="utf-8"))
    duration_map = duration_ms_by_score_key(roll, qmap)
    tick_ms = 60000.0 / float(score["bpm"]) / int(score["div"])
    score_rows = score_events(score)
    expected_events = [dict(e) for e in score_rows]
    refine_event_durations(expected_events, duration_map, float(score["bpm"]), int(score["div"]))
    expected = sorted((e["on_tick"], e["pitch"], e["off_tick"], e["velocity"]) for e in expected_events)
    expected_total = max(int(score["totalTicks"]), max(e[2] for e in expected))
    raw = MIDI.read_bytes()
    midi = mido.MidiFile(MIDI)
    check(raw.startswith(b"MThd"), "44_score_export.mid starts with MThd")
    check(midi.type == 1, "MIDI is type 1")
    check(midi.ticks_per_beat == int(score["div"]) == 480, "MIDI PPQ = score div = 480")
    check(len(midi.tracks) == 2, "MIDI has metadata track + piano track")
    meta = list(abs_messages(midi.tracks[0]))
    timesigs = [(t, m.numerator, m.denominator) for t, m in meta if m.type == "time_signature"]
    check(timesigs == [(0, 1, 4), (480, 4, 4)], f"pickup 1/4 then 4/4 at the right ticks ({timesigs})")
    tempos = [(t, m.tempo) for t, m in meta if m.type == "set_tempo"]
    check(tempos == [(0, 720029)], f"tempo at tick 0 matches score.bpm ({tempos})")
    keys = [m.key for _t, m in meta if m.type == "key_signature"]
    check(keys == ["G"], f"key signature is G ({keys})")
    check(any("score MIDI" in str(getattr(m, "name", "")) for _t, m in meta), "metadata track names the score MIDI")
    check([t for t, m in meta if m.type == "end_of_track"] == [expected_total],
          "metadata track ends at max(totalTicks, refined final note-off)")
    check([t for t, m in abs_messages(midi.tracks[1]) if m.type == "end_of_track"] == [expected_total],
          "piano track ends at max(totalTicks, refined final note-off)")

    actual = sorted(note_list(midi.tracks[1]))
    check(len(actual) == 1513 == int(score["noteCount"]), "MIDI has 1513 notes")
    check(sorted((e["on_tick"], e["pitch"], e["velocity"]) for e in score_rows) ==
          sorted((on, pitch, vel) for on, pitch, _off, vel in actual),
          "MIDI onset/pitch/velocity exactly match the quantized score")
    check(actual == expected, "MIDI note-off follows the performed roll duration rounded to one tick")
    check(all(0 <= p <= 127 and 1 <= v <= 127 for _on, p, _off, v in actual),
          "MIDI note numbers and velocities are in range")
    check(all(off > on for on, _p, off, _v in actual), "every MIDI note has positive duration")
    refined_errors = [
        abs((e["off_tick"] - e["on_tick"]) * tick_ms - duration_map[(e["on_tick"], e["pitch"])])
        for e in expected_events
    ]
    quantized_errors = [
        abs((e["off_tick"] - e["on_tick"]) * tick_ms - duration_map[(e["on_tick"], e["pitch"])])
        for e in score_rows
    ]
    within_tick = sum(e <= tick_ms / 2 + 0.01 for e in refined_errors)
    check(within_tick >= int(len(actual) * 0.85),
          f"{within_tick}/{len(actual)} exported durations are within half a MIDI tick; "
          "the rest are same-pitch overlap caps")
    check(sum(refined_errors) < sum(quantized_errors) / 4,
          "performance durations dramatically improve length accuracy vs score-grid lengths")

    check(MAIN_MIDI.read_bytes() == raw, "dist MIDI export equals canonical 44_score_export.mid")
    check(DOCS_MIDI.read_bytes() == raw, "docs MIDI export equals canonical 44_score_export.mid")
    digest = hashlib.sha256(raw).hexdigest()
    check(log.get("midiSha256") == digest, "export log midiSha256 matches")
    check(log.get("midiBytes") == len(raw), "export log midiBytes matches")
    check(log.get("midiNoteCount") == len(actual), "export log midiNoteCount matches")
    check(log.get("midiPPQ") == midi.ticks_per_beat, "export log midiPPQ matches")
    check(log.get("midiDownloadFilename") == "One-night_clean01_score.mid", "download filename recorded")
    check(log.get("midiDurationMode") == "performance-roll-to-ticks-v181",
          "export log records performance-derived note lengths")

    # Unicode song titles used to raise UnicodeEncodeError inside mido's
    # Latin-1 metadata encoder at 92%, failing otherwise complete jobs.  The
    # fallback must round-trip the title and keep the canonical ASCII export
    # byte-for-byte unchanged.
    check(build_score_midi(score, duration_map) == raw,
          "canonical ASCII/Latin-1 duration-refined export bytes are unchanged")
    unicode_score = dict(score)
    unicode_score["title"] = "风吹心散   梦恋"
    unicode_raw = build_score_midi(unicode_score, duration_map)
    unicode_midi = mido.MidiFile(file=io.BytesIO(unicode_raw), charset="utf-8")
    unicode_names = [m.name for m in unicode_midi.tracks[0] if m.type == "track_name"]
    check(bool(unicode_names) and "风吹心散" in unicode_names[0],
          "Chinese score title is written to MIDI metadata without a UnicodeEncodeError")
    check(sum(1 for m in unicode_midi if m.type == "note_on" and m.velocity > 0) == 1513,
          "Unicode-title MIDI still contains all 1513 notes")
    check(build_score_midi(score) != raw,
          "legacy quantized-only fallback remains available but is not the production export")

    print(f"\nRESULT: {'PASS' if all(checks) else 'FAIL'} — {sum(checks)}/{len(checks)} checks")
    print(f"MIDI sha256={digest} bytes={len(raw)} length_s={midi.length:.3f}")
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
