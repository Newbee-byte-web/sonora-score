#!/usr/bin/env python3
"""Instrument-agnostic audio → MIDI with Spotify's Basic Pitch (ONNX).

The existing Transkun path remains the default for solo piano.  This tool is
used by the opt-in general mode after drums have been separated, and writes the
same ``20_perf_primary.mid`` contract consumed by midi_to_notes.py and the
quantizer.  Basic Pitch has no sustain-pedal output, so the general mode uses
the note durations the model predicts (empty pedal list).

Usage:
    .venv\\Scripts\\python.exe tools\\basic_pitch_transcribe.py --id <score_id>
"""

from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description="Transcribe pitched instruments with Basic Pitch ONNX.")
    parser.add_argument("--id", required=True)
    parser.add_argument("--audio", default="00_audio.wav")
    parser.add_argument("--out", default="20_perf_primary.mid")
    parser.add_argument("--onset-threshold", type=float, default=0.5)
    parser.add_argument("--frame-threshold", type=float, default=0.3)
    parser.add_argument("--minimum-note-ms", type=float, default=127.7)
    args = parser.parse_args()

    folder = ROOT / "曲目" / args.id
    audio_path = folder / args.audio
    out_path = folder / args.out
    if not audio_path.is_file():
        raise SystemExit(f"audio not found: {audio_path}")

    # basic_pitch logs harmless "TensorFlow/CoreML not installed" warnings on
    # import; ONNX Runtime is installed and is the backend we actually use.
    logging.disable(logging.WARNING)
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import predict

    started = time.monotonic()
    # The ONNX file lives inside the installed basic-pitch wheel.  Passing a
    # path keeps the contract explicit and avoids depending on TensorFlow.
    _, midi_data, note_events = predict(
        str(audio_path),
        model_or_model_path=ICASSP_2022_MODEL_PATH,
        onset_threshold=args.onset_threshold,
        frame_threshold=args.frame_threshold,
        minimum_note_length=args.minimum_note_ms,
        midi_tempo=120,
    )
    if not note_events:
        raise SystemExit("Basic Pitch 没有识别到音符。请换一段更清晰、音量更大的音乐。")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # pretty_midi writes one piano-program instrument with absolute note times
    # mapped through the 120 BPM tempo.  Its text metadata is ASCII, so it does
    # not need the Unicode fallback used for 44_score_export.mid.
    midi_data.write(str(out_path))
    pitches = [int(event[2]) for event in note_events]
    print(f"{args.id}: Basic Pitch wrote {len(note_events)} notes "
          f"(pitch {min(pitches)}-{max(pitches)}) in {time.monotonic() - started:.1f}s -> {out_path}",
          flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
