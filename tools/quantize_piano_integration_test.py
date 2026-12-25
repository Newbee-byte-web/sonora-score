#!/usr/bin/env python3
"""Integration test: controlled piano performance -> code/MIDI/MusicXML/roll/page.

This deliberately feeds a known set of performance rows (not a Transkun result)
so it can verify the v1.9.4 quantizer itself:
  * beat 0: three eighth-triplets; beat 1: six sixteenth-triplets;
  * beat 2: straight eighths; beat 6: another eighth-note triplet;
  * one short grace candidate before a longer principal in measure 2.
The fixture lives under 曲目/test_quant_v194_fixture (never user data).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SID = "test_quant_v194_fixture"
FOLDER = ROOT / "曲目" / SID
HTML = ROOT / "logs" / "web" / "v194_quant_fixture.html"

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


def run(args: list[str]) -> None:
    r = subprocess.run([sys.executable, *args], cwd=str(ROOT), capture_output=True,
                       text=True, encoding="utf-8")
    if r.returncode:
        print(r.stdout[-3000:])
        print(r.stderr[-3000:])
        raise SystemExit(f"command failed ({r.returncode}): {' '.join(args)}")


def build_fixture() -> None:
    if FOLDER.exists():
        resolved = FOLDER.resolve()
        if resolved.parent != (ROOT / "曲目").resolve() or resolved.name != SID:
            raise SystemExit(f"refusing unexpected fixture path {resolved}")
        shutil.rmtree(FOLDER)
    FOLDER.mkdir(parents=True)
    tps = 960.0  # 120 BPM, PPQ 480
    # (raw on tick, raw off tick, pitch)
    spec = [
        (0, 160, 72), (0, 480, 48), (160, 320, 74), (320, 480, 76),
        (480, 560, 79), (560, 640, 77), (640, 720, 76), (720, 800, 74),
        (800, 880, 72), (880, 960, 71),
        (960, 1200, 62), (960, 1440, 43), (1200, 1440, 65), (1440, 1920, 60),
        (1920, 2400, 48), (1980, 2010, 71), (2020, 2500, 72), (2400, 2880, 67),
        (2880, 3040, 76), (2880, 3360, 43), (3040, 3200, 74), (3200, 3360, 72),
        (3360, 3840, 41), (3360, 3840, 72),
    ]
    notes = [{"pitch": p, "onset_s": a / tps, "offset_s": b / tps, "velocity": 80}
             for a, b, p in spec]
    perf = {"schemaVersion": "2.1", "id": SID, "transcriptionMode": "piano",
            "model": "controlled-fixture-not-model", "audioDurationSeconds": 4.0,
            "pedalExtensionApplied": False, "pedal": [], "noteCount": len(notes),
            "notes": notes}
    beats = [round(i * 0.5, 6) for i in range(8)]
    structure = {
        "schemaVersion": "2.1", "id": SID, "timeSig": [4, 4], "timeSignature": "4/4",
        "bpm": 120.0, "beatIntervalMedianS": 0.5, "ppq": 480, "beatTimes": beats,
        "beatPositions": [1, 2, 3, 4, 1, 2, 3, 4], "pickupBeats": 0,
        "downbeats": [0.0, 2.0], "inferredBeats": [], "audioDurationS": 4.0,
        "scoreEndS": 4.0, "measureCount": 2,
        "key": {"name": "C major", "tonic": "C", "mode": "major", "base": 60},
        "keySig": "",
        "measures": [{"index": 1, "start_s": 0.0, "end_s": 2.0, "start_tick": 0, "end_tick": 1920},
                     {"index": 2, "start_s": 2.0, "end_s": 4.0, "start_tick": 1920, "end_tick": 3840}],
    }
    meta = {"schemaVersion": "2.1", "id": SID,
            "title": "v1.9.4 三连音/装饰音量化测试", "artist": "Sonora controlled fixture",
            "source": {"file": "controlled-fixture"}, "excerpt": {"start_s": 0, "end_s": 4.0, "duration_s": 4.0},
            "audio": {"file": "00_audio.wav", "duration_s": 4.0},
            "notes": ["Controlled performance rows for quantizer integration testing; not a Transkun result.",
                      "The grace row and triplet groups are known by construction."]}
    for name, obj in (("20_perf_primary.json", perf), ("41_structure.json", structure), ("00_meta.json", meta)):
        (FOLDER / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_derivatives() -> None:
    sys.path.insert(0, str(ROOT / "web"))
    sys.path.insert(0, str(ROOT / "tools"))
    import transcribe_job
    import build_duration_variants as dv

    score = json.loads((FOLDER / "60_score_code.json").read_text(encoding="utf-8"))
    structure = json.loads((FOLDER / "41_structure.json").read_text(encoding="utf-8"))
    meta = json.loads((FOLDER / "00_meta.json").read_text(encoding="utf-8"))
    perf = json.loads((FOLDER / "20_perf_primary.json").read_text(encoding="utf-8"))
    qmap = json.loads((FOLDER / "60_quantize_map.json").read_text(encoding="utf-8"))
    quantized = transcribe_job._build_quantized_roll(score, structure, meta, perf)
    raw = dv.build_raw_roll(quantized, perf, qmap)
    pedal, _stats = dv.build_pedal_roll(raw, perf)
    pedal["durationMs"] = max(4000, max(n["offMs"] for n in pedal["notes"]))
    for name, data in (("60_roll_quantized_A.json", quantized), ("61_roll_raw.json", raw),
                       ("61_roll_pedal.json", pedal), ("60_roll.json", pedal)):
        (FOLDER / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    run(["tools/build_staff.py", "--id", SID])
    run(["tools/export_midi.py", "--id", SID])
    HTML.parent.mkdir(parents=True, exist_ok=True)
    run(["tools/build_page.py", "--id", SID, "--out", str(HTML), "--midi-filename", "v194_quant_fixture.mid"])


def verify() -> None:
    import mido
    import apply_edits
    score = json.loads((FOLDER / "60_score_code.json").read_text(encoding="utf-8"))
    qmap = json.loads((FOLDER / "60_quantize_map.json").read_text(encoding="utf-8"))
    quant = score["quantization"]
    events = {e["eventId"]: e for e in qmap["events"]}
    check(score["noteCount"] == 24 and len(score["code"]) == 24 and all(len(r) == 5 for r in score["code"]),
          "24 notes remain in the five-column score code")
    check(quant["version"] == "piano-adaptive-triplet-grace-v194"
          and quant["tripletDetection"]["selectedBeats"] == [0, 1, 6]
          and quant["tripletBeatCount"] == 3,
          "adaptive quantizer finds the three controlled triplet beats")
    check(quant["tripletOnsetCount"] == 12 and quant["tripletGridNoteCount"] == 14,
          "12 non-binary triplet onsets (14 notes on triplet-grid beats including beat-aligned bass)")
    check([events[f"n{i:04d}"]["on_tick"] for i in [0, 2, 3]] == [0, 160, 320]
          and [events[f"n{i:04d}"]["off_tick"] for i in [0, 2, 3]] == [160, 320, 480]
          and all(events[f"n{i:04d}"]["gridStepTicks"] == 80 for i in [0, 2, 3]),
          "eighth-note triplet starts/ends stay exactly 0/160/320/480 ticks")
    check(all(events[f"n{i:04d}"]["off_tick"] - events[f"n{i:04d}"]["on_tick"] == 80
              for i in range(4, 10)),
          "six sixteenth-triplets stay 80 ticks each (not forced to 60/120)")
    check(events["n0015"]["gridKind"] == "grace" and events["n0015"]["pitch"] == 71
          and events["n0015"]["ornament"]["principalEventId"] == "n0016"
          and events["n0015"]["off_tick"] == events["n0016"]["on_tick"],
          "grace row is explicitly marked and ends at its principal onset")
    check(quant["graceCount"] == 1 and len(score.get("ornaments", {})) == 1
          and score["durationRefinement"]["meanAbsErrorTicksAfter"] < score["durationRefinement"]["meanAbsErrorTicksBefore"],
          "one grace candidate is recorded; adaptive duration error improves vs binary baseline")
    roll = json.loads((FOLDER / "60_roll.json").read_text(encoding="utf-8"))
    grace_roll = [n for n in roll["notes"] if (n.get("ornament") or {}).get("kind") == "grace"]
    check(len(roll["notes"]) == 24 and len(grace_roll) == 1
          and grace_roll[0]["eventId"] == "n0015" and grace_roll[0]["ornament"]["principalEventId"] == "n0016",
          "ornament metadata survives raw/pedal roll construction")
    check(all((n.get("ornament") or {}).get("kind") == "grace" for n in json.loads(
        (FOLDER / "60_roll_quantized_A.json").read_text(encoding="utf-8"))["notes"] if n["eventId"] == "n0015"),
          "quantized roll also carries grace metadata")
    midi = mido.MidiFile(str(FOLDER / "44_score_export.mid"))
    tick = 0
    note_ticks = []
    for msg in midi.merged_track:  # iteration over MidiFile itself yields seconds
        tick += int(msg.time)
        if msg.type == "note_on" and msg.velocity > 0:
            note_ticks.append(tick)
    check(len(note_ticks) == 24 and all(x in note_ticks for x in [0, 160, 320, 480, 560, 640]),
          "export MIDI keeps the exact 80-tick triplet onsets")
    xml = (FOLDER / "43_score_hands.musicxml").read_text(encoding="utf-8")
    check(xml.count("<grace") == 1 and 'slash="yes"' in xml
          and "<actual-notes>3</actual-notes>" in xml and "<tuplet-number>3</tuplet-number>" in xml,
          "MusicXML contains a real slash grace note and explicit triplet notation")
    pages = json.loads((FOLDER / "60_staff_pages.json").read_text(encoding="utf-8"))
    check(pages["pageCount"] >= 1 and all("<svg" in s and "</svg>" in s for s in pages["pages"]),
          "staff SVG pages rendered for the triplet/grace score")
    run(["tools/check_staff.py", "--id", SID])
    run(["tools/check_score.py", "--id", SID])
    html = HTML.read_text(encoding="utf-8")
    check("ornament" in html and "piano-adaptive-triplet-grace-v194" in html
          and "n0016" in html,
          "single-file practice page embeds ornament and adaptive-quantization metadata")
    try:
        edited = apply_edits.load_events(score)
        apply_edits.validate_events(edited, int(score["totalTicks"]))
        edit_ok = edited["n0015"].get("ornament", {}).get("kind") == "grace"
    except SystemExit:
        edit_ok = False
    check(edit_ok, "manual-edit validation accepts 80-tick triplets and explicit grace ornaments")


def main() -> int:
    build_fixture()
    run(["tools/build_score.py", "--id", SID])
    build_derivatives()
    verify()
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed+len(failed)} checks")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
