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
  曲目/<id>/43_score_hands.mid             (same notes; MIDI channels 1/2 = R/L)
  曲目/<id>/60_score_code.json             ticks at PPQ=480, not div=100
  曲目/<id>/60_quantize_map.json            event_id -> original note mapping (incl. hand)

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

from assign_hands import apply_hands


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
                time_sig: list[int], key_sig: str | None,
                *, use_hand_channels: bool = False) -> None:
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
    has_hands = use_hand_channels and any(e.get("hand") in ("L", "R") for e in events)
    track.append(mido.MetaMessage(
        "track_name", time=0,
        name=("P3 quantized score (right=channel1, left=channel2)" if has_hands
              else "P3 quantized score (hand unknown)")))
    channels = sorted({(1 if e.get("hand") == "L" else 0) if has_hands else 0 for e in events}) or [0]
    for channel in channels:
        track.append(mido.Message("program_change", program=0, channel=channel, time=0))

    # delta-time events, note-off before note-on at the same tick
    msg_list: list[tuple[int, int, str, int, int, int]] = []
    for e in events:
        channel = (1 if e.get("hand") == "L" else 0) if has_hands else 0
        msg_list.append((e["on_tick"], 1, "note_on", e["pitch"], e["velocity"], channel))
        msg_list.append((e["off_tick"], 0, "note_off", e["pitch"], 0, channel))
    msg_list.sort(key=lambda x: (x[0], x[1], x[3], x[5]))
    last = 0
    for tick, _ord, kind, pitch, velocity, channel in msg_list:
        delta = max(0, tick - last)
        track.append(mido.Message(kind, note=int(pitch), velocity=int(velocity or 0),
                                  channel=int(channel), time=delta))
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

    guitar_mode = notes_doc.get("transcriptionMode") == "guitar"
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
        row = {
            "eventId": f"n{i:04d}",
            "sourceIndex": i,
            "pitch": int(round(n["pitch"])),
            "velocity": int(round(n.get("velocity") or 64)),
            "on_tick": on_tick,
            "off_tick": off_tick,
            "raw_on_tick": round(raw_on, 3),
            "raw_off_tick": round(raw_off, 3),
            "hand": "",
        }
        if guitar_mode and isinstance(n.get("string"), int) and isinstance(n.get("fret"), int):
            row.update({
                "string": int(n["string"]), "fret": int(n["fret"]),
                "positionPosterior": float(n.get("positionPosterior") or 0.0),
                "confidence": float(n.get("confidence") or 0.0),
                "alternatives": n.get("alternatives") or [],
            })
        rows.append(row)

    rows.sort(key=lambda r: (r["on_tick"], r["pitch"], r["off_tick"], r["sourceIndex"]))

    # Piano duration refinement (v1.8.1).  Snapping note-off independently to
    # the 32nd grid can bias length by the difference of two rounding errors.
    # Keep each onset where it was, but quantize the *duration* from that
    # onset: this preserves performed note length much more faithfully in the
    # score/MIDI export while remaining on the same editable grid.  Guitar
    # keeps its existing absolute-offset policy and onset-collision handling.
    duration_before_ticks: list[float] = []
    duration_after_ticks: list[float] = []
    if not guitar_mode:
        for row in rows:
            old_duration = row["off_tick"] - row["on_tick"]
            raw_duration = max(1.0, float(row["raw_off_tick"]) - float(row["raw_on_tick"]))
            duration_ticks = max(MIN_DURATION, int(round(raw_duration / ONSET_STEP)) * ONSET_STEP)
            off_tick = row["on_tick"] + duration_ticks
            if off_tick > total_ticks:
                off_tick = total_ticks
            if off_tick <= row["on_tick"]:
                # Only the very tail of a track can lack one grid cell of room.
                row["on_tick"] = max(0, total_ticks - MIN_DURATION)
                off_tick = total_ticks
            row["off_tick"] = off_tick
            duration_before_ticks.append(old_duration - raw_duration)
            duration_after_ticks.append((off_tick - row["on_tick"]) - raw_duration)
        # The rounding change must never introduce same-pitch ambiguity.
        after_by_pitch: dict[int, list[tuple[int, int]]] = {}
        for row in rows:
            after_by_pitch.setdefault(row["pitch"], []).append((row["on_tick"], row["off_tick"]))
        for intervals in after_by_pitch.values():
            intervals.sort()
            if any(c < b for (_a, b), (c, _d) in zip(intervals, intervals[1:])):
                raise SystemExit("duration-preserving quantisation created a same-pitch overlap")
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
    overlap_trimmed = 0
    overlap_dropped = 0
    if overlap and guitar_mode:
        # A guitar line often re-plucks the same pitch immediately.  Snapping both
        # notes to the same 1/32 grid can leave the previous note a few ticks too
        # long.  For guitar, trim the earlier note at the next onset (or keep the
        # higher-confidence one when onsets collide) instead of losing the job.
        by_pitch_rows: dict[int, list[dict]] = {}
        for row in rows:
            by_pitch_rows.setdefault(row["pitch"], []).append(row)
        drop_ids: set[str] = set()
        for group in by_pitch_rows.values():
            group.sort(key=lambda r: (r["on_tick"], -r.get("confidence", 0.0),
                                      r["off_tick"], r["sourceIndex"]))
            chosen: list[dict] = []
            for row in group:
                if chosen and row["on_tick"] < chosen[-1]["off_tick"]:
                    previous = chosen[-1]
                    if row["on_tick"] <= previous["on_tick"]:
                        overlap_dropped += 1
                        if row.get("confidence", 0.0) > previous.get("confidence", 0.0):
                            drop_ids.add(previous["eventId"])
                            chosen[-1] = row
                        else:
                            drop_ids.add(row["eventId"])
                        continue
                    previous["off_tick"] = row["on_tick"]
                    overlap_trimmed += 1
                    if previous["off_tick"] - previous["on_tick"] < MIN_DURATION:
                        drop_ids.add(previous["eventId"])
                        chosen[-1] = row
                        overlap_dropped += 1
                        continue
                chosen.append(row)
        if drop_ids:
            rows = [r for r in rows if r["eventId"] not in drop_ids]
        overlap = 0
    if overlap:
        raise SystemExit(f"quantisation created {overlap} same-pitch overlaps; do not write silently")

    hand_info = None
    if not guitar_mode:
        hand_info = apply_hands(rows)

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
    _write_midi(midi_paths[0], rows, structure["bpm"], ts, key_sig)
    _write_midi(midi_paths[1], rows, structure["bpm"], ts, key_sig,
                use_hand_channels=not guitar_mode)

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
        "handNote": ("v1.9.2 rule-DP estimate: every piano note has L or R from pitch register, "
                     "chord span and hand-movement continuity; not original-hand ground truth."
                     if not guitar_mode else "hand is unknown in P3 v1."),
        "source": "20_perf_primary.json + 41_structure.json",
    }
    if guitar_mode:
        guitar_meta = dict(notes_doc.get("guitar") or {})
        guitar_meta["positions"] = [{
            "eventId": r["eventId"], "string": r["string"], "fret": r["fret"],
            "stringNumber": 6 - r["string"], "positionPosterior": r["positionPosterior"],
            "confidence": r["confidence"], "alternatives": r["alternatives"],
        } for r in rows if "string" in r]
        if len(guitar_meta["positions"]) != len(rows):
            raise SystemExit("guitar score is missing string/fret positions for some notes")
        guitar_meta["overlapTrimmed"] = overlap_trimmed
        guitar_meta["overlapDropped"] = overlap_dropped
        score_code["transcriptionMode"] = "guitar"
        score_code["guitar"] = guitar_meta
        score_code["handNote"] = (
            "guitar mode stores plucked string/fret positions, not left/right-hand labels; "
            "hand stays empty because this is not a piano-hand split.")
    else:
        score_code["handAssignment"] = hand_info
        score_code["durationRefinement"] = {
            "version": "piano-duration-relative-v181",
            "method": "quantise duration from snapped onset; do not snap note-off independently",
            "gridTicks": ONSET_STEP,
            "meanAbsErrorTicksBefore": round(sum(abs(x) for x in duration_before_ticks) / len(duration_before_ticks), 3),
            "meanAbsErrorTicksAfter": round(sum(abs(x) for x in duration_after_ticks) / len(duration_after_ticks), 3),
            "noteCount": len(rows),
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
            # Guitar onset-collision policy: keep the higher-confidence
            # same-pitch note; record intentional trims/drops for audit.
            "overlapTrimmed": overlap_trimmed,
            "overlapDropped": overlap_dropped,
            **({} if guitar_mode else {
                "durationQuantization": "relative-to-onset-v181",
                "durationAbsErrorTicksMeanBefore": round(sum(abs(x) for x in duration_before_ticks) / len(duration_before_ticks), 3),
                "durationAbsErrorTicksMeanAfter": round(sum(abs(x) for x in duration_after_ticks) / len(duration_after_ticks), 3),
            }),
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
