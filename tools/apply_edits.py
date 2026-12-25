#!/usr/bin/env python3
"""P5: apply a 50_user_edits.json diff locally, back up and rebuild.

Usage:
    .venv\\Scripts\\python.exe tools\\apply_edits.py --id clean01 --edits 50_user_edits.json
    .venv\\Scripts\\python.exe tools\\apply_edits.py --id clean01 --edits 50_user_edits.json --dry-run

The page never writes disk.  This CLI validates the JSON Patch-style diff
(baseBuildId/baseScoreSha256 + before/after), edits 60_score_code.json,
rebuilds 42/43 MIDI, 60_roll.json, MusicXML/staff SVG and the HTML.

Operations (exported by the `verify` view):
  replace: path /events/<eventId>, before/after contain onTick,pitch,durTicks,vel,hand
  remove : path /events/<eventId>, before is the removed event
  add    : path /events, after is a new event with a new eventId
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_events(score: dict) -> dict[str, dict]:
    events: dict[str, dict] = {}
    tick = 0
    ids = score.get("eventIds", [])
    if len(ids) != len(score.get("code", [])) or len(set(ids)) != len(ids):
        raise SystemExit("60_score_code.json eventIds are missing or duplicated")
    for i, row in enumerate(score["code"]):
        if len(row) != 5:
            raise SystemExit(f"code row {i} is not a 5-tuple")
        dt, pitch, dur, vel, hand = row
        tick += int(dt)
        events[ids[i]] = {"eventId": ids[i], "onTick": tick, "pitch": int(pitch),
                          "durTicks": int(dur), "vel": int(vel), "hand": hand}
    for eid, ornament in (score.get("ornaments") or {}).items():
        if eid in events and isinstance(ornament, dict) and ornament.get("kind"):
            events[eid]["ornament"] = dict(ornament)
    return events


def encode_events(events: dict[str, dict]) -> tuple[list[list], list[str]]:
    rows = sorted(events.values(), key=lambda e: (e["onTick"], e["pitch"], e["durTicks"], e["eventId"]))
    code: list[list] = []
    ids: list[str] = []
    last = 0
    for e in rows:
        if e["onTick"] < last:
            raise SystemExit("events do not sort by onTick")
        code.append([int(e["onTick"] - last), int(e["pitch"]), int(e["durTicks"]),
                     int(e["vel"]), e["hand"]])
        ids.append(e["eventId"])
        last = e["onTick"]
    return code, ids


def _check_num(v, name: str) -> int:
    if isinstance(v, bool) or not isinstance(v, int):
        raise SystemExit(f"{name} must be an integer, got {v!r}")
    return v


def validate_events(events: dict[str, dict], total_ticks: int) -> None:
    for e in events.values():
        if not (0 <= e["onTick"] < total_ticks):
            raise SystemExit(f"{e['eventId']}: onTick out of range: {e['onTick']}")
        if not (21 <= e["pitch"] <= 108):
            raise SystemExit(f"{e['eventId']}: pitch out of MIDI range: {e['pitch']}")
        is_grace = (e.get("ornament") or {}).get("kind") == "grace"
        if e["durTicks"] <= 0 or (not is_grace and e["durTicks"] < 60
                                  and not (e["durTicks"] % 60 == 0 or e["durTicks"] % 80 == 0)):
            raise SystemExit(f"{e['eventId']}: duration must be positive; measured notes use 60/80-tick grid, grace slots are exempt")
        if not is_grace and not (e["durTicks"] % 60 == 0 or e["durTicks"] % 80 == 0):
            raise SystemExit(f"{e['eventId']}: durTicks must be a positive multiple of the 60-tick binary or 80-tick triplet grid")
        if e["onTick"] + e["durTicks"] > total_ticks:
            raise SystemExit(f"{e['eventId']}: note runs past the score end")
        if not (1 <= e["vel"] <= 127):
            raise SystemExit(f"{e['eventId']}: velocity out of range: {e['vel']}")
        if e["hand"] not in ("", "L", "R"):
            raise SystemExit(f"{e['eventId']}: hand must be '', 'L' or 'R'")
    by_pitch: dict[int, list] = {}
    for e in events.values():
        by_pitch.setdefault(e["pitch"], []).append(e)
    for pitch, group in by_pitch.items():
        group.sort(key=lambda e: (e["onTick"], e["durTicks"], e["eventId"]))
        for a, b in zip(group, group[1:]):
            if b["onTick"] < a["onTick"] + a["durTicks"]:
                raise SystemExit(f"same-pitch overlap after edit: {a['eventId']} and {b['eventId']} (pitch {pitch})")


def apply_operations(events: dict[str, dict], ops: list[dict]) -> None:
    fields = ("onTick", "pitch", "durTicks", "vel", "hand")
    def field_value(value, field: str, label: str):
        if field == "hand":
            if not isinstance(value, str):
                raise SystemExit(f"{label}: hand must be a string")
            return value
        return _check_num(value, label)

    def check_before(before: dict, cur: dict, label: str) -> None:
        for f in fields:
            if field_value(before.get(f), f, f"{label}.{f}") != cur[f]:
                raise SystemExit(f"{label}.{f} does not match the current score")

    seen: set[str] = set()
    for i, op in enumerate(ops):
        if not isinstance(op, dict):
            raise SystemExit(f"operation {i} is not an object")
        kind = op.get("op")
        eid = op.get("eventId")
        if not isinstance(eid, str) or not eid:
            raise SystemExit(f"operation {i}: missing eventId")
        if eid in seen:
            raise SystemExit(f"operation {i}: eventId {eid} is changed more than once")
        seen.add(eid)
        if kind == "replace":
            if eid not in events:
                raise SystemExit(f"operation {i}: replace unknown event {eid}")
            cur = events[eid]
            before = op.get("before")
            if not isinstance(before, dict):
                raise SystemExit(f"operation {i}: replace needs before")
            check_before(before, cur, f"operation {i} {eid} before")
            after = op.get("after")
            if not isinstance(after, dict) or after.get("eventId", eid) != eid:
                raise SystemExit(f"operation {i}: replace needs after with the same eventId")
            cur.update({f: field_value(after.get(f), f, f"{eid}.after.{f}") for f in fields})
        elif kind == "remove":
            if eid not in events:
                raise SystemExit(f"operation {i}: remove unknown event {eid}")
            before = op.get("before")
            if not isinstance(before, dict):
                raise SystemExit(f"operation {i}: remove needs before")
            check_before(before, events[eid], f"operation {i} {eid} before")
            del events[eid]
        elif kind == "add":
            if eid in events:
                raise SystemExit(f"operation {i}: add uses an existing eventId {eid}")
            after = op.get("after")
            if not isinstance(after, dict) or after.get("eventId", eid) != eid:
                raise SystemExit(f"operation {i}: add needs after with same eventId")
            events[eid] = {"eventId": eid,
                           **{f: field_value(after.get(f), f, f"{eid}.after.{f}") for f in fields}}
        else:
            raise SystemExit(f"operation {i}: unsupported op {kind!r}")


def tick_to_seconds(tick: int, structure: dict) -> float:
    beats = [float(x) for x in structure["beatTimes"]]
    if beats and beats[-1] < float(structure["scoreEndS"]):
        beats.append(float(structure["scoreEndS"]))
    q = tick / 480.0
    if q <= 0:
        return beats[0]
    if q >= len(beats) - 1:
        return beats[-1]
    i = int(q)
    return beats[i] + (q - i) * (beats[i + 1] - beats[i])


def rebuild_score_derivatives(folder: Path, args_id: str) -> dict:
    """Rebuild 42/43 MIDI, 60_roll, MusicXML/staff SVG and the HTML."""
    import build_score

    score_path = folder / "60_score_code.json"
    score = json.loads(score_path.read_text(encoding="utf-8"))
    structure = json.loads((folder / "41_structure.json").read_text(encoding="utf-8"))
    old_roll = json.loads((folder / "60_roll.json").read_text(encoding="utf-8"))
    events = load_events(score)
    mids = [
        {"on_tick": e["onTick"], "off_tick": e["onTick"] + e["durTicks"],
         "pitch": e["pitch"], "velocity": e["vel"]}
        for e in sorted(events.values(), key=lambda e: (e["onTick"], e["pitch"], e["durTicks"]))
    ]
    ts = structure["timeSig"]
    key_sig = None
    try:
        key_sig = structure["key"]["tonic"].replace("-", "b") + (
            "m" if structure["key"]["mode"] == "minor" else "")
    except Exception:
        pass
    for name in ("42_score_quantized.mid", "43_score_hands.mid"):
        build_score._write_midi(folder / name, mids, structure["bpm"], ts, key_sig)

    # Rebuild the performance-timeline roll from the edited score + beat map.
    new_notes = []
    for e in sorted(events.values(), key=lambda e: (e["onTick"], e["pitch"], e["eventId"])):
        on_ms = int(round(tick_to_seconds(e["onTick"], structure) * 1000))
        off_ms = int(round(tick_to_seconds(e["onTick"] + e["durTicks"], structure) * 1000))
        note = {"onMs": on_ms, "offMs": max(off_ms, on_ms + 10),
                "pitch": e["pitch"], "vel": e["vel"], "hand": e["hand"],
                "eventId": e["eventId"]}
        if isinstance(e.get("ornament"), dict):
            note["ornament"] = dict(e["ornament"])
        new_notes.append(note)
    roll = copy.deepcopy(old_roll)
    roll["notes"] = new_notes
    roll["noteCount"] = len(new_notes)
    audio_ms = int(round(float(structure.get("audioDurationS", 0)) * 1000))
    roll["durationMs"] = max(audio_ms, max((n["offMs"] for n in new_notes), default=0))
    roll["eventIds"] = [n["eventId"] for n in new_notes]
    roll["source"] = "60_score_code.json" + (" (P5 edits applied)" if score.get("humanEdited") else "")
    (folder / "60_roll.json").write_text(
        json.dumps(roll, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Rebuild MusicXML/staff SVG and the single-file HTML with their own scripts.
    for script in ("build_staff.py", "build_page.py"):
        res = subprocess.run([sys.executable, str(TOOLS / script), "--id", args_id],
                             cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
        print(res.stdout.rstrip())
        if res.returncode != 0:
            print(res.stderr.rstrip(), file=sys.stderr)
            raise SystemExit(f"{script} failed with exit {res.returncode}")
    export = json.loads((folder / "60_export_log.json").read_text(encoding="utf-8"))
    return export


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply a 50_user_edits.json diff locally.")
    parser.add_argument("--id", default="clean01")
    parser.add_argument("--edits", type=Path, default=ROOT / "50_user_edits.json")
    parser.add_argument("--dry-run", action="store_true", help="validate and print, but write nothing")
    args = parser.parse_args()

    folder = ROOT / "曲目" / args.id
    edits_path = args.edits if args.edits.is_absolute() else ROOT / args.edits
    score_path = folder / "60_score_code.json"
    export_path = folder / "60_export_log.json"
    score = json.loads(score_path.read_text(encoding="utf-8"))
    export_log = json.loads(export_path.read_text(encoding="utf-8"))
    doc = json.loads(edits_path.read_text(encoding="utf-8"))

    if doc.get("schemaVersion") != "2.1" or doc.get("kind") != "50_user_edits":
        raise SystemExit("not a 50_user_edits.json with schemaVersion 2.1")
    if doc.get("id") and doc.get("id") != args.id:
        raise SystemExit(f"edits are for {doc.get('id')!r}, not {args.id!r}")
    if doc.get("baseBuildId") != export_log.get("buildId"):
        raise SystemExit("baseBuildId is stale; export a fresh diff from the current HTML")
    current_sha = sha256(score_path)
    if doc.get("baseScoreSha256") and doc.get("baseScoreSha256") != current_sha:
        raise SystemExit("baseScoreSha256 is stale; export a fresh diff from the current HTML")
    ops = doc.get("operations")
    if not isinstance(ops, list) or not ops:
        raise SystemExit("edits contains no operations")
    if doc.get("resultNoteCount") is not None and doc["resultNoteCount"] != doc.get("baseNoteCount", 0) + sum(
            1 if o.get("op") == "add" else (-1 if o.get("op") == "remove" else 0) for o in ops):
        raise SystemExit("resultNoteCount does not equal baseNoteCount + adds - removes")

    events_before = load_events(score)
    if doc.get("baseNoteCount") is not None and doc["baseNoteCount"] != len(events_before):
        raise SystemExit("baseNoteCount does not match current score")
    events = copy.deepcopy(events_before)
    apply_operations(events, ops)
    if doc.get("resultNoteCount") is not None and doc["resultNoteCount"] != len(events):
        raise SystemExit("operation count does not match resultNoteCount")
    total_ticks = int(score.get("totalTicks") or
                      (int(score.get("pickupTicks") or 0) +
                       (score["measureCount"] - (1 if score.get("pickupTicks") else 0)) *
                       score["timeSigNum"][0] * score["div"]))
    validate_events(events, total_ticks)

    old_revision = int(score.get("editRevision", 0))
    new_revision = old_revision + 1
    print(f"{args.id}: {len(ops)} operation(s) validated for revision {old_revision} -> {new_revision}; "
          f"notes {len(events_before)} -> {len(events)}")
    if args.dry_run:
        print("--dry-run: nothing written")
        return 0

    # 1. Back up the pre-edit generated state (do not overwrite a different backup).
    history = folder / "50_edit_history"
    backup = history / f"rev{old_revision:03d}"
    backup_names = ["60_score_code.json", "60_roll.json", "42_score_quantized.mid",
                    "43_score_hands.mid", "43_score_hands.musicxml", "60_staff_pages.json",
                    "60_export_log.json"]
    if backup.exists():
        for name in backup_names:
            if (backup / name).read_bytes() != (folder / name).read_bytes():
                raise SystemExit(f"backup folder already exists with different contents: {backup}")
    else:
        backup.mkdir(parents=True)
        for name in backup_names:
            shutil.copy2(folder / name, backup / name)
    shutil.copy2(edits_path, history / f"applied_edits_rev{new_revision:03d}.json")

    # 2. Apply to the canonical score code and write.
    code, ids = encode_events(events)
    new_score = copy.deepcopy(score)
    new_score["code"] = code
    new_score["eventIds"] = ids
    new_score["noteCount"] = len(code)
    new_score["editRevision"] = new_revision
    new_score["humanEdited"] = True
    score_path.write_text(json.dumps(new_score, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 3. Rebuild all downstream products, including the HTML.
    new_export = rebuild_score_derivatives(folder, args.id)

    # 4. Keep a local edit log + the canonical applied diff.
    log_path = folder / "50_edit_log.json"
    if log_path.exists():
        log = json.loads(log_path.read_text(encoding="utf-8"))
    else:
        log = {"schemaVersion": "2.1", "id": args.id, "applications": []}
    summary = {"replace": 0, "remove": 0, "add": 0}
    for o in ops:
        summary[o.get("op", "?")] += 1
    log["applications"].append({
        "revision": new_revision,
        "appliedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "editsFile": str(edits_path.name),
        "baseBuildId": doc.get("baseBuildId"),
        "resultBuildId": new_export.get("buildId"),
        "operations": summary,
        "noteCountBefore": len(events_before),
        "noteCountAfter": len(events),
    })
    log_path.write_text(json.dumps(log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    shutil.copy2(edits_path, folder / "50_user_edits.json")

    print(f"applied revision {new_revision}; new buildId {new_export.get('buildId')}")
    print(f"backup: {backup.relative_to(ROOT)}; log: {log_path.relative_to(ROOT)}")
    print("next: inspect the rebuilt page (staff/jianpu/roll now use the edited score)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
