#!/usr/bin/env python3
"""Focused v1.8.1 piano patch checks: 10-minute limit, durations, rounded roll."""

from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "web"))
sys.path.insert(0, str(ROOT / "tools"))

passed = 0
failed: list[str] = []


def check(condition: bool, label: str) -> None:
    global passed
    if condition:
        passed += 1
        print(f"[PASS] {label}")
    else:
        failed.append(label)
        print(f"[FAIL] {label}")


def main() -> int:
    import transcribe_job
    import build_staff
    from export_midi import duration_ms_by_score_key, refine_event_durations, score_events

    check(transcribe_job.MAX_DURATION_SECONDS == 600.0, "piano audio cap is exactly 10 minutes (600s)")
    error = transcribe_job.explain_job_failure(
        "这段音频 700 秒，超过本机桥接当前 10 分钟上限。请先截取一段再上传。")
    check(error.get("code") == "audio_too_long" and "10 分钟" in error.get("title", ""),
          "over-limit failure is explained as the 10-minute limit")
    check(error.get("hint") is not None and "改用钢琴" not in str(error),
          "duration failure offers same-workspace guidance, not cross-mode fallback")

    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    check("不超过 10 分钟（600 秒）的转谱区间" in app, "upload hint visibly states 10 minutes / 600 seconds selection cap")
    server = (ROOT / "web" / "bridge_server.py").read_text(encoding="utf-8")
    check('SERVICE_VERSION = "0.12.1"' in server and "SonoraApp/0.12.1" in server,
          "v1.9.0 portable runtime uses API 0.12.1")
    for feature in ("piano_long_audio_10min", "piano_duration_refinement", "piano_roll_rounded_visuals"):
        check(f'"{feature}"' in server, f"health advertises {feature}")

    template = (ROOT / "60_page" / "跟弹学习页_v2.html").read_text(encoding="utf-8")
    check("function roundedBlockPath(ctx, x, y, w, h, r)" in template and template.count("ctx.arcTo(") >= 4,
          "piano notes use a true arc-corner rounded path")
    check("ctx.strokeRect(xBlock + .5, top + .5" not in template,
          "piano active-note outline no longer has square strokeRect corners")
    check("rollCanvas.dataset.pianoNoteShape = 'rounded-arc'" in template and
          "rollCanvas.dataset.pianoNoteOutline = 'rounded-glow'" in template and
          "rollCanvas.dataset.pianoGrid = 'half-second'" in template,
          "roll exposes rounded-outline/glow and half-second-grid markers")
    check("var tRelease = Math.max(tAttack, t0 + dur - 0.012);" in template and
          "var tReleaseEnd = t0 + dur + 0.018;" in template,
          "sample playback holds the note body and uses only 12ms lead + 18ms tail")
    check("t0 + dur - 0.06" not in template,
          "old early 60ms fade that audibly shortened each piano note is gone")
    check("full-body-short-release-v181" in template,
          "refined playback envelope has a testable completion marker")

    resource = build_staff._verovio_resource_path()
    check(str(resource).isascii() and (resource / "Bravura.xml").exists(),
          "Verovio fonts always come from a complete ASCII cache path")
    import verovio
    toolkit = verovio.toolkit(False)
    check(bool(toolkit.setResourcePath(str(resource))),
          "Verovio toolkit actually accepts the prepared font-resource path")

    folder = ROOT / "曲目" / "clean01"
    if not (folder / "60_score_code.json").exists():
        # The public source ZIP deliberately excludes the generated One night
        # score (and its audio).  Core limit/visual/cache checks above still
        # run portably; generated-artifact duration checks need the local QA.
        print("[SKIP] clean01 generated artifacts are not part of the public package")
        print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
        return 0 if not failed else 1
    score = json.loads((folder / "60_score_code.json").read_text(encoding="utf-8"))
    qmap = json.loads((folder / "60_quantize_map.json").read_text(encoding="utf-8"))
    roll = json.loads((folder / "61_roll_pedal.json").read_text(encoding="utf-8"))
    refine = score.get("durationRefinement") or {}
    check(refine.get("version") == "piano-duration-relative-v181",
          "rebuilt piano score records the duration refinement")
    check(refine.get("meanAbsErrorTicksAfter", 999) < refine.get("meanAbsErrorTicksBefore", 0),
          "relative-duration rounding reduces grid length error")
    check(qmap["stats"].get("durationAbsErrorTicksMeanAfter", 999) <
          qmap["stats"].get("durationAbsErrorTicksMeanBefore", 0),
          "duration error improvement is recorded in the quantization map")

    duration_map = duration_ms_by_score_key(roll, qmap)
    events = score_events(score)
    check(len(duration_map) == len(events) == score["noteCount"] == 1513,
          "all 1513 piano events map exactly to performed roll durations")
    refined = [dict(e) for e in events]
    refine_event_durations(refined, duration_map, float(score["bpm"]), int(score["div"]))
    tick_ms = 60000.0 / float(score["bpm"]) / int(score["div"])
    errors = [abs((e["off_tick"] - e["on_tick"]) * tick_ms -
                  duration_map[(e["on_tick"], e["pitch"])]) for e in refined]
    raw_errors = [abs((e["off_tick"] - e["on_tick"]) * tick_ms -
                      duration_map[(e["on_tick"], e["pitch"])]) for e in events]
    check(sum(1 for x in errors if x <= tick_ms / 2 + 0.01) >= 0.85 * len(errors),
          "at least 85% of refined exported note lengths are within half a MIDI tick")
    check(sum(errors) < sum(raw_errors) / 4,
          "exported performance lengths greatly improve over score-grid lengths")
    check(sum(e["off_tick"] == e["on_tick"] for e in refined) == 0,
          "duration refinement never produces a zero-length note")
    # Same-pitch overlap cap used by the export must be explicit.
    test_events = [{"on_tick": 0, "off_tick": 60, "pitch": 60, "velocity": 80},
                   {"on_tick": 120, "off_tick": 240, "pitch": 60, "velocity": 80}]
    refine_event_durations(test_events, {(0, 60): 500.0, (120, 60): 100.0},
                           60.0, 480)
    check(test_events[0]["off_tick"] == 120 and test_events[1]["off_tick"] == 168,
          "same-pitch re-strike caps sounding tail at the next onset")

    data = (ROOT / "web" / "assets" / "sample-sonora.html").read_bytes()
    check(b"rounded-arc" in data and b"full-body-short-release-v181" in data,
          "bundled piano sample page contains refined roll visuals and playback envelope")
    midi = (ROOT / "web" / "assets" / "sample-sonora.mid").read_bytes()
    import mido
    parsed = mido.MidiFile(file=__import__("io").BytesIO(midi))
    check(midi[:4] == b"MThd" and
          sum(1 for m in parsed if m.type == "note_on" and m.velocity > 0) == 24,
          "bundled piano sample MIDI remains a valid independent MIDI file")

    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
