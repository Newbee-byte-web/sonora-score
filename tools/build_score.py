#!/usr/bin/env python3
"""P3 quantization: performance notes + beat map -> score code + quantized MIDI.

Usage:
    .venv\\Scripts\\python.exe tools\\build_score.py --id clean01

Inputs:
  曲目/<id>/20_perf_primary.json   performance notes (seconds)
  曲目/<id>/41_structure.json     Beat This! beat times, meter, bpm, key
  曲目/<id>/00_meta.json          title / artist
Outputs:
  曲目/<id>/42_score_quantized.mid
  曲目/<id>/43_score_hands.mid             (same notes; hand = "" for now)
  曲目/<id>/60_score_code.json             ticks at PPQ=480, not div=100
  曲目/<id>/60_quantize_map.json            event_id -> original note mapping

v1 quantizer: snap onsets and offsets to 1/32 note (60 ticks), minimum duration
one 32nd note. It does NOT recognize triplets/graces yet.
"""

from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import math
from pathlib import Path

import mido


ROOT = Path(__file__).resolve().parents[1]
PPQ = 480
ONSET_STEP = 60    # 1/32 note at PPQ 480 (also avoids full-track near-onset collisions)
OFFSET_STEP = 60   # 1/32 note
MIN_DURATION = 60


def tick_from_time(t: float, beats: list[float]) -> float:
    """Map performance seconds to a (possibly fractional) quarter-note tick."""
    if t <= beats[0]:
        return 0.0
    if t >= beats[-1]:
        step = beats[-1] - beats[-2]
        return (len(beats) - 1 + (t - beats[-1]) / step) * PPQ
    i = bisect.bisect_right(beats, t) - 1
    frac = (t - beats[i]) / (beats[i + 1] - beats[i])
    return (i + frac) * PPQ


def snap(x: float, step: int) -> int:
    return int(math.floor(x / step + 0.5)) * step


def _write_midi(path: Path, events: list[dict], bpm: float,
                time_sig: list[int], key_sig: str | None) -> None:
    midi = mido.MidiFile(ticks_per_beat=PPQ, type=1)
    track = mido.MidiTrack()
    midi.tracks.append(track)
    track.append(mido.MetaMessage("set_tempo", tempo=int(round(mido.bpm2tempo(bpm))), time=0))
    track.append(mido.MetaMessage("time_signature", numerator=int(time_sig[0]),
                                  denominator=int(time_sig[1]), time=0))
    if key_sig:
        try:
            track.append(mido.MetaMessage("key_signature", key=key_sig, time=0))
        except Exception as exc:
            print(f"  [warn] could not add key_signature {key_sig!r}: {exc}")
    track.append(mido.MetaMessage("track_name", name="P3 quantized score (hand unknown)", time=0))
    track.append(mido.Message("program_change", program=0, channel=0, time=0))

    # delta-time events, note-off before note-on at the same tick
    msg_list: list[tuple[int, int, str, int, int]] = []
    for e in events:
        msg_list.append((e["on_tick"], 1, "note_on", e["pitch"], e["velocity"]))
        msg_list.append((e["off_tick"], 0, "note_off", e["pitch"], 0))
    msg_list.sort(key=lambda x: (x[0], x[1], x[3]))
    last = 0
    for tick, _ord, kind, pitch, velocity in msg_list:
        delta = max(0, tick - last)
        track.append(mido.Message(kind, note=int(pitch), velocity=int(velocity or 0), time=delta))
        last = tick
    track.append(mido.MetaMessage("end_of_track", time=0))
    midi.save(str(path))


