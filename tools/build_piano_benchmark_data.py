#!/usr/bin/env python3
"""Build the redistributable v1.9.3 piano benchmark from public-domain MIDI.

The three source MIDIs are Mutopia Project editions already shipped in
``web/assets/public-scores``.  Each has a separate ``upper`` track (reference
right hand) and ``lower`` track (reference left hand).  We synthesize clean
solo-piano audio locally with the bundled CC-BY Salamander root samples; the
gold notes/hands/tempo/meter/key come from the source MIDI, not from Sonora.

Usage: python tools/build_piano_benchmark_data.py [--out eval/piano_benchmark_v1]
This is deterministic apart from FLAC container details; note gold is exact
from MIDI ticks and the dataset is safe to distribute with this repository.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import mido
import numpy as np
import soundfile as sf

from build_public_demo_audio import ROOTS, _load_roots, _transpose


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "eval" / "piano_benchmark_v1"
SOURCES = [
    {"id": "mutopia_bwv_anh118", "midi": "web/assets/public-scores/bach-bwv-anh118.midi",
     "pdf": "web/assets/public-scores/bach-bwv-anh118.pdf", "title": "Minuet in B-flat major",
     "shortTitle": "小步舞曲 · 降B大调（BWV Anh. 118）", "composer": "J. S. Bach (Mutopia attribution)",
     "catalog": "BWV Anh. 118", "mutopiaId": 1014, "key": "B-flat major", "split": "dev"},
    {"id": "mutopia_bwv_anh120", "midi": "web/assets/public-scores/bach-bwv-anh120.midi",
     "pdf": "web/assets/public-scores/bach-bwv-anh120.pdf", "title": "Minuet in A minor",
     "shortTitle": "小步舞曲 · A小调（BWV Anh. 120）", "composer": "J. S. Bach (Mutopia attribution)",
     "catalog": "BWV Anh. 120", "mutopiaId": 1612, "key": "A minor", "split": "dev"},
    {"id": "mutopia_bwv_anh121", "midi": "web/assets/public-scores/bach-bwv-anh121.midi",
     "pdf": "web/assets/public-scores/bach-bwv-anh121.pdf", "title": "Minuet in C minor",
     "shortTitle": "小步舞曲 · C小调（BWV Anh. 121）", "composer": "J. S. Bach (Mutopia attribution)",
     "catalog": "BWV Anh. 121", "mutopiaId": 1613, "key": "C minor", "split": "test"},
]


def _hand_from_track_name(name: str) -> str:
    lowered = name.lower()
    if "upper" in lowered:
        return "R"
    if "lower" in lowered:
        return "L"
    raise ValueError(f"cannot identify hand track name: {name!r}")


def read_reference(midi_path: Path, *, key: str) -> tuple[list[dict], dict]:
    midi = mido.MidiFile(str(midi_path))
    channel_hand: dict[int, str] = {}
    for track in midi.tracks:
        names = [str(m.name) for m in track if m.type == "track_name"]
        for name in names:
            try:
                hand = _hand_from_track_name(name)
            except ValueError:
                continue
            for message in track:
                if hasattr(message, "channel"):
                    channel_hand[int(message.channel)] = hand

    tempo_us = 500000
    time_sig: tuple[int, int] | None = None
    raw_notes: list[dict] = []
    pending: dict[tuple[int, int], list[dict]] = {}
    absolute_tick = 0
    for msg in mido.merge_tracks(midi.tracks):
        absolute_tick += int(msg.time)
        seconds = mido.tick2second(absolute_tick, midi.ticks_per_beat, tempo_us)
        if msg.type == "set_tempo":
            tempo_us = int(msg.tempo)
            continue
        if msg.type == "time_signature":
            time_sig = (int(msg.numerator), int(msg.denominator))
            continue
        if msg.type == "note_on" and msg.velocity > 0:
            hand = channel_hand.get(int(msg.channel))
            if hand is None:
                raise ValueError(f"note on channel {msg.channel} has no upper/lower hand track")
            item = {"pitch": int(msg.note), "onset_s": float(seconds),
                    "velocity": int(msg.velocity), "hand": hand,
                    "_on_tick": absolute_tick, "_off_tick": None, "_off_s": None}
            raw_notes.append(item)
            pending.setdefault((int(msg.channel), int(msg.note)), []).append(item)
        elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
            queue = pending.get((int(msg.channel), int(msg.note)), [])
            if queue:
                item = queue.pop(0)
                item["_off_tick"] = absolute_tick
                item["_off_s"] = float(seconds)

    if any(queue for queue in pending.values()):
        raise ValueError("unclosed MIDI notes in benchmark MIDI")
    if not raw_notes or any(n["_off_s"] is None for n in raw_notes):
        raise ValueError("empty or malformed benchmark MIDI")
    for note in raw_notes:
        note["offset_s"] = max(float(note["_off_s"]), note["onset_s"] + 0.001)
    raw_notes.sort(key=lambda n: (n["onset_s"], n["pitch"], n["offset_s"], n["hand"]))
    if not time_sig:
        raise ValueError("benchmark MIDI has no time signature")
    if not (1 <= time_sig[1] <= 32 and time_sig[0] >= 1):
        raise ValueError("bad time signature")
    bpm = 60_000_000.0 / float(tempo_us)
    duration = float(midi.length)
    beat_s = 60.0 / bpm
    # Mutopia editions start at tick zero; keep just the complete 3/4 measures.
    beats = [round(i * beat_s, 6) for i in range(int(round(duration / beat_s)) + 1)]
    downbeats = [t for i, t in enumerate(beats) if i % time_sig[0] == 0]
    clean_notes = [{k: v for k, v in n.items() if not k.startswith("_")} for n in raw_notes]
    gold = {
        "schemaVersion": "1.0",
        "noteSource": "Mutopia Project source MIDI note_on/off and velocity",
        "handSource": "MIDI track labels: upper -> R (right), lower -> L (left); edition reference labels",
        "tempo_bpm": round(bpm, 6), "timeSignature": f"{time_sig[0]}/{time_sig[1]}",
        "meter": list(time_sig), "key": key,
        "duration_s": round(duration, 6), "beatInterval_s": round(beat_s, 6),
        "beats": beats, "downbeats": downbeats,
        "noteCount": len(clean_notes),
        "handCounts": {"L": sum(n["hand"] == "L" for n in clean_notes),
                       "R": sum(n["hand"] == "R" for n in clean_notes)},
        "notes": clean_notes,
        "license": "MIDI/music: Mutopia Project Public Domain; rendered samples: Salamander CC BY 3.0",
        "synthetic": True,
        "note": "Synthesized from the score MIDI with bundled Salamander roots. Not a human recording; edition hand labels, not original performer ground truth.",
    }
    return clean_notes, gold


def render_events(notes: list[dict], target: Path, duration_s: float) -> int:
    """Render a deterministic mono piano preview from reference events."""
    sr = 44100
    total = int(round(duration_s * sr))
    mix = np.zeros(total, dtype=np.float32)
    roots = _load_roots()
    for note in notes:
        pitch = int(note["pitch"])
        root = min(ROOTS, key=lambda r: abs(r - pitch))
        wave = _transpose(roots[root], pitch - root)
        written = float(note["offset_s"]) - float(note["onset_s"])
        length = min(len(wave), int(round((written + 0.16) * sr)))
        start = int(round(float(note["onset_s"]) * sr))
        if start >= total:
            continue
        length = min(length, total - start)
        if length <= 0:
            continue
        segment = wave[:length].copy()
        fade_in = min(int(0.004 * sr), length)
        segment[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)
        fade_out = min(int(0.09 * sr), length)
        segment[-fade_out:] *= np.linspace(1.0, 0.0, fade_out, dtype=np.float32)
        gain = 0.20 * (0.45 + 0.55 * (float(note["velocity"]) / 127.0))
        mix[start:start + length] += segment * gain
    peak = float(np.max(np.abs(mix))) or 1.0
    mix = mix / peak * 0.78
    fade = min(int(0.10 * sr), total)
    mix[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
    target.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(target), mix, sr, subtype="PCM_16", format="FLAC")
    return total


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    out = args.out.resolve()
    audio_dir = out / "audio"
    gold_dir = out / "gold"
    audio_dir.mkdir(parents=True, exist_ok=True)
    gold_dir.mkdir(parents=True, exist_ok=True)
    items = []
    for source in SOURCES:
        midi_path = ROOT / source["midi"]
        notes, gold = read_reference(midi_path, key=source["key"])
        audio_path = audio_dir / f"{source['id']}.flac"
        gold_path = gold_dir / f"{source['id']}_gold.json"
        if args.force or not audio_path.exists() or not gold_path.exists():
            render_events(notes, audio_path, float(gold["duration_s"]))
            gold_path.write_text(json.dumps(gold, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        info = sf.info(str(audio_path))
        if abs(float(info.duration) - float(gold["duration_s"])) > 0.02:
            raise SystemExit(f"rendered duration mismatch for {source['id']}: {info.duration} vs {gold['duration_s']}")
        item = dict(source)
        item.update({
            "audio": f"audio/{source['id']}.flac", "audioBytes": audio_path.stat().st_size,
            "audioSha256": sha256(audio_path), "audioDurationSeconds": round(float(info.duration), 3),
            "sampleRate": info.samplerate, "channels": info.channels,
            "gold": f"gold/{source['id']}_gold.json", "goldSha256": sha256(gold_path),
            "goldNoteCount": gold["noteCount"], "goldHandCounts": gold["handCounts"],
            "category": "synthetic_clean_piano", "license": "Public Domain (Mutopia MIDI); CC-BY 3.0 Salamander samples",
            "sourcePage": f"https://www.mutopiaproject.org/cgibin/piece-info.cgi?id={source['mutopiaId']}",
            "sourceMidiSha256": sha256(midi_path),
        })
        items.append(item)
        print(f"{source['id']}: {len(notes)} notes {gold['handCounts']} bpm={gold['tempo_bpm']} "
              f"meter={gold['timeSignature']} key={gold['key']} duration={info.duration:.2f}s "
              f"FLAC={audio_path.stat().st_size}B", flush=True)
    manifest = {
        "schemaVersion": "1.0", "name": "Sonora Piano Benchmark v1",
        "created": "2026-12-25", "kind": "redistributable_synthetic_piano",
        "purpose": "Performance note metrics + hand-label accuracy + beat/tempo/meter/key metrics on public-domain MIDI rendered with bundled CC-BY piano samples.",
        "license": "Mutopia MIDI: Public Domain; rendering samples: Salamander CC BY 3.0 (attribution retained in bundle).",
        "splits": {"dev": [i["id"] for i in items if i["split"] == "dev"],
                   "test": [i["id"] for i in items if i["split"] == "test"]},
        "splitsFrozenNote": "Dataset v1 designed 2026-12-25; tune on dev only, test is held for acceptance. All clips are synthetic clean piano, not general recordings.",
        "metrics": ["note onset P/R/F1 (50 ms, one-to-one)", "onset+offset P/R/F1",
                    "hand accuracy@onset-matched notes and per-hand P/R/F1 (gold = upper/lower edition tracks)",
                    "tempo relative error", "beat F1 (70ms)", "downbeat F1 (70ms)",
                    "time-signature exact match", "key exact match", "notation-quantized onset F1"],
        "items": items,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", out / "manifest.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
