#!/usr/bin/env python3
"""Inject roll + quantized score + staff SVG into the P3 template.

Usage:
    .venv\\Scripts\\python.exe tools\\build_page.py --id clean01

Output is deterministic for a given template + payload.  No timestamps or
random values are written into the HTML.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "60_page" / "跟弹学习页_v2.html"
OUT = ROOT / "dist" / "跟弹学习页_v2.html"
MIDI_DOWNLOAD_FILENAME = "One-night_clean01_score.mid"


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the P3 single-file HTML.")
    parser.add_argument("--id", default="clean01")
    parser.add_argument("--template", type=Path, default=TEMPLATE)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--midi-filename", default=MIDI_DOWNLOAD_FILENAME,
                        help="suggested filename for the in-page MIDI download")
    args = parser.parse_args()
    midi_download_filename = args.midi_filename or MIDI_DOWNLOAD_FILENAME

    roll_path = ROOT / "曲目" / args.id / "60_roll.json"
    score_path = ROOT / "曲目" / args.id / "60_score_code.json"
    staff_path = ROOT / "曲目" / args.id / "60_staff_pages.json"
    midi_path = ROOT / "曲目" / args.id / "44_score_export.mid"
    piano_dir = ROOT / "assets" / "piano" / "salamander"
    piano_manifest_path = piano_dir / "manifest.json"
    guitar_dir = ROOT / "assets" / "guitar"
    guitar_manifest_path = guitar_dir / "manifest.json"
    for p in (roll_path, score_path, staff_path, midi_path):
       if not p.exists():
            raise SystemExit(f"P3 payload not found: {p}")
    template = args.template.read_text(encoding="utf-8")
    roll = json.loads(roll_path.read_text(encoding="utf-8"))
    score = json.loads(score_path.read_text(encoding="utf-8"))
    staff = json.loads(staff_path.read_text(encoding="utf-8"))
    midi_bytes = midi_path.read_bytes()
    if not midi_bytes.startswith(b"MThd"):
        raise SystemExit("44_score_export.mid is not a MIDI file")
    piano_manifest = json.loads(piano_manifest_path.read_text(encoding="utf-8"))
    guitar_manifest = json.loads(guitar_manifest_path.read_text(encoding="utf-8"))

    if roll.get("noteCount") != len(roll.get("notes", [])):
        raise SystemExit("60_roll.json noteCount does not match notes length")
    if score.get("noteCount") != len(score.get("code", [])) or score.get("noteCount") != roll.get("noteCount"):
        raise SystemExit("60_score_code.json noteCount mismatch")
    if staff.get("pageCount") != len(staff.get("pages", [])):
        raise SystemExit("60_staff_pages.json pageCount mismatch")
    guitar_mode = score.get("transcriptionMode") == "guitar"
    if guitar_mode:
        if roll.get("transcriptionMode") != "guitar" or staff.get("transcriptionMode") != "guitar":
            raise SystemExit("guitar payloads disagree about transcriptionMode")
        if staff.get("clef") != "Treble8vb" or staff.get("writtenPitchOffsetSemitones") != 12:
            raise SystemExit("guitar staff is not the octave-transposing Treble8vb single staff")
        guitar = score.get("guitar") or {}
        tuning = [int(x) for x in guitar.get("tuning", [])]
        positions = {str(p["eventId"]): p for p in guitar.get("positions", [])}
        if tuning != [40, 45, 50, 55, 59, 64]:
            raise SystemExit("guitar tuning is not standard EADGBE")
        for item in roll["notes"]:
            pos = positions.get(str(item.get("eventId")))
            if pos is None:
                raise SystemExit("guitar roll note has no score string/fret position")
            s, f = int(pos.get("string", -1)), int(pos.get("fret", -1))
            if not (0 <= s < 6 and 0 <= f <= 22):
                raise SystemExit(f"illegal guitar string/fret {s}/{f} on {item.get('eventId')}")
            if int(item.get("string", -1)) != s or int(item.get("fret", -1)) != f:
                raise SystemExit("guitar roll string/fret disagrees with the quantised score")
            if int(item["pitch"]) != tuning[s] + f:
                raise SystemExit("guitar string/fret does not sound the stored pitch")
    if not guitar_mode:
        hand_counts = {"L": sum(1 for n in roll["notes"] if n.get("hand") == "L"),
                       "R": sum(1 for n in roll["notes"] if n.get("hand") == "R")}
        if roll.get("handAssignment") and sum(hand_counts.values()) != len(roll["notes"]):
            raise SystemExit("piano handAssignment is present but not every roll note has a hand")
    placeholders = ("__SONG_JSON__", "__SCORE_JSON__", "__STAFF_PAGES_JSON__",
                    "__SCORE_SHA256__", "__BUILD_ID__", "__PIANO_SAMPLES_JSON__",
                    "__MIDI_BASE64__", "__MIDI_FILENAME__")
    if any(p not in template for p in placeholders):
        raise SystemExit("template placeholders missing")

    def encode_json(obj) -> str:
        raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
        # Make JSON safe inside an HTML script element (the SVG strings include '<').
        return raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")

    payload = encode_json(roll)
    score_payload = encode_json(score)
    staff_payload = encode_json(staff)
    midi_payload = base64.b64encode(midi_bytes).decode("ascii")
    playback_dir = guitar_dir if guitar_mode else piano_dir
    playback_manifest = guitar_manifest if guitar_mode else piano_manifest
    playback_manifest_path = guitar_manifest_path if guitar_mode else piano_manifest_path
    playback_samples = {}
    for sample in playback_manifest["samples"]:
        sample_name = sample.get("file") or sample["name"]
        sample_path = playback_dir / sample_name
        raw = sample_path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != sample["sha256"]:
            raise SystemExit(f"playback sample checksum mismatch: {sample_name}")
        playback_samples[str(sample["midi"])] = (
            "data:audio/mpeg;base64," + base64.b64encode(raw).decode("ascii"))
    playback_payload = encode_json(playback_samples)
    score_sha256 = hashlib.sha256(score_path.read_bytes()).hexdigest()
    build_id = hashlib.sha256("\n".join([template, payload, score_payload, staff_payload,
                                         playback_payload, midi_payload]).encode("utf-8")).hexdigest()[:12]
    html = (template.replace("__SONG_JSON__", payload)
            .replace("__SCORE_JSON__", score_payload)
            .replace("__STAFF_PAGES_JSON__", staff_payload)
            .replace("__SCORE_SHA256__", score_sha256)
            .replace("__PIANO_SAMPLES_JSON__", playback_payload)
            .replace("__MIDI_BASE64__", midi_payload)
            .replace("__MIDI_FILENAME__", midi_download_filename)
            .replace("__BUILD_ID__", build_id))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8", newline="\n")
    midi_out = args.out.with_suffix(".mid")
    midi_out.write_bytes(midi_bytes)
    pages_copy = None
    pages_midi = None
    if args.out.resolve() == OUT.resolve():
        pages_copy = ROOT / "docs" / "index.html"
        pages_copy.parent.mkdir(parents=True, exist_ok=True)
        pages_copy.write_bytes(args.out.read_bytes())
        pages_midi = ROOT / "docs" / args.out.with_suffix(".mid").name
        pages_midi.write_bytes(midi_bytes)

    html_hash = hashlib.sha256(args.out.read_bytes()).hexdigest()
    export_log = {
        "schemaVersion": "2.1",
        "id": args.id,
        "stage": "v2 三视图 · 下落卷帘",
        "template": str(args.template.relative_to(ROOT)) if args.template.is_relative_to(ROOT) else str(args.template),
        "payload": f"曲目/{args.id}/60_roll.json",
        "scorePayload": f"曲目/{args.id}/60_score_code.json",
        "staffPayload": f"曲目/{args.id}/60_staff_pages.json",
        "midiPayload": f"曲目/{args.id}/44_score_export.mid",
        "midiSha256": hashlib.sha256(midi_bytes).hexdigest(),
        "midiBytes": len(midi_bytes),
        "midiNoteCount": score["noteCount"],
        "midiPPQ": score["div"],
        "midiDownloadFilename": midi_download_filename,
        "midiDurationMode": "performance-roll-to-ticks-v181",
        "midiDurationSource": "61_roll_pedal.json" if (ROOT / "曲目" / args.id / "61_roll_pedal.json").exists() else "60_roll.json",
        "midiFile": str(midi_out.relative_to(ROOT)) if midi_out.is_relative_to(ROOT) else str(midi_out),
        "playbackInstrument": "guitar" if guitar_mode else "piano",
        "playbackSampleLibrary": playback_manifest.get("library"),
        "playbackSampleCount": len(playback_samples),
        "playbackSampleManifestSha256": hashlib.sha256(playback_manifest_path.read_bytes()).hexdigest(),
        # Compatibility names for old piano-only readers/tests: only piano
        # pages actually embed the Salamander bank.
        "pianoSampleLibrary": piano_manifest.get("library") if not guitar_mode else None,
        "pianoSampleCount": len(playback_samples) if not guitar_mode else 0,
        "pianoSampleManifestSha256": hashlib.sha256(piano_manifest_path.read_bytes()).hexdigest() if not guitar_mode else None,
        "output": str(args.out.relative_to(ROOT)) if args.out.is_relative_to(ROOT) else str(args.out),
        "noteCount": len(roll["notes"]),
        "scoreNoteCount": score["noteCount"],
        "scoreDiv": score["div"],
        "transcriptionMode": "guitar" if guitar_mode else "piano",
        "guitarPositionCount": len(score.get("guitar", {}).get("positions", [])) if guitar_mode else 0,
        "handAssignment": roll.get("handAssignment") if not guitar_mode else None,
        "handLeftCount": sum(1 for n in roll["notes"] if n.get("hand") == "L") if not guitar_mode else 0,
        "handRightCount": sum(1 for n in roll["notes"] if n.get("hand") == "R") if not guitar_mode else 0,
        "handColorPalette": {"left": "#43e0cb", "right": "#ff7eaa"} if not guitar_mode else None,
        "quantization": {
            "version": (score.get("quantization") or {}).get("version"),
            "tripletBeatCount": int((score.get("quantization") or {}).get("tripletBeatCount") or 0),
            "tripletOnsetCount": int((score.get("quantization") or {}).get("tripletOnsetCount") or 0),
            "graceCount": int((score.get("quantization") or {}).get("graceCount") or 0),
        },
        "guitarStaffClef": staff.get("clef") if guitar_mode else None,
        "scoreDurationMs": score["durationMs"],
        "scoreSha256": score_sha256,
        "editRevision": int(score.get("editRevision", 0)),
        "bpm": score["bpm"],
        "timeSig": score["timeSig"],
        "key": score["key"],
        "staffPageCount": staff["pageCount"],
        "durationMs": roll["durationMs"],
        "htmlBytes": args.out.stat().st_size,
        "htmlSha256": html_hash,
        "pagesCopy": "docs/index.html" if pages_copy else None,
        "pagesMidiCopy": str(pages_midi.relative_to(ROOT)) if pages_midi else None,
        "buildId": build_id,
        "templateSha256": hashlib.sha256(template.encode("utf-8")).hexdigest(),
        "payloadSha256": hashlib.sha256(roll_path.read_bytes()).hexdigest(),
        "scorePayloadSha256": hashlib.sha256(score_path.read_bytes()).hexdigest(),
        "staffPayloadSha256": hashlib.sha256(staff_path.read_bytes()).hexdigest(),
    }
    log_path = ROOT / "曲目" / args.id / "60_export_log.json"
    log_path.write_text(json.dumps(export_log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"built {args.out}")
    print(f"  id={args.id} notes={len(roll['notes'])} scoreNotes={score['noteCount']} "
          f"staffPages={staff['pageCount']} div={score['div']} bytes={args.out.stat().st_size} buildId={build_id}")
    print(f"  wrote {log_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