def main() -> int:
    parser = argparse.ArgumentParser(description="Quantize performance notes into a score.")
    parser.add_argument("--id", default="clean01")
    args = parser.parse_args()

    folder = ROOT / "曲目" / args.id
    notes_doc = json.loads((folder / "20_perf_primary.json").read_text(encoding="utf-8"))
    structure = json.loads((folder / "41_structure.json").read_text(encoding="utf-8"))
    meta = json.loads((folder / "00_meta.json").read_text(encoding="utf-8"))
    beats = [float(x) for x in structure["beatTimes"]]
    ts = structure["timeSig"]
    total_ticks = int(len(beats) * PPQ)
    measure_ticks = int(ts[0] * PPQ)
    pickup_beats = int(structure.get("pickupBeats") or 0)
    pickup_ticks = pickup_beats * PPQ
    full_measure_count = int((len(beats) - pickup_beats) // ts[0])
    measure_count = full_measure_count + (1 if pickup_beats else 0)

    rows: list[dict] = []
    for i, n in enumerate(notes_doc["notes"]):
        raw_on = tick_from_time(float(n["onset_s"]), beats)
        raw_off = tick_from_time(float(n["offset_s"]), beats)
        on_tick = snap(raw_on, ONSET_STEP)
        off_tick = snap(raw_off, OFFSET_STEP)
        if off_tick <= on_tick:
            off_tick = on_tick + MIN_DURATION
        off_tick = min(off_tick, total_ticks)
        if off_tick <= on_tick:
            raise SystemExit(f"note #{i} disappeared after clamping: {on_tick}, {off_tick}")
        rows.append({
            "eventId": f"n{i:04d}",
            "sourceIndex": i,
            "pitch": int(round(n["pitch"])),
            "velocity": int(round(n.get("velocity") or 64)),
            "on_tick": on_tick,
            "off_tick": off_tick,
            "raw_on_tick": round(raw_on, 3),
            "raw_off_tick": round(raw_off, 3),
            "hand": "",
        })

    rows.sort(key=lambda r: (r["on_tick"], r["pitch"], r["off_tick"], r["sourceIndex"]))

    # Validate same-pitch overlap after quantisation (would be ambiguous in the score).
    overlap = 0
    by_pitch: dict[int, list[tuple[int, int]]] = {}
    for r in rows:
        prev = by_pitch.get(r["pitch"])
        by_pitch.setdefault(r["pitch"], []).append((r["on_tick"], r["off_tick"]))
    for intervals in by_pitch.values():
        intervals.sort()
        for (a, b), (c, d) in zip(intervals, intervals[1:]):
            if c < b:
                overlap += 1
    if overlap:
        raise SystemExit(f"quantisation created {overlap} same-pitch overlaps; do not write silently")

    # 60_score_code.json -- code items are [dt_ticks, midi, dur_ticks, vel, hand].
    code: list[list] = []
    last_on = 0
    for r in rows:
        code.append([int(r["on_tick"] - last_on), int(r["pitch"]),
                     int(r["off_tick"] - r["on_tick"]), int(r["velocity"]), r["hand"]])
        last_on = r["on_tick"]

    key_sig = None
    try:
        # mido accepts e.g. C, F#m, Bb; music21 names e.g. 'C', 'E-' minor
        tonic = structure["key"]["tonic"].replace("-", "b")
        key_sig = tonic + ("m" if structure["key"]["mode"] == "minor" else "")
    except Exception:
        pass

    midi_paths = [folder / "42_score_quantized.mid", folder / "43_score_hands.mid"]
    for p in midi_paths:
        _write_midi(p, rows, structure["bpm"], ts, key_sig)
    # both files are identical at this stage because hand stays "" (unknown)
    if midi_paths[0].read_bytes() != midi_paths[1].read_bytes():
        raise SystemExit("42 and 43 MIDI differ unexpectedly")

    score_code = {
        "schemaVersion": "2.1",
        "id": args.id,
        "title": meta.get("title", ""),
        "artist": meta.get("artist", ""),
        "bpm": structure["bpm"],
        "timeSig": f"{ts[0]}/{ts[1]}",
        "timeSigNum": ts,
        "keySig": structure["keySig"],
        "key": structure["key"]["name"],
        "base": structure["key"]["base"],
        "split": None,
        "div": PPQ,
        "code": code,
        "eventIds": [r["eventId"] for r in rows],
        "noteCount": len(code),
        "durationMs": int(round(structure["scoreEndS"] * 1000)),
        "audioDurationMs": int(round(float(meta["audio"]["duration_s"]) * 1000)),
        "measureCount": measure_count,
        "pickupBeats": pickup_beats,
        "pickupTicks": pickup_ticks,
        "totalTicks": total_ticks,
        "beatTimes": [round(float(x), 6) for x in beats],
        "beatPositions": structure["beatPositions"],
        "quantization": {
            "onsetStepTicks": ONSET_STEP,
            "offsetStepTicks": OFFSET_STEP,
            "minDurationTicks": MIN_DURATION,
            "method": "snap to beat-relative 32nd grid; no triplets or grace handling in v1",
            "overflowNotes": 0,
        },
        "handNote": "hand is unknown in P3 v1; empty string. No midi>=split hard assignment.",
        "source": "20_perf_primary.json + 41_structure.json",
    }
    (folder / "60_score_code.json").write_text(
        json.dumps(score_code, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    qmap = {
        "schemaVersion": "2.1",
        "id": args.id,
        "source": "20_perf_primary.json",
        "structure": "41_structure.json",
        "params": {"ppq": PPQ, "onsetStepTicks": ONSET_STEP,
                   "offsetStepTicks": OFFSET_STEP, "minDurationTicks": MIN_DURATION},
        "pickupBeats": pickup_beats,
        "pickupTicks": pickup_ticks,
        "totalTicks": total_ticks,
        "noteCount": len(rows),
        "events": rows,
        "stats": {
            "onsetAbsErrorTicksMean": round(sum(abs(r["on_tick"] - r["raw_on_tick"]) for r in rows) / len(rows), 2),
            "onsetAbsErrorTicksMax": round(max(abs(r["on_tick"] - r["raw_on_tick"]) for r in rows), 2),
            "overlapSamePitch": overlap,
        },
    }
    (folder / "60_quantize_map.json").write_text(
        json.dumps(qmap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"{args.id}: {len(rows)} notes -> PPQ {PPQ}, {score_code['measureCount']} measures, "
          f"{score_code['timeSig']}, bpm {structure['bpm']}, key {structure['key']['name']}")
    print(f"  quantisation: onset {ONSET_STEP} ticks, offset {OFFSET_STEP}, min {MIN_DURATION}; overlaps {overlap}")
    print(f"  error: mean {qmap['stats']['onsetAbsErrorTicksMean']} ticks, max {qmap['stats']['onsetAbsErrorTicksMax']}")
    print(f"  wrote {folder / '60_score_code.json'}")
    print(f"  wrote {midi_paths[0].name} and {midi_paths[1].name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
