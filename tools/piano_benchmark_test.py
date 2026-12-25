#!/usr/bin/env python3
"""Integrity tests for the frozen public piano benchmark v1."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "eval" / "piano_benchmark_v1"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    failed: list[str] = []
    passed = 0
    def check(ok: bool, label: str):
        nonlocal passed
        if ok:
            passed += 1
            print("[PASS] " + label)
        else:
            failed.append(label)
            print("[FAIL] " + label)
    manifest = json.loads((BASE / "manifest.json").read_text(encoding="utf-8"))
    check(manifest["name"] == "Sonora Piano Benchmark v1" and manifest["schemaVersion"] == "1.0",
          "manifest names frozen benchmark v1")
    check(manifest["splits"] == {"dev": ["mutopia_bwv_anh118", "mutopia_bwv_anh120"],
                                 "test": ["mutopia_bwv_anh121"]}, "dev/test split is frozen")
    expected = {"mutopia_bwv_anh118": (225, 123, 102, "B-flat major"),
                "mutopia_bwv_anh120": (165, 81, 84, "A minor"),
                "mutopia_bwv_anh121": (149, 69, 80, "C minor")}
    for item in manifest["items"]:
        iid = item["id"]
        mp = BASE / item["audio"]
        gp = BASE / item["gold"]
        check(mp.exists() and sha(mp) == item["audioSha256"], f"{iid} audio exists and hash matches manifest")
        check(gp.exists() and sha(gp) == item["goldSha256"], f"{iid} gold exists and hash matches manifest")
        info = sf.info(str(mp))
        check(info.samplerate == 44100 and info.channels == 1 and abs(info.duration-item["audioDurationSeconds"]) < 0.01,
              f"{iid} audio is 44.1kHz mono with declared duration")
        gold = json.loads(gp.read_text(encoding="utf-8"))
        n, l, r, key = expected[iid]
        check(gold["noteCount"] == n and len(gold["notes"]) == n and gold["handCounts"] == {"L": l, "R": r},
              f"{iid} has {n} reference notes and L{l}/R{r}")
        check(gold["key"] == key and gold["timeSignature"] == "3/4" and gold["synthetic"] is True,
              f"{iid} gold declares key/meter and synthetic provenance")
        notes = gold["notes"]
        check(all(0 <= x["onset_s"] < x["offset_s"] <= gold["duration_s"] + 1e-6 for x in notes)
              and all(x["hand"] in ("L", "R") for x in notes)
              and all(21 <= x["pitch"] <= 108 for x in notes),
              f"{iid} every gold note is in-range and assigned L/R")
        check(all(a["onset_s"] <= b["onset_s"] for a, b in zip(notes, notes[1:])),
              f"{iid} notes are time ordered")
        check(len(gold["beats"]) >= 2 and all(a < b for a, b in zip(gold["beats"], gold["beats"][1:]))
              and gold["beats"][0] == 0.0 and abs(gold["beats"][1]-gold["beatInterval_s"]) < 1e-5,
              f"{iid} reference beats are monotonic from zero at declared interval")
        check(len(gold["downbeats"]) == len(gold["beats"][::3])
              and all(abs(gold["downbeats"][k]-gold["beats"][k*3]) < 1e-6 for k in range(len(gold["downbeats"]))),
              f"{iid} downbeats every 3rd reference beat")
        check(item["goldNoteCount"] == n and item["goldHandCounts"] == gold["handCounts"],
              f"{iid} manifest counts agree with gold")
    baseline = ROOT / "logs/web/piano_benchmark_v193.json"
    if baseline.exists():
        report = json.loads(baseline.read_text(encoding="utf-8"))
        check(len(report["items"]) == 3 and all(it.get("hands", {}).get("prediction_label_coverage") == 1.0 for it in report["items"]),
              "baseline report has all three clips with full predicted hand coverage")
        check(all(it.get("performance") and it.get("rhythm") and it.get("notation") for it in report["items"]),
              "baseline report includes performance, rhythm and notation metrics for every clip")
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed+len(failed)} checks")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
