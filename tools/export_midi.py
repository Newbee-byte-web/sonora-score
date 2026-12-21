#!/usr/bin/env python3
"""Export the quantized score code as a standard MIDI file.

Usage:
    .venv\\Scripts\\python.exe tools\\export_midi.py --id clean01

Reads 曲目/<id>/60_score_code.json and writes 曲目/<id>/44_score_export.mid.
The output is the same quantized score shown in the staff/jianpu views:
PPQ 480, tempo from score.bpm, the pickup time signature followed by the
main meter, and all 1513 notes (note-off before note-on at the same tick).
It is not the raw performance roll (C duration used for page playback).
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path

import mido


ROOT = Path(__file__).resolve().parents[1]


def score_events(score: dict) -> list[dict]:
    """Expand the [delta_on, pitch, duration, velocity, hand] code rows."""
    tick = 0
    events = []
    for row in score["code"]:
        tick += int(row[0])
        events.append({
            "on_tick": tick,
            "off_tick": tick + int(row[2]),
            "pitch": int(row[1]),
            "velocity": int(row[3]),
            "hand": row[4] if len(row) > 4 else "",
        })
    return events


def _midi_key(score: dict) -> str | None:
    text = (score.get("key") or "").strip()
    parts = text.split()
    if not parts:
        return None
    tonic = parts[0].replace("♯", "#").replace("♭", "b")
    mode = " ".join(parts[1:]).lower()
    if "min" in mode and not tonic.lower().endswith("m"):
        tonic += "m"
    return tonic


def build_score_midi(score: dict) -> bytes:
    """Return a deterministic Standard MIDI File for the current score."""
    ppq = int(score.get("div") or 480)
    total_ticks = int(score.get("totalTicks") or 0)
    if total_ticks <= 0:
        total_ticks = max(e["off_tick"] for e in score_events(score))
    midi = mido.MidiFile(type=1, ticks_per_beat=ppq)

    # Track 0: tempo / meter / key / title metadata.
    meta = mido.MidiTrack()
    midi.tracks.append(meta)
    meta.append(mido.MetaMessage(
        "track_name", name=f"{score.get('id', '')} - {score.get('title', 'score')} (score MIDI)",
        time=0))
    meta.append(mido.MetaMessage("set_tempo", tempo=int(round(mido.bpm2tempo(float(score["bpm"])))), time=0))
    key = _midi_key(score)
    if key:
        try:
            meta.append(mido.MetaMessage("key_signature", key=key, time=0))
        except Exception as exc:
            print(f"  [warn] key signature not written ({key!r}): {exc}")

    pickup_ticks = int(score.get("pickupTicks") or 0)
    main_num, main_den = int(score["timeSigNum"][0]), int(score["timeSigNum"][1])
    last_meta_tick = 0
    if pickup_ticks:
        pickup_num = int(score.get("pickupBeats") or 1)
        meta.append(mido.MetaMessage("time_signature", numerator=pickup_num,
                                     denominator=main_den, time=0))
        meta.append(mido.MetaMessage("time_signature", numerator=main_num,
                                     denominator=main_den, time=pickup_ticks))
        last_meta_tick = pickup_ticks
    else:
        meta.append(mido.MetaMessage("time_signature", numerator=main_num,
                                     denominator=main_den, time=0))
    meta.append(mido.MetaMessage("end_of_track", time=max(0, total_ticks - last_meta_tick)))

    # Track 1: the piano notes from 60_score_code.
    events = score_events(score)
    track = mido.MidiTrack()
    midi.tracks.append(track)
    track.append(mido.MetaMessage("track_name", name="Piano (quantized score)", time=0))
    track.append(mido.Message("program_change", program=0, channel=0, time=0))
    messages: list[tuple[int, int, str, int, int]] = []
    for e in events:
        messages.append((e["on_tick"], 1, "note_on", e["pitch"], max(1, e["velocity"])))
        messages.append((e["off_tick"], 0, "note_off", e["pitch"], 0))
    messages.sort(key=lambda x: (x[0], x[1], x[3]))
    last = 0
    for tick, _order, kind, pitch, velocity in messages:
        track.append(mido.Message(kind, note=pitch, velocity=velocity, time=tick - last))
        last = tick
    track.append(mido.MetaMessage("end_of_track", time=max(0, total_ticks - last)))

    buf = io.BytesIO()
    try:
        midi.save(file=buf)
    except UnicodeEncodeError:
        # MIDI text meta defaults to Latin-1 in mido.  Song titles with CJK
        # (or any non-Latin-1) characters must not abort the whole job: write
        # the text metadata as UTF-8, the de-facto encoding used by modern
        # players/DAWs.  Pure-ASCII/Latin-1 scores keep the exact old bytes.
        # Note: MidiFile.save() re-applies its own charset attribute, so
        # meta_charset() would not be sufficient here.
        midi.charset = "utf-8"
        buf = io.BytesIO()
        midi.save(file=buf)
    return buf.getvalue()


def main() -> int:
    parser = argparse.ArgumentParser(description="Export a score-code MIDI file.")
    parser.add_argument("--id", default="clean01")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    folder = ROOT / "曲目" / args.id
    score_path = folder / "60_score_code.json"
    if not score_path.exists():
        raise SystemExit(f"score file not found: {score_path}")
    score = json.loads(score_path.read_text(encoding="utf-8"))
    out = args.out or (folder / "44_score_export.mid")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(build_score_midi(score))
    print(f"wrote {out} ({out.stat().st_size} bytes, {len(score['code'])} notes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
