#!/usr/bin/env python3
"""Adaptive piano rhythm quantization for v1.9.4.

The v1.8.1 quantizer snapped every onset/duration to one binary 1/32 grid (60
ticks at PPQ 480).  That makes straight rhythms stable but turns an eighth- or
sixteenth-note triplet into dotted 32nds / uneven lengths.  This module adds:

* deterministic per-beat choice between the old binary grid
  and a triplet grid at 80 ticks = one sixteenth-note triplet;
* conservative detection of short grace-note candidates immediately leading to
  a longer principal note. Grace notes get a dedicated short ornament slot for
  playback and an explicit ``ornament.kind == "grace"`` marker for MusicXML
  (the staff builder writes them as real grace notes, not measured notes).

Only the piano branch uses this. Guitar keeps its verified v1.8.1 policy.
All choices use measured ticks relative to the tracked beat map, not pitch.
"""

from __future__ import annotations

import math
from collections import defaultdict


PPQ = 480
BINARY_STEP = 60              # 1/32 note; v1.8.1 behavior
TRIPLET_STEP = 80             # 1/6 quarter = sixteenth-note triplet grid
GRACE_SLOT_TICKS = 40         # ornamental playback slot; not a measured 32nd
MAX_GRACE_DURATION_TICKS = 106   # ~0.22 quarter beat
MAX_GRACE_SPAN_TICKS = 174       # grace onset -> principal onset, ~0.36 beat
MAX_GRACE_GAP_TICKS = 86         # grace release -> principal onset, ~0.18 beat
MIN_PRINCIPAL_DURATION_TICKS = 216  # principal should be a substantial note (>=0.45 beat)
MAX_GRACE_PITCH_DISTANCE = 7
TRIPLET_LEGATO_CAP_MAX_RAW_DURATION = 320
TRIPLET_LEGATO_CAP_PITCH_DISTANCE = 12
MIN_TRIPLET_BEAT_ONSETS = 3
MIN_TRIPLET_GLOBAL_ONSETS = 6
BOUNDARY_EARLY_TOLERANCE_TICKS = 30  # 0.0625 quarter; performer attacks slightly early


def nearest_error(value: float, step: int) -> float:
    return abs(float(value) - round(float(value) / step) * step)


def _rmse(errors: list[float]) -> float:
    return math.sqrt(sum(x * x for x in errors) / len(errors)) if errors else 0.0


def _beat_index(raw_on_tick: float, total_beats: int) -> int:
    """Assign a performance onset to a beat, tolerating an early pickup.

    Beat trackers report the beat centre a few tens of milliseconds after the
    performer's first attack. A note 13 ticks before a boundary must belong to
    the following beat for grid evidence and its 80-tick snap; plain floor()
    would mix it with the previous beat and hide a legitimate triplet group.
    """
    raw = float(raw_on_tick)
    beat = int(math.floor(raw / PPQ))
    if (beat + 1) * PPQ - raw <= BOUNDARY_EARLY_TOLERANCE_TICKS:
        beat += 1
    return int(max(0, min(total_beats - 1, beat)))


def _strong_triplet(onsets: list[float], *, min_onsets: int) -> tuple[bool, dict]:
    """Whether onsets are materially better explained by 80 than by 60 ticks."""
    if len(onsets) < min_onsets:
        return False, {"nOnsets": len(onsets), "binaryRmse": None, "tripletRmse": None}
    # Fit a tiny common phase drift (e.g. the beat tracker's 20ms late first
    # beat) for evidence only. Quantized ticks remain anchored to canonical
    # grid positions; no phase shift is applied to the written score.
    def fit(step: int) -> tuple[float, float]:
        best = (float("inf"), 0.0)
        for phase in (-24.0, -16.0, -8.0, 0.0, 8.0, 16.0, 24.0):
            rmse = _rmse([nearest_error(x - phase, step) for x in onsets])
            if rmse < best[0]:
                best = (rmse, phase)
        return best
    b, b_phase = fit(BINARY_STEP)
    t, t_phase = fit(TRIPLET_STEP)
    distinct_triplet = len({int(round(x / TRIPLET_STEP)) for x in onsets})
    # Real performances wander a few ticks around any ideal grid. Require a
    # clear residual advantage, but allow that local timing bias (a strictly
    # binary 16th beat has b≈0 and can never satisfy t < 0.70*b).
    selected = bool(distinct_triplet >= 3 and t < b * 0.70 and (b - t) >= 6.0)
    return selected, {"nOnsets": len(onsets), "binaryRmse": round(b, 3),
                      "tripletRmse": round(t, 3), "distinctTripletPositions": distinct_triplet,
                      "fitPhaseBinaryTicks": b_phase, "fitPhaseTripletTicks": t_phase}


