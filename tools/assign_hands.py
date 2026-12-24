#!/usr/bin/env python3
"""Assign estimated left/right piano hands to quantised notes (v1.9.2).

This is a deterministic, explainable rule/optimisation pass -- not a claim to
recover the original performer's exact fingering.  It uses no new weights.

For each onset group, notes are split monotonically by pitch: the lowest k
notes may go to the left hand and the rest to the right hand.  A beam search
minimises a cost combining:
  * a soft middle-C register prior (C4-ish notes may belong to either hand);
  * comfortable hand span for simultaneous notes;
  * movement from the hand's previous centre, with less weight after a rest;
  * an extra cost for large leaps.
Every piano note receives exactly one of 'L' or 'R'.  Guitar notes stay ''.
"""

from __future__ import annotations

from typing import Any, Iterable


PPQ = 480
MAX_SOFT_SPAN = 12.0       # an octave is comfortable for either hand
HARD_SPAN = 16.0           # beyond a tenth is expensive (not impossible)
REGISTER_WEIGHT = 2.0
MOVEMENT_WEIGHT = 1.05


def _register_cost(pitch: int, hand: str) -> float:
    """Soft register preference: C4 can be either hand, C#4 is the boundary."""
    if hand == "L":
        return max(0.0, float(pitch) - 60.0) * REGISTER_WEIGHT
    return max(0.0, 62.0 - float(pitch)) * REGISTER_WEIGHT


def _span_cost(pitches: list[int]) -> float:
    if len(pitches) < 2:
        return 0.0
    span = max(pitches) - min(pitches)
    return (max(0.0, span - MAX_SOFT_SPAN) * 0.9 +
            max(0.0, span - HARD_SPAN) * 3.0)


def _movement_cost(previous: float | None, previous_tick: int | None,
                   pitches: list[int], tick: int) -> float:
    if previous is None or previous_tick is None or not pitches:
        return 0.0
    centre = sum(pitches) / float(len(pitches))
    gap = max(0, int(tick) - int(previous_tick))
    # After a long rest a hand can reposition cheaply.  A short gap has full
    # continuity weight.
    weight = 1.0 if gap <= 2 * PPQ else max(0.25, (2.0 * PPQ) / float(gap))
    distance = abs(centre - previous)
    return (distance * MOVEMENT_WEIGHT +
            max(0.0, distance - 12.0) * 0.8) * weight


