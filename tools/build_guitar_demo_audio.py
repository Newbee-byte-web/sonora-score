#!/usr/bin/env python3
"""Render the original public-safe Sonora guitar demo from CC-BY guitar samples.

The four-bar fingerpicked arpeggio below is an original composition for this
project (C–Am–F–G in standard tuning), not a copy of any commercial recording.
Only the 26 credited acoustic-guitar sample roots already shipped for playback
are used.  The output can be transcribed by the real local guitar pipeline to
create the bundled sample page.  Run from the project root.
"""

from __future__ import annotations

import argparse
import json
from fractions import Fraction
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly


ROOT = Path(__file__).resolve().parents[1]
ASSET_DIR = ROOT / "assets" / "guitar"

# Original four-bar fingerstyle arpeggio, 80 BPM in 4/4.  (beat, MIDI pitch, beats, velocity)
PHRASE = [
    # C major
    (0.0, 48, 1.8, 88), (0.5, 55, 1.4, 78), (1.0, 60, 1.3, 84), (1.5, 64, 1.3, 82),
    (2.0, 67, 1.5, 92), (2.5, 64, 1.2, 76), (3.0, 60, 1.2, 78), (3.5, 55, 1.0, 72),
    # A minor
    (4.0, 45, 1.8, 88), (4.5, 52, 1.4, 78), (5.0, 57, 1.3, 84), (5.5, 60, 1.3, 82),
    (6.0, 64, 1.5, 90), (6.5, 60, 1.2, 76), (7.0, 57, 1.2, 78), (7.5, 52, 1.0, 72),
    # F major
    (8.0, 41, 1.8, 88), (8.5, 48, 1.4, 78), (9.0, 53, 1.3, 84), (9.5, 57, 1.3, 82),
    (10.0, 60, 1.5, 92), (10.5, 57, 1.2, 76), (11.0, 53, 1.2, 78), (11.5, 48, 1.0, 72),
    # G major, ending on a ringing C-major arpeggio.
    (12.0, 43, 1.8, 88), (12.5, 50, 1.4, 78), (13.0, 55, 1.3, 84), (13.5, 59, 1.3, 82),
    (14.0, 62, 1.5, 92), (14.5, 59, 1.2, 76), (15.0, 55, 1.2, 78), (15.5, 60, 1.8, 86),
    (16.0, 64, 1.8, 88), (16.5, 67, 1.8, 90),
]


def _load_roots() -> tuple[dict[int, np.ndarray], list[int]]:
    manifest = json.loads((ASSET_DIR / "manifest.json").read_text(encoding="utf-8"))
    cache: dict[int, np.ndarray] = {}
    for sample in manifest["samples"]:
        midi = int(sample["midi"])
        data, sr = sf.read(str(ASSET_DIR / sample["file"]), dtype="float32")
        if sr != 44100:
            raise SystemExit(f"unexpected sample rate {sr}: {sample['file']}")
        cache[midi] = data.mean(axis=1).astype(np.float32) if data.ndim == 2 else data
    return cache, sorted(cache)


def _transpose(samples: np.ndarray, semitones: int) -> np.ndarray:
    """Shift by a small integer semitone count with polyphase resampling."""
    if semitones == 0:
        return samples
    ratio = 2 ** (semitones / 12.0)
    frac = Fraction(1.0 / ratio).limit_denominator(500)
    return resample_poly(samples, frac.numerator, frac.denominator).astype(np.float32)


def render(target: Path) -> Path:
    sr = 44100
    bpm = 80.0
    beat = 60.0 / bpm
    duration = 14.2
    total = int(round(duration * sr))
    mix = np.zeros(total, dtype=np.float32)
    roots, root_midis = _load_roots()
    for beat_pos, pitch, beats, velocity in PHRASE:
        root = min(root_midis, key=lambda r: abs(r - pitch))
        wave = _transpose(roots[root], pitch - root)
        # Let adjacent strings overlap briefly like a fingerpicked guitar, then
        # damp the oldest sample so the next bar stays clear for transcription.
        length = min(len(wave), int(round((beats * beat + 0.28) * sr)))
        start = int(round(beat_pos * beat * sr))
        length = min(length, total - start)
        if length <= 0:
            continue
        segment = wave[:length].copy()
        fade_in = min(int(0.004 * sr), len(segment))
        segment[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)
        fade_out = min(int(0.16 * sr), len(segment))
        segment[-fade_out:] *= np.linspace(1.0, 0.0, fade_out, dtype=np.float32)
        gain = 0.27 * (0.48 + 0.52 * (velocity / 127.0))
        mix[start:start + length] += segment * gain
    peak = float(np.max(np.abs(mix))) or 1.0
    mix = mix / peak * 0.80
    fade = min(int(0.22 * sr), total)
    mix[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
    target.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(target), mix, sr, subtype="PCM_16")
    return target


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "web" / "assets" / "sonora-guitar-demo.wav")
    args = parser.parse_args()
    target = render(args.out)
    info = sf.info(str(target))
    print(f"wrote {target} {info.frames / info.samplerate:.2f}s {info.samplerate} Hz ({len(PHRASE)} original plucks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