def detect_grace_notes(rows: list[dict]) -> dict[str, int]:
    """Return {grace eventId: principal sourceIndex}; deliberately conservative.

    The classifier requires all of: very short duration, close onset to a later
    substantially longer note, nearby pitch, and little/no separation from that
    principal. It is a suggested notation of a short ornament; it is not a
    claim that every performance of the note is an appoggiatura.
    """
    order = sorted(rows, key=lambda r: (r["raw_on_tick"], r["pitch"], r["sourceIndex"]))
    result: dict[str, int] = {}
    for g in order:
        on, off = float(g["raw_on_tick"]), float(g["raw_off_tick"])
        duration = off - on
        if duration <= 0 or duration > MAX_GRACE_DURATION_TICKS:
            continue
        candidates = []
        for p in order:
            if p is g or p["sourceIndex"] == g["sourceIndex"]:
                continue
            p_on, p_off = float(p["raw_on_tick"]), float(p["raw_off_tick"])
            span = p_on - on
            if span <= 0 or span > MAX_GRACE_SPAN_TICKS:
                continue
            p_duration = p_off - p_on
            if p_duration < max(2.2 * duration, MIN_PRINCIPAL_DURATION_TICKS):
                continue
            if abs(int(p["pitch"]) - int(g["pitch"])) > MAX_GRACE_PITCH_DISTANCE:
                continue
            if off - p_on > MAX_GRACE_GAP_TICKS:  # grace still sounding long after the main note
                continue
            if p_on - off > MAX_GRACE_GAP_TICKS:  # too separated to read as attached
                continue
            candidates.append((abs(int(p["pitch"]) - int(g["pitch"])), p_on,
                               -p_duration, p["sourceIndex"]))
        if candidates:
            candidates.sort()
            result[g["eventId"]] = int(candidates[0][3])
    return result


def _choose_grids(rows: list[dict], total_beats: int, grace_ids: set[str]
                  ) -> tuple[dict[int, str], dict]:
    """Return beat index -> 'triplet'/'binary', plus auditable evidence."""
    normal = [r for r in rows if r["eventId"] not in grace_ids]
    by_beat: dict[int, list[float]] = defaultdict(list)
    for r in normal:
        raw = float(r["raw_on_tick"])
        beat = _beat_index(raw, total_beats)
        by_beat[beat].append(raw)
    grids = {b: "binary" for b in range(total_beats)}
    evidences: list[dict] = []
    # Deliberately do not promote a whole piece to triplets: ordinary quarter/
    # eighth notes at 480/240 ticks are also multiples of 80, so a global score
    # comparison can label a straight beat as "triplet" with no local benefit.
    # Per-beat evidence keeps straight beats literal and leaves room for grace
    # detection on those straight beats.
    for beat, onsets in sorted(by_beat.items()):
        selected, evidence = _strong_triplet(onsets, min_onsets=MIN_TRIPLET_BEAT_ONSETS)
        if selected:
            grids[int(beat)] = "triplet"
            evidences.append({"beat": int(beat), **evidence})
    scope = "per_beat" if evidences else "none"
    return grids, {"scope": scope, "reason": (
        "beats whose onsets fit triplet grid much better than binary" if evidences
        else "no beat has enough evidence; keep the legacy 1/32 grid"), "evidence": evidences,
        "selectedBeats": sorted(b for b, kind in grids.items() if kind == "triplet")}


