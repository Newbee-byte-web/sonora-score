#!/usr/bin/env python3
"""P3 structure: Beat This! beats + music21 key estimate -> 41_structure.json.

Usage:
    .venv\\Scripts\\python.exe tools\\build_structure.py --id clean01

Input:  曲目/<id>/41_beats.txt   (Beat This! output: time_s <TAB> beat_position_1..N)
       曲目/<id>/20_perf_primary.json (for key estimation)
Output: 曲目/<id>/41_structure.json

v1 assumptions / limits:
  - Beat This! beat positions 1..N repeat -> time signature N/4 (here 1..4 -> 4/4).
  - one predicted beat = one quarter note; PPQ = 480.
  - last incomplete bar gets the missing beat positions inferred at the median
    beat interval and is marked `inferred`.
  - key is a Krumhansl-Schmuckler estimate from music21 (not a guarantee).
  - no tempo curve for playback: we store the measured beat times for mapping.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PPQ = 480


def read_beats(path: Path) -> tuple[list[float], list[int]]:
    times: list[float] = []
    positions: list[int] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 2:
            raise ValueError(f"{path}:{line_no}: expected 'time position'")
        times.append(float(parts[0]))
        positions.append(int(parts[1]))
    if len(times) < 2:
        raise ValueError("need at least two beat times")
    if times != sorted(times):
        raise ValueError("beat times are not sorted")
    return times, positions


def estimate_key(notes: list[dict]) -> dict:
    from music21 import note, stream

    score = stream.Stream()
    for n in notes:
        nn = note.Note(int(round(float(n["pitch"]))))
        # duration weighting only; absolute time is irrelevant for pitch-class key fitting
        nn.quarterLength = max(0.05, float(n["offset_s"]) - float(n["onset_s"]))
        score.insert(float(n["onset_s"]), nn)
    k = score.analyze("key")
    tonic_pc = int(k.tonic.pitchClass)
    return {
        "name": f"{k.tonic.name} {k.mode}",
        "tonic": k.tonic.name,
        "mode": k.mode,
        "base": 60 + tonic_pc,  # MIDI C4=60; 1=C -> base 60, 1=F -> 65 ...
        "correlation": round(float(getattr(k, "correlationCoefficient", 0.0)), 4),
        "method": "music21 Stream.analyze('key') — Krumhansl-Schmuckler",
        "note": "estimated; not proof of the key signature",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build 41_structure.json from beats and notes.")
    parser.add_argument("--id", default="clean01")
    args = parser.parse_args()

    folder = ROOT / "曲目" / args.id
    beats_path = folder / "41_beats.txt"
    notes_path = folder / "20_perf_primary.json"
    out_path = folder / "41_structure.json"
    if not beats_path.exists():
        raise SystemExit(f"missing Beat This output: {beats_path}")

    times, positions = read_beats(beats_path)
    notes_doc = json.loads(notes_path.read_text(encoding="utf-8"))
    notes = notes_doc.get("notes", [])
    audio_duration = float(notes_doc.get("audioDurationSeconds") or 0)
    diffs = [b - a for a, b in zip(times, times[1:])]
    median_beat = float(statistics.median(diffs))
    bpm = round(60.0 / median_beat, 2)
    observed_max_position = max(positions)
    meter_fallback = observed_max_position not in (2, 3, 4)
    # Beat This! occasionally emits an irregular position sequence for very
    # short or non-piano clips (e.g. 1,1,1,1,2,3,4,5 on a 5s trumpet phrase).
    # A single odd tracker output must not abort an otherwise usable score:
    # keep the usual 4/4 fallback and flag the source as approximate below.
    meter = 4 if meter_fallback else observed_max_position
    denominator = 4

    first_beat = times[0]
    first_note_onset = min((float(n["onset_s"]) for n in notes), default=first_beat)
    lead = first_beat - first_note_onset
    pickup_beats = 0
    if lead > 0.25 * median_beat:
        pickup_beats = int(math.ceil(lead / median_beat - 1e-9))
        if pickup_beats >= meter:
            raise SystemExit(f"pickup would be a full bar or more: {pickup_beats} beats")
    pickup_start = (round(first_beat - pickup_beats * median_beat, 6)
                    if pickup_beats else None)

    # The full-track Beat This run starts at the first downbeat.  Notes before
    # it are an anacrusis: prepend a partial pickup measure using the median
    # interval.  Extend the grid with the median interval so the full audio
    # (and its last note) fits, and finish a whole bar after the pickup.
    inferred: list[dict] = []
    pickup_times = [round(first_beat - (pickup_beats - i) * median_beat, 6)
                    for i in range(pickup_beats)]
    all_times = pickup_times + list(times)
    all_positions = list(range(1, pickup_beats + 1)) + list(positions)
    for i, t in enumerate(pickup_times):
        inferred.append({"time_s": t, "position": i + 1,
                         "reason": "pickup beat before first Beat This downbeat"})
    while all_times[-1] < audio_duration:
        nxt = all_times[-1] + median_beat
        nxt_pos = all_positions[-1] + 1
        all_times.append(round(nxt, 6))
        all_positions.append(nxt_pos)
        inferred.append({"time_s": round(nxt, 6), "position": nxt_pos,
                         "reason": "extend grid to cover full audio"})
    while (len(all_times) - pickup_beats) % meter != 0:
        nxt = all_times[-1] + median_beat
        nxt_pos = all_positions[-1] + 1
        all_times.append(round(nxt, 6))
        all_positions.append(nxt_pos)
        inferred.append({"time_s": round(nxt, 6), "position": nxt_pos, "reason": "fill last incomplete bar"})

    full_bars = (len(all_times) - pickup_beats) // meter
    next_after_last = round(all_times[-1] + median_beat, 6)
    measures = []
    if pickup_beats:
        measures.append({
            "index": 1,
            "kind": "pickup",
            "pickupBeats": pickup_beats,
            "start_s": round(all_times[0], 6),
            "end_s": round(all_times[pickup_beats], 6),
            "start_tick": 0,
            "end_tick": pickup_beats * PPQ,
        })
    for i in range(full_bars):
        start_idx = pickup_beats + i * meter
        end_idx = start_idx + meter
        measures.append({
            "index": i + 1 + (1 if pickup_beats else 0),
            "start_s": round(all_times[start_idx], 6),
            "end_s": (round(all_times[end_idx], 6)
                      if end_idx < len(all_times) else next_after_last),
            "start_tick": (pickup_beats + i * meter) * PPQ,
            "end_tick": (pickup_beats + (i + 1) * meter) * PPQ,
        })
    n_bars = len(measures)
    measure_starts_downbeats = all_times[pickup_beats::meter]

    key = estimate_key(notes)
    positions_regular = all(p == (i % meter) + 1 for i, p in enumerate(positions))
    if positions_regular:
        ts_source = "Beat This! beat positions 1..N repeating (N observed = %d)" % meter
    elif meter_fallback:
        ts_source = ("Beat This! beat positions were irregular (max observed=%d, not 2/3/4); "
                     "fallback 4/4 grid is approximate" % observed_max_position)
    else:
        ts_source = ("Beat This! beat positions were not consistently repeating on the full track; "
                     "4/4 grid from its max position and earlier excerpt is approximate")

    structure = {
        "schemaVersion": "2.1",
        "id": args.id,
        "sourceBeats": "41_beats.txt",
        "sourceBeatModel": "Beat This! final0 (CPU, installed beat-this 1.1.0)",
        "timeSig": [meter, denominator],
        "timeSignature": f"{meter}/{denominator}",
        "timeSignatureSource": ts_source,
        "bpm": bpm,
        "tempoNote": "median beat interval; Beat This! beat = quarter note in this 4/4 interpretation",
        "beatIntervalMedianS": round(median_beat, 6),
        "ppq": PPQ,
        "beatTimes": [round(t, 6) for t in all_times],
        "beatPositions": all_positions,
        "observedBeatCount": len(times),
        "pickupBeats": pickup_beats,
        "pickupStartS": pickup_start,
        "downbeats": [round(t, 6) for t in measure_starts_downbeats],
        "measures": measures,
        "inferredBeats": inferred,
        "key": key,
        "keySig": f"1={key['tonic']}" if key["mode"] == "major" else f"1={key['tonic']} ({key['mode']})",
        "base": key["base"],
        "audioDurationS": round(float(notes_doc.get("audioDurationSeconds") or 0), 6),
        "scoreEndS": measures[-1]["end_s"] if measures else next_after_last,
        "extendedBeyondAudio": round((measures[-1]["end_s"] if measures else next_after_last) -
                                     float(notes_doc.get("audioDurationSeconds") or 0), 3),
        "notes": [
            "Beat This! beats are model outputs, not gold.",
            "The grid was extended past the last detected beat using the median interval to cover the full audio.",
            "Notes before the first Beat This beat made a partial pickup measure (inferred using the median interval).",
            "Downbeat positions on the full track may be approximate; beat positions were not consistently repeating.",
            "key/base are estimates. P3 does not have notation-grade gold yet.",
        ],
    }
    out_path.write_text(json.dumps(structure, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{args.id}: bpm={bpm} time={meter}/{denominator} bars={n_bars} ppq={PPQ}")
    print(f"  beats={len(all_times)} (observed {len(times)}, inferred {len(inferred)}, pickup {pickup_beats})")
    print(f"  key={key['name']} correlation={key['correlation']} base={key['base']}")
    print(f"  score end {measures[-1]['end_s']:.2f}s (audio {notes_doc.get('audioDurationSeconds')}s)")
    print(f"  wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
