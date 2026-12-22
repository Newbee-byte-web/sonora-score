#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Guitar-focused acoustic transcription: Basic Pitch notes -> playable string/fret tab.

The general/multi-instrument recipe used loose thresholds and let every detected
pitch become a piano note.  This path is tuned for guitar instead:

* high-precision, guitar-validated Basic Pitch thresholds
  (onset 0.70 / frame 0.40 / minimum note 58 ms) plus a minimum note confidence
  of 0.55, to reject harmonic ghosts before they become notes;
* every surviving note is placed on a six-string standard-tuning fretboard by
  TabSampler's MIT-licensed probabilistic fingering decoder.  Chosen positions
  are playable recommendations with posterior + alternatives; they are not a
  claim about which string the original player actually used.

Writes the normal 20_perf_primary.json / .mid pair consumed by the rest of the
Sonar pipeline plus a diagnostic 20_guitar_tab.json.  Strings are 0..5 from low
E2 (40) to high E4 (64); frets are 0..22.  Rhythm/meter still comes from the
separate Beat This! stage and remains an estimate.
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import sys
import time
from pathlib import Path

import pretty_midi
import soundfile as sf


ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from tabsampler.config import load_phase1_config  # noqa: E402
from tabsampler.decode.robust import decode_best_effort  # noqa: E402
from tabsampler.fingering.candidates import group_notes  # noqa: E402
from tabsampler.fingering.costs import HandSetScorer  # noqa: E402
from tabsampler.types import NoteEvent  # noqa: E402


TUNING = (40, 45, 50, 55, 59, 64)  # low E2 .. high E4, standard tuning
TUNING_NAME = "标准调弦 E2 A2 D3 G3 B3 E4"
TUNING_LABELS = ("E", "A", "D", "G", "B", "e")
MAX_FRET = 22
DECODER_CONFIG = TOOLS / "tabsampler" / "decoder_acoustic.yaml"
MODEL_LABEL = "Basic Pitch ONNX (guitar-tuned thresholds) + TabSampler fingering decoder"

# TabSampler validated these on GuitarSet validation data; confidence filtering is
# the guitar-focused extra precision gate.  Settings are recorded in the report.
DEFAULTS = {
    "onset_threshold": 0.70,
    "frame_threshold": 0.40,
    "minimum_note_ms": 58.0,
    "minimum_confidence": 0.55,
}


def _note_payload(tab_note) -> dict:
    n = tab_note.note
    pos = tab_note.position
    confidence = max(0.0, min(1.0, float(n.confidence)))
    alternatives = []
    for alt, posterior in list(tab_note.alternatives or [])[:4]:
        if int(alt.string) == int(pos.string) and int(alt.fret) == int(pos.fret):
            continue
        alternatives.append({
            "string": int(alt.string), "fret": int(alt.fret),
            "stringNumber": 6 - int(alt.string), "posterior": round(float(posterior), 5),
        })
    return {
        "pitch": int(n.pitch),
        "onset_s": round(float(n.onset), 6),
        "offset_s": round(float(n.offset), 6),
        # Basic Pitch gives a note confidence, not a measured velocity.  Keep a
        # deterministic 1..127 value for the existing roll/animation contract.
        "velocity": int(max(1, min(127, round(confidence * 127)))),
        "confidence": round(confidence, 5),
        "string": int(pos.string),
        "fret": int(pos.fret),
        "stringNumber": 6 - int(pos.string),
        "positionPosterior": round(float(tab_note.posterior), 5),
        "alternatives": alternatives,
    }


def _write_midi(notes: list[dict], path: Path, confidence_key: str = "confidence") -> None:
    midi = pretty_midi.PrettyMIDI(initial_tempo=120.0)
    inst = pretty_midi.Instrument(program=0, is_drum=False, name="Guitar")
    for n in notes:
        inst.notes.append(pretty_midi.Note(
            velocity=max(1, min(127, int(n.get("velocity") or round(float(n.get(confidence_key, 0.8)) * 127)))),
            pitch=int(n["pitch"]), start=float(n["onset_s"]), end=float(n["offset_s"]),
        ))
    midi.instruments.append(inst)
    path.parent.mkdir(parents=True, exist_ok=True)
    midi.write(str(path))