def snap(value: float, step: int) -> int:
    return int(math.floor(float(value) / step + 0.5)) * step


def _quantize_duration(raw_duration: float, step: int) -> int:
    return max(step, int(math.floor(float(raw_duration) / step + 0.5)) * step)


def quantize_piano_rows(rows: list[dict], total_ticks: int) -> tuple[list[dict], dict]:
    """Quantize raw rows in-place-ish and return (sorted rows, audit metadata).

    Each input row carries eventId/sourceIndex/pitch/velocity/raw_on_tick/
    raw_off_tick.  Output rows keep those fields and gain on_tick/off_tick,
    gridKind/gridStepTicks and, for grace candidates, ornament metadata.
    """
    total_beats = max(1, int(total_ticks) // PPQ)
    rows = [dict(r) for r in rows]
    by_id = {r["eventId"]: r for r in rows}
    # Grid evidence must see every onset first: the last note of a triplet is
    # often short and leads to a longer next-beat principal. If we removed it
    # as a grace candidate first, that triplet would lose its third onset and
    # could never be recognized. Choose grids on all rows, then only allow
    # ornaments on beats that were not classified as triplet.
    grids, grid_info = _choose_grids(rows, total_beats, set())
    triplet_beats = set(grid_info.get("selectedBeats", []))
    grace_for = detect_grace_notes(rows)
    grace_for = {gid: src for gid, src in grace_for.items()
                 if _beat_index(float(by_id[gid]["raw_on_tick"]), total_beats) not in triplet_beats}

    # First pass: normal notes on the chosen beat grid. Offsets remain the old
    # independent-snap value only long enough to compute the before/after diagnostic.
    for row in rows:
        row["gridKind"] = "binary"
        row["gridStepTicks"] = BINARY_STEP
        if row["eventId"] in grace_for:
            row["gridKind"] = "grace"
            row["gridStepTicks"] = None
            continue
        raw_on, raw_off = float(row["raw_on_tick"]), float(row["raw_off_tick"])
        beat = _beat_index(raw_on, total_beats)
        kind = grids.get(beat, "binary")
        step = TRIPLET_STEP if kind == "triplet" else BINARY_STEP
        row["gridKind"] = kind
        row["gridStepTicks"] = step
        row["durationGridStepTicks"] = step
        row["on_tick"] = snap(raw_on, step)
        row["off_tick"] = snap(raw_off, BINARY_STEP)  # diagnostic "before" independent snap
        if row["off_tick"] <= row["on_tick"]:
            row["off_tick"] = row["on_tick"] + step
        if row["off_tick"] > total_ticks:
            row["off_tick"] = total_ticks
        if row["off_tick"] <= row["on_tick"]:
            row["on_tick"] = max(0, total_ticks - step)
            row["off_tick"] = total_ticks

    # Duration refinement, generalized to the selected grid. The "before"
    # diagnostics always mean the old 60-tick binary policy, for comparability.
    duration_before: list[float] = []
    duration_after: list[float] = []
    for row in rows:
        if row["gridKind"] == "grace":
            continue
        step = int(row["gridStepTicks"])
        old_on = snap(float(row["raw_on_tick"]), BINARY_STEP)
        old_off = snap(float(row["raw_off_tick"]), BINARY_STEP)
        old_duration = max(1, old_off - old_on)
        raw_duration = max(1.0, float(row["raw_off_tick"]) - float(row["raw_on_tick"]))
        duration_step = step
        if row["gridKind"] == "triplet" and raw_duration > TRIPLET_LEGATO_CAP_MAX_RAW_DURATION:
            # Long bass/chord tones on a triplet beat are not part of the
            # triplet run. A 7/6-quarter rounding creates exotic 12:7 tuplets
            # in MusicXML. Keep their onset on the triplet beat but quantize
            # their length on the ordinary binary grid.
            duration_step = BINARY_STEP
        row["durationGridStepTicks"] = duration_step
        duration_ticks = _quantize_duration(raw_duration, duration_step)
        off_tick = int(row["on_tick"]) + duration_ticks
        if off_tick > total_ticks:
            off_tick = total_ticks
        if off_tick <= row["on_tick"]:
            row["on_tick"] = max(0, total_ticks - step)
            off_tick = total_ticks
        row["off_tick"] = off_tick
        duration_before.append(old_duration - raw_duration)
        duration_after.append((off_tick - row["on_tick"]) - raw_duration)

    # Transkun often leaves a release tail on each note of a fast run. On a
    # triplet beat those tails overlap the following nearby-pitch notes and
    # MusicXML dresses the result as exotic tuplets/tied polyphony. Cap the
    # short melodic triplet notes at the next nearby-pitch onset inside their
    # own sounding span. Beat-aligned bass/long notes and a real parallel chord
    # (simultaneous onsets are not "following") stay untouched.
    triplet_legato_capped = 0
    quantized_onset_rows = sorted(rows, key=lambda r: (int(r.get("on_tick", 0)), r["pitch"], r["sourceIndex"]))
    for i, row in enumerate(quantized_onset_rows):
        if row.get("gridKind") != "triplet":
            continue
        raw_duration = float(row["raw_off_tick"]) - float(row["raw_on_tick"])
        if raw_duration > TRIPLET_LEGATO_CAP_MAX_RAW_DURATION:
            continue
        on, off = int(row["on_tick"]), int(row["off_tick"])
        later = [int(n["on_tick"]) for n in quantized_onset_rows[i + 1:]
                 if on < int(n["on_tick"]) < off and n.get("gridKind") != "grace"
                 and abs(int(n["pitch"]) - int(row["pitch"])) <= TRIPLET_LEGATO_CAP_PITCH_DISTANCE]
        if later:
            row["off_tick"] = min(later)
            triplet_legato_capped += 1
    if triplet_legato_capped:
        duration_after = [float((r["off_tick"] - r["on_tick"]) -
                                max(1.0, float(r["raw_off_tick"]) - float(r["raw_on_tick"])))
                          for r in rows if r.get("gridKind") != "grace"]

    # Attach grace notes to their principal. The grid ticks are deliberately
    # tiny ornamental playback slots, not measured rhythmic values; MusicXML
    # writes them as zero-duration grace notes and MIDI/roll keep a short
    # audible/visible lead-in.
    groups: dict[int, list[dict]] = defaultdict(list)
    for gid, principal_source in grace_for.items():
        groups[principal_source].append(by_id[gid])
    for principal_source, graces in groups.items():
        # Find the final quantized principal row by its stable source index.
        principals = [r for r in rows if r["sourceIndex"] == principal_source]
        if not principals:
            continue
        p_on = max(0, int(principals[0]["on_tick"]))
        principal_id = principals[0]["eventId"]
        # Coincident grace notes share an onset; sequential grace notes get a
        # small preceding slot each, all ending at the principal onset.
        by_onset: dict[float, list[dict]] = defaultdict(list)
        for g in graces:
            by_onset[round(float(g["raw_on_tick"]), 3)].append(g)
        clusters = [by_onset[k] for k in sorted(by_onset)]
        slot = min(GRACE_SLOT_TICKS, max(1, p_on // (len(clusters) + 1)))
        for i, cluster in enumerate(clusters):
            on = max(0, p_on - slot * (len(clusters) - i))
            off = max(on + 1, on + slot)
            off = min(off, p_on if p_on > on else total_ticks)
            for g in sorted(cluster, key=lambda r: (r["pitch"], r["sourceIndex"])):
                g["on_tick"] = int(on)
                g["off_tick"] = int(max(on + 1, min(off, total_ticks)))
                g["ornament"] = {"kind": "grace", "principalEventId": principal_id,
                                 "principalSourceIndex": int(principal_source),
                                 "playbackSlotTicks": int(slot)}

    rows.sort(key=lambda r: (r["on_tick"], r["pitch"], r["off_tick"], r["sourceIndex"]))

    # An ornament slot can begin while a previous same-pitch note still
    # sounds. Trim that previous sounding note at the ornament onset; all other
    # same-pitch overlaps keep the existing hard failure policy.
    trimmed = 0
    grouped: dict[int, list[dict]] = defaultdict(list)
    for r in rows:
        grouped[r["pitch"]].append(r)
    for group in grouped.values():
        group.sort(key=lambda r: (r["on_tick"], r["sourceIndex"]))
        for i, current in enumerate(group):
            for following in group[i + 1:]:
                if following["on_tick"] >= current["off_tick"]:
                    break
                if following.get("gridKind") == "grace" and following["on_tick"] > current["on_tick"]:
                    current["off_tick"] = following["on_tick"]
                    trimmed += 1
                    if current["off_tick"] <= current["on_tick"]:
                        raise SystemExit("grace quantization collapsed an earlier same-pitch note")
                    continue
                break

    triplets = [r for r in rows if r.get("gridKind") == "triplet"]
    # A beat can be classified triplet while a bass/chord onset at the beat
    # boundary is still an ordinary binary-aligned note. Count as "triplet
    # onsets" those whose tick/duration cannot be expressed on the legacy
    # 60-tick grid; this avoids inflating the headline count with those bass
    # notes. (`tripletGridNoteCount` retains all notes quantized on such beats.)
    triplet_onsets = [r for r in triplets if
                      (int(r["on_tick"]) % BINARY_STEP != 0
                       or int(r["off_tick"]) % BINARY_STEP != 0)]
    graces = [r for r in rows if r.get("gridKind") == "grace"]
    meta = {
        "version": "piano-adaptive-triplet-grace-v194",
        "method": "per-beat phase-tolerant onset residual chooses legacy 1/32 (60 ticks) or sixteenth-note triplet (80 ticks); conservative grace-note candidates use explicit ornament slots; duration rounded on selected grid",
        "binaryOnsetStepTicks": BINARY_STEP, "tripletOnsetStepTicks": TRIPLET_STEP,
        "minBinaryDurationTicks": BINARY_STEP, "minTripletDurationTicks": TRIPLET_STEP,
        "tripletBeatCount": len(grid_info.get("selectedBeats", [])),
        "tripletOnsetCount": len(triplet_onsets), "tripletGridNoteCount": len(triplets),
        "tripletNoteCount": len(triplet_onsets),
        "graceCount": len(graces),
        "tripletDurationsCappedToNearbyOnset": triplet_legato_capped,
        "tripletDetection": grid_info,
        "graceDetection": {
            "method": "short grace candidate leading to a longer nearby-pitch principal",
            "maxCandidateDurationTicks": MAX_GRACE_DURATION_TICKS,
            "maxOnsetSpanTicks": MAX_GRACE_SPAN_TICKS,
            "maxReleaseGapTicks": MAX_GRACE_GAP_TICKS,
            "maxPitchDistanceSemitones": MAX_GRACE_PITCH_DISTANCE,
            "candidateNote": "Suggested ornament notation from timing/pitch; not original score ground truth.",
        },
        "ornaments": {r["eventId"]: r["ornament"] for r in graces if r.get("ornament")},
        "durationRefinement": {
            "version": "piano-adaptive-duration-v194",
            "method": "quantise duration from snapped onset on selected binary/triplet grid",
            "meanAbsErrorTicksBefore": round(sum(abs(x) for x in duration_before) / len(duration_before), 3) if duration_before else 0.0,
            "meanAbsErrorTicksAfter": round(sum(abs(x) for x in duration_after) / len(duration_after), 3) if duration_after else 0.0,
            "noteCount": len(duration_before),
        },
        "samePitchTrimmedForGrace": trimmed,
    }
    return rows, meta
