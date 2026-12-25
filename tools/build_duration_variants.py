#!/usr/bin/env python3
"""Re-create the archived A/B/C note-duration comparison for clean01.

The user chose C; the official dist page now uses C in 60_roll.json.  This
script is kept as the experiment record only: it reads the saved A quantized
roll and archived A page, and rebuilds B/C payloads and archived HTML copies.
It never modifies dist/, docs/index.html or 60_roll.json.
"""

from __future__ import annotations

import bisect
import copy
import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "曲目" / "clean01"
ARCHIVE = ROOT / "logs" / "p5" / "duration_variants_archive"
BASE_HTML = ARCHIVE / "A_量化网格.html"
OUT_B = ARCHIVE / "B_原始时长.html"
OUT_C = ARCHIVE / "C_踏板延音.html"
BASE_ROLL = FOLDER / "60_roll_quantized_A.json"
RAW_ROLL = FOLDER / "61_roll_raw.json"
PEDAL_ROLL = FOLDER / "61_roll_pedal.json"
REPORT = ROOT / "logs" / "p5" / "duration_variants.json"


def encode_json(obj) -> str:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def build_raw_roll(base_roll: dict, perf: dict, qmap: dict) -> dict:
    """Use the unquantized performance note durations, keep score-derived labels."""
    raw_notes = perf["notes"]
    by_source = {int(e["sourceIndex"]): e for e in qmap["events"]}
    guitar_mode = perf.get("transcriptionMode") == "guitar"
    if guitar_mode:
        # Guitar quantization intentionally drops the lower-confidence note when
        # two re-plucked same-pitch notes collapse to the same onset grid cell.
        # The roll must contain only the score's kept notes; a dropped raw note
        # has no eventId/string/fret and cannot be represented as a score note.
        if (not by_source or any(src < 0 or src >= len(raw_notes) for src in by_source)
                or len(by_source) != len(qmap.get("events", []))):
            raise SystemExit("guitar quantize map sourceIndex values are not unique valid note indices")
    elif sorted(by_source) != list(range(len(raw_notes))):
        raise SystemExit("quantize map sourceIndex is not a 0..N-1 permutation")
    out = copy.deepcopy(base_roll)
    notes = []
    for src in sorted(by_source):
        n = raw_notes[src]
        e = by_source[src]
        on_ms = int(round(float(n["onset_s"]) * 1000))
        off_ms = int(round(float(n["offset_s"]) * 1000))
        if off_ms <= on_ms:
            raise SystemExit(f"non-positive raw note duration at source row {src}")
        item = {
            "onMs": on_ms,
            "offMs": off_ms,
            "pitch": int(n["pitch"]),
            "vel": int(round(float(n["velocity"]))),
            "hand": e.get("hand") or "",
            "eventId": e["eventId"],
            "sourceIndex": src,
        }
        if isinstance(e.get("ornament"), dict) and e["ornament"].get("kind"):
            item["ornament"] = dict(e["ornament"])
        if isinstance(e.get("string"), int) and isinstance(e.get("fret"), int):
            item.update({
                "string": int(e["string"]), "fret": int(e["fret"]),
                "stringNumber": 6 - int(e["string"]),
                "positionPosterior": float(e.get("positionPosterior") or 0.0),
                "confidence": float(e.get("confidence") or 0.0),
                "alternatives": e.get("alternatives") or [],
            })
        notes.append(item)
    notes.sort(key=lambda n: (n["onMs"], n["pitch"], n["offMs"], n["eventId"]))
    out["notes"] = notes
    out["eventIds"] = [n["eventId"] for n in notes]
    out["noteCount"] = len(notes)
    out["source"] = "20_perf_primary.json raw onset_s/offset_s (no score quantization)"
    out["durationMode"] = "raw"
    out["pedalExtensionApplied"] = False
    if out.get("transcriptionMode") == "guitar":
        out["source"] = "20_perf_primary.json raw guitar onset_s/offset_s with inferred string/fret"
        out["durationMode"] = "guitar-raw"
    return out


def pedal_aware_offsets(perf: dict) -> tuple[list[float], dict]:
    """Return one sounding end (seconds) per raw note.

    A note that is still under the sustain pedal at its key-up continues until
    the pedal comes up.  A same-pitch re-strike ends the previous sounding
    interval at the next onset (a piano string cannot keep two same-pitch
    notes sounding independently).  Pedal intervals are merged first.
    """
    raw_notes = perf["notes"]
    merged: list[list[float]] = []
    for a, b in sorted((float(a), float(b)) for a, b in perf.get("pedal", [])):
        if b <= a:
            continue
        if merged and a <= merged[-1][1]:
            if b > merged[-1][1]:
                merged[-1][1] = b
        else:
            merged.append([a, b])
    starts = [a for a, _b in merged]

    by_pitch: dict[int, list[tuple[float, int]]] = {}
    for i, n in enumerate(raw_notes):
        by_pitch.setdefault(int(n["pitch"]), []).append((float(n["onset_s"]), i))
    next_onset: dict[int, float] = {}
    for rows in by_pitch.values():
        rows.sort()
        for (on_a, i_a), (on_b, _i_b) in zip(rows, rows[1:]):
            next_onset[i_a] = on_b

    ends: list[float] = []
    extended = clipped = 0
    for i, n in enumerate(raw_notes):
        on = float(n["onset_s"])
        off = float(n["offset_s"])
        end = off
        k = bisect.bisect_right(starts, off) - 1
        if k >= 0 and starts[k] <= off < merged[k][1]:
            end = merged[k][1]
        nxt = next_onset.get(i)
        if nxt is not None and nxt < end:
            end = nxt
            clipped += 1
        if end > off + 1e-9:
            extended += 1
        if end <= on:
            raise SystemExit(f"pedal-aware ending is not after onset at source row {i}")
        ends.append(end)
    stats = {
        "pedalIntervalsRaw": len(perf.get("pedal", [])),
        "pedalIntervalsMerged": len(merged),
        "notesExtended": extended,
        "extendedClippedBySamePitchRestamp": clipped,
    }
    return ends, stats


