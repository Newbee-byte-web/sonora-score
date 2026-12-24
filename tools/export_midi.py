#!/usr/bin/env python3
"""Export the score as a standard MIDI file with performance-accurate lengths.

Usage:
    .venv\\Scripts\\python.exe tools\\export_midi.py --id clean01

Reads 曲目/<id>/60_score_code.json and (when available) 61_roll_pedal.json or
60_roll.json, then writes 曲目/<id>/44_score_export.mid.
Onsets, pitches and velocities follow the quantised score (PPQ 480, pickup
meter, score tempo).  Note lengths now come from the same raw/pedal-aware
millisecond roll used by the practice page: independent snapping of note-off
to the 32nd grid was a small but systematic duration error (v1.8.1).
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


def duration_ms_by_event(roll: dict) -> dict[str, float]:
    """Map score event ids to performed sounding durations in milliseconds."""
    return {
        str(note["eventId"]): float(note["offMs"]) - float(note["onMs"])
        for note in roll.get("notes", [])
        if note.get("eventId") is not None
    }


def duration_ms_by_score_key(roll: dict, qmap: dict) -> dict[tuple[int, int], float]:
    """Map a sorted score event (on_tick, pitch) to its performed duration.

    Roll event ids are assigned before score-row sorting, so their numeric
    order is not the same as the serialized score code order.  The quantize
    map is the authoritative bridge between those ids and on_tick/pitch.
    """
    by_id = duration_ms_by_event(roll)
    return {
        (int(e["on_tick"]), int(e["pitch"])): by_id[str(e["eventId"])]
        for e in qmap["events"]
    }


def refine_event_durations(events: list[dict], duration_ms: dict[tuple[int, int], float],
                           bpm: float, ppq: int) -> None:
    """Replace score-grid lengths with performed lengths in-place.

    The performed duration is rounded to the nearest MIDI tick.  A piano
    string cannot sound two same-pitch notes independently, so cap each end
    at the next quantized onset of that pitch (same rule as the pedal-aware
    roll).  Without this cap, tiny timing differences between the beat map
    and fixed MIDI tempo could make one pitch overlap its next occurrence.
    """
    tick_ms = 60000.0 / float(bpm) / int(ppq)
    for e in events:
        ms = duration_ms.get((e["on_tick"], e["pitch"]))
        if ms is not None and ms > 0:
            e["off_tick"] = e["on_tick"] + max(1, int(round(float(ms) / tick_ms)))
    by_pitch: dict[int, list[dict]] = {}
    for e in events:
        by_pitch.setdefault(e["pitch"], []).append(e)
    for rows in by_pitch.values():
        rows.sort(key=lambda e: (e["on_tick"], e["velocity"]))
        for current, following in zip(rows, rows[1:]):
            if following["on_tick"] > current["on_tick"] and current["off_tick"] > following["on_tick"]:
                current["off_tick"] = following["on_tick"]


def build_score_midi(score: dict, duration_ms: dict[tuple[int, int], float] | None = None) -> bytes:
    """Return a deterministic Standard MIDI File for the current score.

    ``duration_ms`` is optional so older callers can still obtain a purely
    quantised score export.  Production exports pass the raw/pedal-aware roll:
    onsets stay on the score grid while each note-off keeps its performed
    length rounded to the nearest MIDI tick.
    """
    ppq = int(score.get("div") or 480)
    total_ticks = int(score.get("totalTicks") or 0)
    if total_ticks <= 0:
        total_ticks = max(e["off_tick"] for e in score_events(score))
    events = score_events(score)
    if duration_ms is not None:
        refine_event_durations(events, duration_ms, float(score["bpm"]), ppq)
        total_ticks = max(total_ticks, max(e["off_tick"] for e in events))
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
    track = mido.MidiTrack()
    midi.tracks.append(track)
    has_hands = any(e.get("hand") in ("L", "R") for e in events)
    track.append(mido.MetaMessage(
        "track_name", time=0,
        name=("Piano (duration-refined performance lengths; right=channel1, left=channel2)" if has_hands
              else "Piano (duration-refined performance lengths)") if duration_ms is not None
        else ("Piano (quantized score; right=channel1, left=channel2)" if has_hands
              else "Piano (quantized score)")))
    channels = sorted({(1 if e.get("hand") == "L" else 0) for e in events}) if has_hands else [0]
    for channel in channels or [0]:
        track.append(mido.Message("program_change", program=0, channel=channel, time=0))
    messages: list[tuple[int, int, str, int, int, int]] = []
    for e in events:
        channel = (1 if e.get("hand") == "L" else 0) if has_hands else 0
        messages.append((e["on_tick"], 1, "note_on", e["pitch"], max(1, e["velocity"]), channel))
        messages.append((e["off_tick"], 0, "note_off", e["pitch"], 0, channel))
    messages.sort(key=lambda x: (x[0], x[1], x[3], x[5]))
    last = 0
    for tick, _order, kind, pitch, velocity, channel in messages:
        track.append(mido.Message(kind, note=pitch, velocity=velocity, channel=channel,
                                  time=tick - last))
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
    duration_map = None
    qmap_path = folder / "60_quantize_map.json"
    roll_paths = (folder / "61_roll_pedal.json", folder / "60_roll.json")
    if qmap_path.exists():
        qmap = json.loads(qmap_path.read_text(encoding="utf-8"))
        for roll_path in roll_paths:
            if roll_path.exists():
                duration_map = duration_ms_by_score_key(
                    json.loads(roll_path.read_text(encoding="utf-8")), qmap)
                missing = [(e["on_tick"], e["pitch"]) for e in score_events(score)
                           if (e["on_tick"], e["pitch"]) not in duration_map]
                if missing:
                    raise SystemExit(f"{roll_path.name} lacks durations for {len(missing)} score notes")
                break
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(build_score_midi(score, duration_map))
    print(f"wrote {out} ({out.stat().st_size} bytes, {len(score['code'])} notes, "
          f"duration={'performance-roll-v181' if duration_map is not None else 'quantized-fallback'})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
