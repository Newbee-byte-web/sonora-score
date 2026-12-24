#!/usr/bin/env python3
"""Focused deterministic tests for the v1.9.2 rule-DP hand estimator."""

from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from assign_hands import apply_hands, assign_hands  # noqa: E402

passed = 0
failed: list[str] = []


def check(condition: bool, label: str) -> None:
    global passed
    if condition:
        passed += 1
        print("[PASS] " + label)
    else:
        failed.append(label)
        print("[FAIL] " + label)


def rows_for(pitches: list[int]) -> list[dict]:
    return [{"eventId": f"n{i:04d}", "on_tick": i * 480, "off_tick": i * 480 + 480,
             "pitch": int(p)} for i, p in enumerate(pitches)]


def main() -> int:
    check(assign_hands([])[1]["noteCount"] == 0, "empty score has no made-up hands")
    for name, pitches, expected in (
            ("ascending treble melody stays right", [64, 65, 67, 69, 71, 72, 74, 76], set("R")),
            ("descending bass line stays left", [48, 47, 45, 43, 41, 40, 38, 36], set("L")),
    ):
        rows = rows_for(pitches)
        mapping, info = assign_hands(rows)
        check(set(mapping.values()) == expected and info["noteCount"] == len(rows), name)

    rows = rows_for([36, 43, 48, 60, 64, 67, 72, 79])
    mapping, info = assign_hands(rows)
    at_tick = [(r["pitch"], mapping[r["eventId"]]) for r in rows]
    left = [p for p, h in at_tick if h == "L"]
    right = [p for p, h in at_tick if h == "R"]
    check(len(left) + len(right) == len(rows) and max(left) < min(right),
          "simultaneous wide chord splits monotonically low-to-left / high-to-right")
    check(max(left) - min(left) < 79 - 36 and max(right) - min(right) < 79 - 36,
          "wide chord split shortens the span each hand must cover")
    check(info["method"] == "rule-dp-v192" and info["leftCount"] == len(left) and info["rightCount"] == len(right),
          "diagnostics count every assigned hand")

    rows = rows_for([76, 74, 72, 69, 67, 65, 64, 62, 60, 59, 57])
    mapping, _ = assign_hands(rows)
    check("".join(mapping[f"n{i:04d}"] for i in range(6)) == "RRRRRR",
          "descending melody keeps right-hand continuity through the mid register")
    rows2 = rows_for([76, 74, 72, 69, 67, 65, 64, 62, 60, 59, 57])
    mapping2, _ = assign_hands(rows2)
    check(mapping == mapping2, "assignment is deterministic for same notes")

    rows = rows_for([48, 67, 48, 71, 43, 72])
    info = apply_hands(rows)
    check(all(r["hand"] in ("L", "R") for r in rows) and info["leftCount"] == 3 and info["rightCount"] == 3,
          "apply_hands mutates all rows while alternating bass/accompaniment stays left and treble right")

    sample = ROOT / "曲目" / "test_public_demo_002" / "60_score_code.json"
    if sample.exists():
        score = json.loads(sample.read_text(encoding="utf-8"))
        info = score.get("handAssignment") or {}
        check(info.get("method") == "rule-dp-v192" and info.get("leftCount") == 9 and info.get("rightCount") == 15,
              "bundled 24-note sample is 9 left / 15 right")
        check(set(row[4] for row in score["code"]) == {"L", "R"},
              "bundled sample score code has no unknown hands")

    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