def assign_hands(rows: list[dict[str, Any]], *, beam_width: int = 24) -> tuple[dict[str, str], dict]:
    """Return ``({eventId: 'L'|'R'}, diagnostics)`` for piano score rows.

    ``rows`` are the quantised score rows (on_tick/off_tick/pitch/eventId).
    They must have unique event ids.  Input order is not important.
    """
    if not rows:
        return {}, {"method": "rule-dp-v192", "noteCount": 0, "leftCount": 0, "rightCount": 0}
    ordered = sorted(rows, key=lambda r: (int(r["on_tick"]), int(r["pitch"]),
                                           int(r.get("off_tick", 0)), str(r["eventId"])))
    ids = [str(r["eventId"]) for r in ordered]
    if len(set(ids)) != len(ids):
        raise ValueError("assign_hands requires unique event ids")

    groups: list[list[int]] = []
    for i, row in enumerate(ordered):
        if groups and int(row["on_tick"]) == int(ordered[groups[-1][0]]["on_tick"]):
            groups[-1].append(i)
        else:
            groups.append([i])

    # State: cost, last left centre, last right centre, last left tick, last right tick,
    # previous node, indices/assignments of the current group.  The parent chain
    # keeps memory small even for long recordings.
    class State:
        __slots__ = ("cost", "left", "right", "left_tick", "right_tick", "prev", "indices", "choice")

        def __init__(self, cost, left, right, left_tick, right_tick, prev=None,
                     indices=(), choice=()):
            self.cost = float(cost)
            self.left = left
            self.right = right
            self.left_tick = left_tick
            self.right_tick = right_tick
            self.prev = prev
            self.indices = indices
            self.choice = choice

    beam = [State(0.0, None, None, None, None)]
    for indices in groups:
        tick = int(ordered[indices[0]]["on_tick"])
        pitched = sorted((int(ordered[i]["pitch"]), i) for i in indices)
        pitches = [p for p, _i in pitched]
        candidates: list[State] = []
        for state in beam:
            for k in range(len(pitches) + 1):
                left_pitches = pitches[:k]
                right_pitches = pitches[k:]
                cost = state.cost
                if left_pitches:
                    cost += sum(_register_cost(p, "L") for p in left_pitches)
                    cost += _span_cost(left_pitches)
                    cost += _movement_cost(state.left, state.left_tick, left_pitches, tick)
                if right_pitches:
                    cost += sum(_register_cost(p, "R") for p in right_pitches)
                    cost += _span_cost(right_pitches)
                    cost += _movement_cost(state.right, state.right_tick, right_pitches, tick)
                new_left = (sum(left_pitches) / float(len(left_pitches))) if left_pitches else state.left
                new_right = (sum(right_pitches) / float(len(right_pitches))) if right_pitches else state.right
                new_lt = tick if left_pitches else state.left_tick
                new_rt = tick if right_pitches else state.right_tick
                choice = ("L",) * k + ("R",) * (len(pitches) - k)
                candidates.append(State(cost, new_left, new_right, new_lt, new_rt,
                                        state, tuple(i for _p, i in pitched), choice))
        # Keep the cheapest distinct hand-position states.  Rounding only the
        # deduplication key avoids float-noise duplicates; the real floats are
        # retained for future group costs.
        candidates.sort(key=lambda s: (round(s.cost, 9), str(s.choice), len(s.indices)))
        seen = set()
        beam = []
        for candidate in candidates:
            key = (None if candidate.left is None else round(candidate.left, 3),
                   None if candidate.right is None else round(candidate.right, 3),
                   candidate.left_tick, candidate.right_tick)
            if key in seen:
                continue
            seen.add(key)
            beam.append(candidate)
            if len(beam) >= max(4, int(beam_width)):
                break
        if not beam:
            raise RuntimeError("hand assignment beam became empty")

    best = min(beam, key=lambda s: (round(s.cost, 9), str(s.choice)))
    result = [""] * len(ordered)
    node = best
    while node is not None:
        for index, hand in zip(node.indices, node.choice):
            result[index] = hand
        node = node.prev
    if any(hand not in ("L", "R") for hand in result):
        raise RuntimeError("hand assignment did not cover every piano note")
    by_id = {ids[i]: result[i] for i in range(len(ids))}
    left = [ordered[i] for i, hand in enumerate(result) if hand == "L"]
    right = [ordered[i] for i, hand in enumerate(result) if hand == "R"]
    info = {
        "method": "rule-dp-v192",
        "label": "音高+和弦跨度+手位连续性（规则最小代价）",
        "noteCount": len(ordered),
        "leftCount": len(left),
        "rightCount": len(right),
        "leftPitchRange": [min((int(r["pitch"]) for r in left), default=None),
                           max((int(r["pitch"]) for r in left), default=None)],
        "rightPitchRange": [min((int(r["pitch"]) for r in right), default=None),
                            max((int(r["pitch"]) for r in right), default=None)],
        "note": "Estimated recommended hands from deterministic rules, not original performer ground truth.",
        "parameters": {"softRegisterBoundaryMidi": 61,
                       "comfortableSpanSemitones": int(MAX_SOFT_SPAN),
                       "beamWidth": int(max(4, int(beam_width)))},
    }
    return by_id, info


def apply_hands(rows: Iterable[dict[str, Any]], *, beam_width: int = 24) -> dict:
    """Assign and mutate score rows in place. Return diagnostics for the score."""
    materialised = list(rows)
    mapping, info = assign_hands(materialised, beam_width=beam_width)
    for row in materialised:
        row["hand"] = mapping[str(row["eventId"])]
    return info
