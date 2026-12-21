#!/usr/bin/env python3
"""Render the original, public-safe Sonora demo phrase from CC-BY piano samples.

The composition is an original two-voice phrase authored for this project; it
is not a copy of any commercial recording.  The rendered WAV can be passed to
``python web\\transcribe_job.py --audio ... --title "Sonora 示例练习"`` to
produce the bundled sample page.  Run from the project root.
"""

from __future__ import annotations

import argparse
import math
from fractions import Fraction
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIR = ROOT / "assets" / "piano" / "salamander"
# Original 4-bar phrase in C major, 100 BPM. beat, MIDI pitch, beats, velocity.
PHRASE = [
    (0, 64, 1, 84), (1, 67, 1, 82), (2, 72, 1.5, 92), (3.5, 67, 0.5, 74),
    (4, 65, 1, 82), (5, 69, 1, 80), (6, 74, 1.5, 92), (7.5, 69, 0.5, 74),
    (8, 64, 1, 84), (9, 67, 1, 82), (10, 71, 1.5, 92), (11.5, 67, 0.5, 74),
    (12, 60, 1, 80), (13, 64, 1, 82), (14, 67, 1, 82), (15, 72, 2, 94),
    # Bass / accompaniment.
    (0, 48, 2, 68), (2, 55, 2, 65), (4, 45, 2, 68), (6, 52, 2, 65),
    (8, 41, 2, 68), (10, 48, 2, 65), (12, 43, 2, 68), (14, 48, 2, 68),
]
ROOTS = [21, 24, 27, 30, 33, 36, 39, 42, 45, 48, 51, 54, 57, 60, 63, 66,
         69, 72, 75, 78, 81, 84, 87, 90, 93, 96, 99, 102, 105, 108]


def _load_roots() -> dict[int, np.ndarray]:
    cache = {}
    for midi in ROOTS:
        name = f"{_note_name(midi)}.mp3"
        data, sr = sf.read(str(SAMPLE_DIR / name), dtype="float32")
        if sr != 44100:
            raise SystemExit(f"unexpected sample rate {sr}: {name}")
        cache[midi] = data.mean(axis=1).astype(np.float32)
    return cache


def _note_name(midi: int) -> str:
    names = ["C", "Cs", "D", "Ds", "E", "F", "Fs", "G", "Gs", "A", "As", "B"]
    return names[midi % 12] + str(midi // 12 - 1)


def _transpose(samples: np.ndarray, semitones: int) -> np.ndarray:
    """Shift by an integer semitone count with polyphase resampling."""
    if semitones == 0:
        return samples
    ratio = 2 ** (semitones / 12.0)
    frac = Fraction(1.0 / ratio).limit_denominator(500)
    return resample_poly(samples, frac.numerator, frac.denominator).astype(np.float32)


def render(target: Path, bpm: float = 100.0, duration: float = 11.8) -> Path:
    sr = 44100
    beat = 60.0 / bpm
    total = int(round(duration * sr))
    mix = np.zeros(total, dtype=np.float32)
    roots = _load_roots()
    for beat_pos, pitch, beats, vel in PHRASE:
        root = min(ROOTS, key=lambda r: abs(r - pitch))
        wave = _transpose(roots[root], pitch - root)
        # Keep a short release after the written duration; the piano's natural
        # decay remains, but tails do not blur the next phrase forever.
        length = min(len(wave), int(round((beats * beat + 0.24) * sr)))
        start = int(round(beat_pos * beat * sr))
        if start >= total:
            continue
        length = min(length, total - start)
        segment = wave[:length].copy()
        fade_in = min(int(0.004 * sr), len(segment))
        segment[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)
        fade_out = min(int(0.09 * sr), len(segment))
        segment[-fade_out:] *= np.linspace(1.0, 0.0, fade_out, dtype=np.float32)
        gain = 0.20 * (0.45 + 0.55 * (vel / 127.0))
        end = min(start + len(segment), total)
        mix[start:end] += segment[:end - start] * gain
    peak = float(np.max(np.abs(mix))) or 1.0
    mix = mix / peak * 0.78
    # Gentle fade at the very end only.
    fade = min(int(0.15 * sr), total)
    mix[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
    target.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(target), mix, sr, subtype="PCM_16")
    return target


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "logs" / "web" / "sonora_original_demo.wav")
    args = parser.parse_args()
    target = render(args.out)
    info = sf.info(str(target))
    print(f"wrote {target} {info.frames / info.samplerate:.2f}s {info.samplerate} Hz")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
