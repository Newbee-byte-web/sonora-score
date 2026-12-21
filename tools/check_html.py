#!/usr/bin/env python3
"""Static checks for the P5 single-file HTML (P2/P3/P5 gates).

Usage:
    .venv\\Scripts\\python.exe tools\\check_html.py --id clean01

Checks the embedded roll, quantized score code and staff SVG against
60_roll.json, 60_score_code.json, 60_staff_pages.json and 60_export_log.json.
Browser interaction (canvas, views, ?diag=1) is covered by browser_smoke.py.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "dist" / "跟弹学习页_v2.html"


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the P3 single-file HTML.")
    parser.add_argument("--id", default="clean01")
    parser.add_argument("--html", type=Path, default=HTML)
    args = parser.parse_args()

    folder = ROOT / "曲目" / args.id
    roll = json.loads((folder / "60_roll.json").read_text(encoding="utf-8"))
    score = json.loads((folder / "60_score_code.json").read_text(encoding="utf-8"))
    staff = json.loads((folder / "60_staff_pages.json").read_text(encoding="utf-8"))
    midi_path = folder / "44_score_export.mid"
    midi_bytes = midi_path.read_bytes() if midi_path.exists() else b""
    log_path = folder / "60_export_log.json"
    export_log = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else {}
    html = args.html.read_text(encoding="utf-8")
    failures: list[str] = []

    def check(ok: bool, label: str) -> None:
        print(("[PASS] " if ok else "[FAIL] ") + label)
        if not ok:
            failures.append(label)

    def embedded_json(script_id: str):
        m = re.search(r'<script id="' + re.escape(script_id) + r'" type="application/json">(.*?)</script>', html, re.S)
        check(m is not None, f"embedded {script_id} script exists")
        if not m:
            return None
        try:
            return json.loads(m.group(1))
        except Exception as exc:
            check(False, f"embedded {script_id} JSON parses: {exc}")
            return None

    embedded = embedded_json("song-data")
    if embedded is not None:
        check(embedded == roll, "embedded song-data equals 60_roll.json")
        check(embedded.get("noteCount") == len(embedded.get("notes", [])),
              f"declared noteCount matches notes length ({embedded.get('noteCount')})")
        check(len(embedded.get("notes", [])) == roll["noteCount"],
              f"page note count equals source note count ({roll['noteCount']})")
        times = [n for n in embedded.get("notes", []) if 0 <= n["onMs"] < n["offMs"] <= embedded["durationMs"]]
        check(len(times) == len(embedded.get("notes", [])), "all roll notes have valid on/off inside duration")
        check(embedded.get("durationMs") == roll.get("durationMs"), "roll durationMs matches source")

    embedded_score = embedded_json("score-data")
    if embedded_score is not None:
        check(embedded_score == score, "embedded score-data equals 60_score_code.json")
        check(embedded_score.get("div") == 480, "score div = 480 (not 100)")
        check(embedded_score.get("noteCount") == len(embedded_score.get("code", [])),
              "score noteCount equals code length")
        check(embedded_score.get("noteCount") == roll["noteCount"], "score note count equals roll note count")
        check(len(embedded_score.get("eventIds", [])) == embedded_score["noteCount"],
              "score eventIds length equals noteCount")
        check(all(len(row) == 5 for row in embedded_score.get("code", [])),
              "every score code item is a 5-tuple [dt,midi,dur,vel,hand]")
        check(all(row[4] in ("", "L", "R") for row in embedded_score.get("code", [])),
              "hand is '', 'L' or 'R' (unknown stays ''; no midi>=split hard split)")

    midi_match = re.search(
        r'<script id="midi-data" type="application/octet-stream" data-filename="([^"]+)">([^<]*)</script>',
        html, re.S)
    check(midi_path.exists() and midi_bytes.startswith(b"MThd"), "44_score_export.mid exists and is MIDI")
    check(midi_match is not None, "embedded midi-data script exists")
    if midi_match and midi_bytes:
        check(midi_match.group(1) == "One-night_clean01_score.mid", "MIDI download filename is set")
        try:
            midi_embedded = base64.b64decode(midi_match.group(2).strip(), validate=True)
        except Exception:
            midi_embedded = b""
        check(midi_embedded == midi_bytes, "embedded MIDI base64 equals 44_score_export.mid")
    check("function downloadMidiFile" in html and '$(\'midiBtn\').addEventListener' in html,
          "MIDI download handler is present")

    embedded_staff = embedded_json("staff-pages")
    if embedded_staff is not None:
        check(embedded_staff == staff, "embedded staff-pages equals 60_staff_pages.json")
        check(embedded_staff.get("pageCount") == len(embedded_staff.get("pages", [])),
              f"staff pageCount = {embedded_staff.get('pageCount')} matches pages length")
        check(all("<svg" in page and "</svg>" in page for page in embedded_staff.get("pages", [])),
              "every embedded staff page contains SVG markup")
        check(embedded_staff.get("displaySplitPitch") == 60,
              "staff pages disclose the display split at MIDI 60")
        check(embedded_staff.get("notesOnTop", 0) + embedded_staff.get("notesOnBottom", 0) == score["noteCount"],
              "staff page metadata covers all score notes")

    # Static external-resource checks: this page must be fully self-contained.
    external = re.findall(r'(?:src|href)\s*=\s*["\']\s*(?:https?:)?//', html, re.I)
    external += re.findall(r'url\(\s*["\']?\s*(?:https?:)?//', html, re.I)
    check(not external, f"no external src/href/url references (found {len(external)})")
    check(re.search(r'<script[^>]+\bsrc\s*=', html, re.I) is None, "no external script src")
    check(re.search(r'<link\b', html, re.I) is None, "no link element")
    check(re.search(r'@import\b', html, re.I) is None, "no CSS @import")
    placeholders = ("__SONG_JSON__", "__SCORE_JSON__", "__STAFF_PAGES_JSON__",
                    "__SCORE_SHA256__", "__BUILD_ID__", "__PIANO_SAMPLES_JSON__",
                    "__MIDI_BASE64__", "__MIDI_FILENAME__")
    check(all(p not in html for p in placeholders), "no template placeholders left")

    required_ids = ("roll", "keys", "keysWrap", "playBtn", "restartBtn", "seek", "time", "diag", "song-data",
                    "score-data", "staff-pages", "rollView", "staffView", "jianpuView",
                    "staffHost", "jianpuHost", "jianpuHead", "staffInfo", "jianpuInfo",
                    "staffNow", "jianpuNow", "midiBtn", "midi-data", "piano-samples")
    for ident in required_ids:
        check(f'id="{ident}"' in html, f"required element id present: {ident}")
    for label in ('data-view="roll"', 'data-view="staff"', 'data-view="jianpu"'):
        check(label in html, f"view tab present: {label}")
    check(all(token not in html for token in ('data-view="verify"', 'id="verifyView"',
                                             'editSelect', 'editApply', 'editExport', 'proofreader')),
          "proofreader tab/view removed")
    check('class="legend"' not in html and "待弹音符" not in html and 'class="swatch"' not in html,
          "roll legend removed")
    check("rgba(24,120,115,.95)" in html and "(0.55 + 0.40 * (n.vel / 127))" in html,
          "roll colors distinguish black-key dark cyan and white-key light cyan")
    check("query.get('diag') === '1'" in html, "?diag=1 branch present")
    for label in ("'曲目数'", "'音数'", "'解码耗时ms'", "'外链数'",
                  "'量化音数'", "'五线谱页数'", "'简谱音数'", "'三视图音数一致'", "'编辑修订'"):
        check(label in html, f"diagnostic field present: {label}")
    check("v2 三视图 · 下落卷帘" in html, "page identifies itself as v2 三视图 · 下落卷帘")

    embedded_piano = embedded_json("piano-samples")
    if embedded_piano is not None:
        check(len(embedded_piano) == 30, f"piano sample roots = 30 ({len(embedded_piano)})")
        check(all(v.startswith("data:audio/mpeg;base64,") for v in embedded_piano.values()),
              "all piano samples are embedded MP3 data URIs")
        check(set(embedded_piano) == {str(m) for m in [21,24,27,30,33,36,39,42,45,48,51,54,57,60,63,66,69,72,75,78,81,84,87,90,93,96,99,102,105,108]},
              "piano sample roots cover A0..C8 every minor third")
        check("Salamander Grand Piano" in html, "piano sample attribution present in HTML")
        if export_log:
            check(export_log.get("pianoSampleCount") == len(embedded_piano),
                  "export log pianoSampleCount matches")

    if midi_bytes:
        check(export_log.get("midiSha256") == hashlib.sha256(midi_bytes).hexdigest(),
              "export log midiSha256 matches 44_score_export.mid")
        check(export_log.get("midiBytes") == len(midi_bytes), "export log midiBytes matches")
        check(export_log.get("midiDownloadFilename") == "One-night_clean01_score.mid",
              "export log records MIDI download filename")
        check((ROOT / "dist" / "跟弹学习页_v2.mid").read_bytes() == midi_bytes,
              "dist MIDI export equals canonical script output")
        check((ROOT / "docs" / "跟弹学习页_v2.mid").read_bytes() == midi_bytes,
              "docs MIDI export equals canonical script output")

    meta = re.search(r'<meta name="build-id" content="([0-9a-f]+)"', html)
    check(meta is not None, "build-id meta present")
    score_meta = re.search(r'<meta name="score-sha256" content="([0-9a-f]{64})"', html)
    check(score_meta is not None, "score-sha256 meta present")
    if score_meta:
        check(score_meta.group(1) == hashlib.sha256((folder / "60_score_code.json").read_bytes()).hexdigest(),
              "score-sha256 meta equals current score code hash")
    if meta and export_log:
        check(meta.group(1) == export_log.get("buildId"), "build-id matches 60_export_log.json")
    if export_log:
        check(export_log.get("htmlBytes") == args.html.stat().st_size, "htmlBytes matches export log")
        check(export_log.get("htmlSha256") == hashlib.sha256(args.html.read_bytes()).hexdigest(),
              "htmlSha256 matches export log")
        check(export_log.get("stage") == "v2 三视图 · 下落卷帘",
              "export log stage is v2 三视图 · 下落卷帘")
        check(export_log.get("scoreNoteCount") == score["noteCount"], "export log scoreNoteCount matches")
        check(export_log.get("staffPageCount") == staff["pageCount"], "export log staffPageCount matches")
        check(export_log.get("scoreDiv") == 480, "export log scoreDiv = 480")
        check(export_log.get("editRevision", 0) == score.get("editRevision", 0),
              "export log editRevision matches score code")
        check(export_log.get("scorePayloadSha256") == hashlib.sha256((folder / "60_score_code.json").read_bytes()).hexdigest(),
              "scorePayloadSha256 matches export log")

    pages_copy = ROOT / "docs" / "index.html"
    check(pages_copy.exists(), "docs/index.html (Pages copy) exists")
    if pages_copy.exists():
        check(pages_copy.read_bytes() == args.html.read_bytes(),
              "docs/index.html is byte-identical to dist HTML")

    print()
    if failures:
        print(f"RESULT: FAIL ({len(failures)} problem(s))")
        for item in failures:
            print("  - " + item)
        return 1
    print("RESULT: PASS — single-file HTML static checks OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
