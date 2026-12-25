#!/usr/bin/env python3
"""Unit tests for v1.9.4 adaptive piano triplet/grace quantization."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from quantize_piano import quantize_piano_rows  # noqa: E402

passed = 0
failed: list[str] = []


def check(ok: bool, label: str):
    global passed
    if ok:
        passed += 1
        print("[PASS] " + label)
    else:
        failed.append(label)
        print("[FAIL] " + label)


def rows_for(spec: list[tuple[float, float, int]], start: int = 0) -> list[dict]:
    return [{"eventId": f"n{start+i:04d}", "sourceIndex": start+i, "pitch": pitch,
             "velocity": 80, "raw_on_tick": on, "raw_off_tick": off, "hand": "",
             "on_tick": 0, "off_tick": 0}
            for i, (on, off, pitch) in enumerate(spec)]


def main() -> int:
    total = 8 * 480
    # Straight sixteenths must keep the existing 60-tick binary behavior.
    spec = [(i*120, i*120+120, 60+i%12) for i in range(8)]
    rows, info = quantize_piano_rows(rows_for(spec), total)
    check(info["tripletBeatCount"] == 0 and all(r["gridKind"] == "binary" for r in rows),
          "straight sixteenths stay on legacy binary grid")
    check([r["on_tick"] for r in rows] == [i*120 for i in range(8)],
          "straight onsets are not changed by triplet candidates")
    check(info["graceCount"] == 0 and info["tripletOnsetCount"] == 0,
          "straight-only input reports no triplet/grace candidates")

    # Three exactly spaced triplet eighths in beat 0 (0,160,320); beat 1 straight quarter.
    spec = [(0,160,64),(160,320,67),(320,480,72),(480,960,60)]
    rows, info = quantize_piano_rows(rows_for(spec), total)
    by = {r["raw_on_tick"]: r for r in rows}
    check(info["tripletDetection"]["scope"] == "per_beat" and info["tripletDetection"]["selectedBeats"] == [0],
          "one triplet beat is detected locally")
    check(info["tripletBeatCount"] == 1 and info["tripletOnsetCount"] == 3,
          "three triplet onsets are counted")
    check([by[x]["gridStepTicks"] for x in (0,160,320)] == [80,80,80]
          and by[480]["gridStepTicks"] == 60,
          "triplet beat uses 80-tick grid; adjacent straight beat keeps 60")
    check([by[x]["on_tick"] for x in (0,160,320)] == [0,160,320]
          and [by[x]["off_tick"] for x in (0,160,320)] == [160,320,480],
          "triplet onsets and durations are preserved exactly (not 60/120/300)")

    # Triplets in two consecutive beats are selected per-beat; ordinary simple
    # pieces are not promoted to a global triplet grid merely because quarter/
    # eighth positions also happen to be multiples of 80.
    spec = [(i*160, i*160+160, 60+i) for i in range(6)]
    rows, info = quantize_piano_rows(rows_for(spec), total)
    check(info["tripletDetection"]["scope"] == "per_beat"
          and info["tripletDetection"]["selectedBeats"] == [0, 1]
          and info["tripletBeatCount"] == 2,
          "two consecutive triplet beats are selected without globalizing the whole piece")
    check([r["on_tick"] for r in rows] == [i*160 for i in range(6)]
          and all(r["gridStepTicks"] == 80 for r in rows),
          "per-beat triplet grids preserve all measured onsets")

    # A single grace candidate before a longer nearby principal.
    spec = [(0,40,71),(50,300,72)]
    rows, info = quantize_piano_rows(rows_for(spec), total)
    grace = next(r for r in rows if r["gridKind"] == "grace")
    principal = next(r for r in rows if r["gridKind"] != "grace")
    check(info["graceCount"] == 1 and grace["eventId"] == "n0000"
          and grace["ornament"]["principalEventId"] == principal["eventId"],
          "short neighbor note leading to longer principal is marked as grace")
    check(grace["on_tick"] < principal["on_tick"] and grace["off_tick"] == principal["on_tick"]
          and grace["gridStepTicks"] is None and grace["off_tick"] > grace["on_tick"],
          "grace gets an explicit short ornament slot before the principal")
    check(principal["on_tick"] == 60 and principal["gridStepTicks"] == 60,
          "principal keeps the normal measured binary quantization")
    check("n0000" in info["ornaments"] and info["ornaments"]["n0000"]["kind"] == "grace",
          "grace ornament metadata is exposed for MusicXML/staff")

    # Two grace notes lead to the same principal and stay in order.
    spec = [(0,30,71),(32,62,72),(68,400,74)]
    rows, info = quantize_piano_rows(rows_for(spec), total)
    graces = [r for r in rows if r["gridKind"] == "grace"]
    principal = next(r for r in rows if r["gridKind"] != "grace")
    check(info["graceCount"] == 2 and len(graces) == 2
          and all(r["ornament"]["principalEventId"] == principal["eventId"] for r in graces),
          "two sequential grace notes attach to the same principal")
    check(graces[0]["on_tick"] < graces[1]["on_tick"] < principal["on_tick"]
          and graces[0]["off_tick"] <= graces[1]["on_tick"]
          and graces[1]["off_tick"] == principal["on_tick"],
          "sequential grace slots preserve order and do not overlap")

    # Short note whose next note is equally short and far from a principal: not grace.
    spec = [(0,40,60),(45,85,60),(95,205,60),(220,700,60)]
    rows, info = quantize_piano_rows(rows_for(spec), total)
    check(info["graceCount"] == 0, "a rapid ordinary short-note run is not mass-classified as grace")

    # A longer note or a far-away pitch should not be forced into a grace.
    spec = [(0,130,71),(140,500,72)]
    _, info = quantize_piano_rows(rows_for(spec), total)
    check(info["graceCount"] == 0, "a 16th-like measured short note is not called grace")
    spec = [(0,40,48),(50,400,72)]
    _, info = quantize_piano_rows(rows_for(spec), total)
    check(info["graceCount"] == 0, "distant-pitch short note is not assumed to be a grace of the next note")

    # Malformed data should not become a magic guess.
    _, empty = quantize_piano_rows([], total)
    check(empty["graceCount"] == 0 and empty["tripletOnsetCount"] == 0,
          "empty input quantizes to no notes without a made-up ornament")
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed+len(failed)} checks")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