def build_pedal_roll(raw_roll: dict, perf: dict) -> tuple[dict, dict]:
    out = copy.deepcopy(raw_roll)
    ends, stats = pedal_aware_offsets(perf)
    for note in out["notes"]:
        note["offMs"] = int(round(ends[note["sourceIndex"]] * 1000))
    out["source"] = "20_perf_primary.json raw onsets + note-off extended by CC64 pedal intervals"
    out["durationMode"] = "raw+pedal"
    out["pedalExtensionApplied"] = True
    out["pedalExtensionStats"] = stats
    return out, stats


def inject_song_html(base_html: str, roll: dict, label: str, hint: str) -> tuple[str, str]:
    obj = copy.deepcopy(roll)
    base_artist = obj.get("artist") or ""
    obj["artist"] = (base_artist + " · 时长试验 " + label) if base_artist else "时长试验 " + label
    obj["durationVariant"] = {"label": label, "hint": hint}
    payload = encode_json(obj)
    song_re = re.compile(r'(<script id="song-data" type="application/json">)(.*?)(</script>)', re.S)
    html, n = song_re.subn(lambda m: m.group(1) + payload + m.group(3), base_html, count=1)
    if n != 1:
        raise SystemExit("could not replace song-data script")
    build_id = hashlib.sha256((base_html + payload).encode("utf-8")).hexdigest()[:12]
    html, n = re.subn(r'(<meta name="build-id" content=")[0-9a-f]{12}(")',
                      lambda m: m.group(1) + build_id + m.group(2), html, count=1)
    if n != 1:
        raise SystemExit("could not replace build-id meta")
    return html, build_id


def main() -> int:
    perf = json.loads((FOLDER / "20_perf_primary.json").read_text(encoding="utf-8"))
    qmap = json.loads((FOLDER / "60_quantize_map.json").read_text(encoding="utf-8"))
    base_roll = json.loads(BASE_ROLL.read_text(encoding="utf-8"))
    base_html = BASE_HTML.read_text(encoding="utf-8")

    raw_roll = build_raw_roll(base_roll, perf, qmap)
    pedal_roll, pedal_stats = build_pedal_roll(raw_roll, perf)
    RAW_ROLL.write_text(json.dumps(raw_roll, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    PEDAL_ROLL.write_text(json.dumps(pedal_roll, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")

    html_b, id_b = inject_song_html(
        base_html, raw_roll, "B 原始时长", "Transkun 原始 onset/offset；卷帘不再吸附 1/32 网格")
    html_c, id_c = inject_song_html(
        base_html, pedal_roll, "C 原始时长 + 踏板", "B 的基础上，把踏板仍踩着的音延长到抬踏板/同音重新起奏")
    OUT_B.write_text(html_b, encoding="utf-8", newline="\n")
    OUT_C.write_text(html_c, encoding="utf-8", newline="\n")

    # Differences are measured against the A (quantized) roll for the report only.
    a_by_id = {n["eventId"]: n for n in base_roll["notes"]}
    on_diff = [abs(n["onMs"] - a_by_id[n["eventId"]]["onMs"]) for n in raw_roll["notes"]]
    off_diff = [abs(n["offMs"] - a_by_id[n["eventId"]]["offMs"]) for n in raw_roll["notes"]]
    ext_ms = [p["offMs"] - r["offMs"] for p, r in zip(pedal_roll["notes"], raw_roll["notes"])]
    report = {
        "noteCount": len(raw_roll["notes"]),
        "baseBuildId": re.search(r'<meta name="build-id" content="([0-9a-f]{12})"', base_html).group(1),
        "variantB": {"buildId": id_b, "manifest": str(RAW_ROLL.relative_to(ROOT)), "html": str(OUT_B.relative_to(ROOT)),
                     "htmlBytes": OUT_B.stat().st_size,
                     "htmlSha256": hashlib.sha256(OUT_B.read_bytes()).hexdigest()},
        "variantC": {"buildId": id_c, "manifest": str(PEDAL_ROLL.relative_to(ROOT)), "html": str(OUT_C.relative_to(ROOT)),
                     "htmlBytes": OUT_C.stat().st_size,
                     "htmlSha256": hashlib.sha256(OUT_C.read_bytes()).hexdigest()},
        "stats": {
            "rawVsQuantOnsetAbsMsMean": round(sum(on_diff) / len(on_diff), 2),
            "rawVsQuantOffsetAbsMsMean": round(sum(off_diff) / len(off_diff), 2),
            "rawVsQuantOffsetAbsMsMax": max(off_diff),
            "pedalExtendedNotesAfterMsRounding": sum(1 for x in ext_ms if x > 0),
            "pedalExtraMsMean": round(sum(x for x in ext_ms if x > 0) / max(1, sum(1 for x in ext_ms if x > 0)), 2),
            "pedalExtraMsMedian": sorted(x for x in ext_ms if x > 0)[sum(1 for x in ext_ms if x > 0) // 2],
            "pedalExtraMsMax": max(ext_ms),
            **pedal_stats,
        },
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"B {OUT_B.name} buildId={id_b}")
    print(f"C {OUT_C.name} buildId={id_c}")
    print(json.dumps(report["stats"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