def transcribe(folder: Path, *, audio_name: str = "00_audio.wav",
               out_json: str = "20_perf_primary.json",
               out_midi: str = "20_perf_primary.mid",
               out_diag: str = "20_guitar_tab.json",
               onset_threshold: float = DEFAULTS["onset_threshold"],
               frame_threshold: float = DEFAULTS["frame_threshold"],
               minimum_note_ms: float = DEFAULTS["minimum_note_ms"],
               minimum_confidence: float = DEFAULTS["minimum_confidence"]) -> dict:
    audio_path = folder / audio_name
    if not audio_path.is_file():
        raise SystemExit(f"guitar audio not found: {audio_path}")
    logging.disable(logging.WARNING)
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import predict

    started = time.monotonic()
    _, _, raw_events = predict(
        str(audio_path), model_or_model_path=ICASSP_2022_MODEL_PATH,
        onset_threshold=float(onset_threshold), frame_threshold=float(frame_threshold),
        minimum_note_length=float(minimum_note_ms), midi_tempo=120,
    )
    detected = len(raw_events or [])
    kept = []
    for ev in raw_events or []:
        start, end, pitch, amp = float(ev[0]), float(ev[1]), int(ev[2]), float(ev[3])
        if end <= start or amp < minimum_confidence:
            continue
        if not (TUNING[0] <= pitch <= TUNING[-1] + MAX_FRET):
            continue
        kept.append(NoteEvent(start, end, pitch, max(0.0, min(1.0, amp))))
    kept.sort(key=lambda n: (n.onset, n.pitch, n.offset))
    if not kept:
        raise SystemExit("吉他模式没有识别到足够明确的音符。请换一段更清晰、以吉他为主的录音，或改用钢琴模式。")

    cfg = load_phase1_config(DECODER_CONFIG)
    groups = group_notes(kept, window_s=cfg.group_window_s)
    tab, degradation = decode_best_effort(
        groups, HandSetScorer(weights=cfg.weights), cfg.context)
    if not tab:
        raise SystemExit("检测到了音高，但无法在标准调弦的六弦内安排为可演奏的弦/品。")
    placed = [_note_payload(item) for item in tab]
    placed.sort(key=lambda n: (n["onset_s"], n["pitch"], n["offset_s"], n["string"], n["fret"]))
    for i, n in enumerate(placed):
        n["noteId"] = f"g{i:04d}"

    audio_info = sf.info(str(audio_path))
    duration_s = float(audio_info.frames) / float(audio_info.samplerate)
    elapsed = round(time.monotonic() - started, 3)
    decoder = {
        "nGroups": int(degradation.n_groups),
        "nGroupsRelaxed": int(degradation.n_groups_relaxed),
        "nGroupsDropped": int(degradation.n_groups_dropped),
        "nNotesOutOfRange": int(degradation.n_notes_out_of_range),
        "nNotesDropped": int(degradation.n_notes_dropped),
        "nNotesLost": int(degradation.n_notes_lost),
        "maxSpanUsed": int(degradation.max_span_used),
        "details": list(degradation.details),
    }
    guitar = {
        "schemaVersion": 1,
        "model": MODEL_LABEL,
        "pitchModel": "Basic Pitch ICASSP 2022 ONNX",
        "fingeringModel": "TabSampler probabilistic fingering decoder (MIT)",
        "tuning": list(TUNING),
        "tuningName": TUNING_NAME,
        "stringLabels": list(TUNING_LABELS),
        "stringOrder": "low-to-high E2,A2,D3,G3,B3,E4; UI displays high e first",
        "maxFret": MAX_FRET,
        "parameters": {
            "onsetThreshold": float(onset_threshold),
            "frameThreshold": float(frame_threshold),
            "minimumNoteMs": float(minimum_note_ms),
            "minimumConfidence": float(minimum_confidence),
        },
        "detectedNoteCount": detected,
        "confidenceKeptCount": len(kept),
        "placedNoteCount": len(placed),
        "decoder": decoder,
        "note": ("弦/品是按标准调弦和可演奏性推断的推荐按法，不是录音指法金标；"
                 "alternatives 是同一音高的其它候选按法。"),
        "positionPosteriorNote": "位置 posterior 是修改后的 Sonora 声学吉他预设下的未校准排序分数，不当作概率置信度显示。",
        "velocityNote": "velocity 由 Basic Pitch 置信度映射，用于既有卷帘动画，不是实测力度。",
    }
    payload = {
        "schemaVersion": "2.1", "id": folder.name, "title": "",
        "audio": audio_name, "sourceMidi": out_midi, "model": MODEL_LABEL,
        "device": "cpu", "runtimeSeconds": elapsed,
        "audioDurationSeconds": round(duration_s, 6),
        "pedalExtensionApplied": False, "noteCount": len(placed), "notes": placed,
        "pedal": [], "transcriptionMode": "guitar", "guitar": guitar,
    }
    meta_path = folder / "00_meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        payload["title"] = meta.get("title", "")
    (folder / out_json).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (folder / out_diag).write_text(json.dumps({
        "schemaVersion": 1, "id": folder.name, "model": MODEL_LABEL,
        "audio": audio_name, "runtimeSeconds": elapsed, "guitar": guitar,
        "rawDetectedNotes": detected, "placedNotes": placed,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _write_midi(placed, folder / out_midi)
    if not payload["title"]:
        payload["title"] = folder.name
    # Re-write the title after reading optional metadata (keeps the normal contract).
    (folder / out_json).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{folder.name}: guitar placed {len(placed)} notes "
          f"(detected {detected}, confidence kept {len(kept)}, lost {degradation.n_notes_lost}) "
          f"in {elapsed}s -> {out_json} / {out_midi}", flush=True)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="High-precision guitar note + string/fret transcription.")
    parser.add_argument("--id", required=True)
    parser.add_argument("--audio", default="00_audio.wav")
    parser.add_argument("--out-json", default="20_perf_primary.json")
    parser.add_argument("--out-midi", default="20_perf_primary.mid")
    parser.add_argument("--out-diag", default="20_guitar_tab.json")
    parser.add_argument("--onset-threshold", type=float, default=DEFAULTS["onset_threshold"])
    parser.add_argument("--frame-threshold", type=float, default=DEFAULTS["frame_threshold"])
    parser.add_argument("--minimum-note-ms", type=float, default=DEFAULTS["minimum_note_ms"])
    parser.add_argument("--minimum-confidence", type=float, default=DEFAULTS["minimum_confidence"])
    args = parser.parse_args()
    folder = ROOT / "曲目" / args.id
    transcribe(folder, audio_name=args.audio, out_json=args.out_json, out_midi=args.out_midi,
               out_diag=args.out_diag, onset_threshold=args.onset_threshold,
               frame_threshold=args.frame_threshold, minimum_note_ms=args.minimum_note_ms,
               minimum_confidence=args.minimum_confidence)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
