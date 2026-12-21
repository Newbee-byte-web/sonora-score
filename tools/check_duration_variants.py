#!/usr/bin/env python3
"""Validate archived A/B/C data and that the official page now uses C."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "曲目" / "clean01"
ARCHIVE = ROOT / "logs" / "p5" / "duration_variants_archive"
OUT = {
    "A": ARCHIVE / "A_量化网格.html",
    "B": ARCHIVE / "B_原始时长.html",
    "C": ARCHIVE / "C_踏板延音.html",
}
MAIN_HTML = ROOT / "dist" / "跟弹学习页_v2.html"


def main() -> int:
    checks = []

    def check(ok: bool, label: str) -> None:
        checks.append(ok)
        print(("[PASS] " if ok else "[FAIL] ") + label)

    def embedded(html: str) -> dict:
        m = re.search(r'<script id="song-data" type="application/json">(.*?)</script>', html, re.S)
        if not m:
            raise AssertionError("song-data script not found")
        return json.loads(m.group(1))

    a = json.loads((FOLDER / "60_roll_quantized_A.json").read_text(encoding="utf-8"))
    b = json.loads((FOLDER / "61_roll_raw.json").read_text(encoding="utf-8"))
    c = json.loads((FOLDER / "61_roll_pedal.json").read_text(encoding="utf-8"))
    main_roll = json.loads((FOLDER / "60_roll.json").read_text(encoding="utf-8"))
    perf = json.loads((FOLDER / "20_perf_primary.json").read_text(encoding="utf-8"))
    report = json.loads((ROOT / "logs" / "p5" / "duration_variants.json").read_text(encoding="utf-8"))
    current_log = json.loads((FOLDER / "60_export_log.json").read_text(encoding="utf-8"))
    raw_notes = perf["notes"]

    for label, r in (("A", a), ("B", b), ("C", c)):
        check(r["noteCount"] == 1513 == len(r["notes"]), f"{label} has 1513 notes")
        check(r["durationMs"] == 251565, f"{label} keeps 251565 ms playback span")
    check({n["eventId"] for n in a["notes"]} == {n["eventId"] for n in b["notes"]} == {n["eventId"] for n in c["notes"]},
          "A/B/C contain the same eventIds")
    check({n["pitch"] for n in a["notes"]} == {n["pitch"] for n in b["notes"]} == {n["pitch"] for n in c["notes"]},
          "A/B/C contain the same pitches")

    b_by_id = {n["eventId"]: n for n in b["notes"]}
    c_by_id = {n["eventId"]: n for n in c["notes"]}
    raw_by_source = {i: n for i, n in enumerate(raw_notes)}
    bad_b = 0
    for n in b["notes"]:
        raw = raw_by_source[n["sourceIndex"]]
        if n["onMs"] != round(float(raw["onset_s"]) * 1000) or n["offMs"] != round(float(raw["offset_s"]) * 1000):
            bad_b += 1
    check(bad_b == 0, "B note on/off exactly follow raw Transkun seconds")
    check(all(c_by_id[i]["onMs"] == b_by_id[i]["onMs"] for i in b_by_id), "C keeps all raw onsets from B")
    check(all(c_by_id[i]["offMs"] >= b_by_id[i]["offMs"] for i in b_by_id), "C never shortens a raw note")
    check(all(n["offMs"] > n["onMs"] for n in c["notes"]), "C has positive durations")
    check(all(n["offMs"] <= 251565 for n in c["notes"]), "C endings are capped by audio span")
    check(sum(1 for i in b_by_id if c_by_id[i]["offMs"] > b_by_id[i]["offMs"]) > 1000,
          "C extends many notes under sustain pedal")

    # C should not overlap another onset of the same pitch (sounding intervals).
    by_pitch: dict[int, list[tuple[int, int]]] = {}
    for n in c["notes"]:
        by_pitch.setdefault(int(n["pitch"]), []).append((n["onMs"], n["offMs"]))
    overlaps = 0
    for rows in by_pitch.values():
        rows.sort()
        for (on_a, off_a), (on_b, _off_b) in zip(rows, rows[1:]):
            if off_a > on_b:
                overlaps += 1
    check(overlaps == 0, "C same-pitch sounding intervals do not overlap")
    check(c.get("pedalExtensionApplied") is True and b.get("pedalExtensionApplied") is False,
          "C marks pedal extension, B does not")
    check(c.get("pedalExtensionStats", {}).get("extendedClippedBySamePitchRestamp", 0) > 0,
          "C clipped sustained notes at same-pitch re-strikes")

    for label, r in (("B", b), ("C", c)):
        path = OUT[label]
        html = path.read_text(encoding="utf-8")
        emb = embedded(html)
        check(emb["notes"] == r["notes"], f"{label} HTML embeds the intended roll")
        check("时长试验 " + label in emb.get("artist", ""), f"{label} HTML shows its comparison label")
        check(emb.get("durationVariant", {}).get("label", "").startswith(label), f"{label} HTML has variant metadata")
        rid = report["variant" + label]["buildId"]
        check(f'<meta name="build-id" content="{rid}">' in html, f"{label} build-id matches report")
        check(hashlib.sha256(path.read_bytes()).hexdigest() == report["variant" + label]["htmlSha256"],
              f"{label} html hash is recorded")

    main_html = MAIN_HTML.read_bytes()
    check(main_roll == c, "canonical 60_roll.json is the C pedal roll")
    check("durationVariant" not in main_roll, "canonical roll has no trial label")
    check(embedded(main_html.decode("utf-8")) == main_roll, "official page embeds the canonical C roll")
    check(hashlib.sha256(main_html).hexdigest() == current_log["htmlSha256"],
          "official page hash matches 60_export_log")
    check((ROOT / "docs" / "index.html").read_bytes() == main_html, "docs/index is the same C page")
    check(re.search(r'<meta name="build-id" content="([0-9a-f]{12})"', main_html.decode("utf-8")).group(1)
          == current_log["buildId"], "official build-id matches 60_export_log")
    check(re.search(r'<meta name="build-id" content="([0-9a-f]{12})"', OUT["A"].read_text(encoding="utf-8")).group(1)
          == report["baseBuildId"], "report records archived A build id")
    check("时长试验" not in main_html.decode("utf-8"), "official page has no trial label")

    print(f"\nRESULT: {'PASS' if all(checks) else 'FAIL'} — {sum(checks)}/{len(checks)} checks")
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
