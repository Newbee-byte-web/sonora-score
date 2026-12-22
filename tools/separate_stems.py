#!/usr/bin/env python3
"""Legacy/research-only HDEMUCS stem helper (not used by v1.6 guitar jobs).

The default harmonic output is ``bass + other + vocals``.  v1.5 guitar jobs
used the ``other`` stem; v1.6 guitar jobs instead call ``guitar_isolate.py``
with Demucs HTDemucs_6s and a dedicated guitar stem.  This file remains for
old-baseline reproduction and manual research only.

Reads  曲目/<id>/00_audio.wav (44.1 kHz WAV made by preprocess.py)
Writes 曲目/<id>/30_general_mix.wav and 30_general_mix.json (default); with
       --guitar-out also writes the old HDEMUCS other-stem WAV (baseline only).

The 319 MB HDEMUCS checkpoint is provided by the installed torchaudio package
and is fetched into its normal cache on first use.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
import torchaudio


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_RATE = 44100
SOURCES = ("drums", "bass", "other", "vocals")
HARMONIC_SOURCES = ("bass", "other", "vocals")


def _chunk_spans(total: int, segment: int, overlap: int) -> list[tuple[int, int]]:
    if total <= segment:
        return [(0, total)]
    spans = []
    start = 0
    while start < total:
        end = min(start + segment, total)
        spans.append((start, end))
        if end >= total:
            break
        start = end - overlap
    return spans


def _fade_window(length: int, fade: int, has_prev: bool, has_next: bool) -> torch.Tensor:
    """Cosine fades only on the signal boundary; interior overlap is flat."""
    window = torch.ones(length, dtype=torch.float32)
    k = min(fade, length // 2)
    if k <= 0:
        return window
    ramp = 0.5 - 0.5 * torch.cos(torch.linspace(0.0, math.pi, k, dtype=torch.float32))
    if has_prev:
        window[:k] = ramp
    if has_next:
        window[-k:] = torch.flip(ramp, dims=(0,))
    return window


def separate(audio_path: Path, out_path: Path, stats_path: Path,
              guitar_out_path: Path | None = None,
              segment_seconds: float = 30.0, overlap_seconds: float = 3.0) -> dict:
    if not audio_path.is_file():
        raise SystemExit(f"audio not found: {audio_path}")
    if segment_seconds <= 0 or overlap_seconds < 0 or overlap_seconds >= segment_seconds:
        raise SystemExit("segment must be > 0 and 0 <= overlap < segment")
    started = time.monotonic()
    waveform, sample_rate = torchaudio.load(str(audio_path))
    if sample_rate != SAMPLE_RATE:
        waveform = torchaudio.functional.resample(waveform, sample_rate, SAMPLE_RATE)
    if waveform.shape[0] == 1:
        waveform = waveform.repeat(2, 1)
    waveform = waveform[:2].float()
    total = int(waveform.shape[-1])
    segment = int(round(segment_seconds * SAMPLE_RATE))
    overlap = int(round(overlap_seconds * SAMPLE_RATE))
    spans = _chunk_spans(total, segment, overlap)
    print(f"[separate] {audio_path.name}: {total / SAMPLE_RATE:.1f}s, "
          f"{len(spans)} chunk(s), segment={segment_seconds:.0f}s overlap={overlap_seconds:.0f}s",
          flush=True)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    bundle = torchaudio.pipelines.HDEMUCS_HIGH_MUSDB_PLUS
    model = bundle.get_model().to(device).eval()
    sources = list(getattr(model, "sources", SOURCES))
    if sources != list(SOURCES):
        raise SystemExit(f"unexpected HDEMUCS sources order: {sources}")

    harmonic = torch.zeros((2, total), dtype=torch.float32)
    guitar_focus = torch.zeros((2, total), dtype=torch.float32) if guitar_out_path else None
    weight_sum = torch.zeros(total, dtype=torch.float32)
    source_energy = {name: 0.0 for name in SOURCES}
    for index, (start, end) in enumerate(spans, 1):
        length = end - start
        chunk = waveform[:, start:end].unsqueeze(0).to(device)
        with torch.inference_mode():
            separated = model(chunk)[0].detach().float().cpu()
        window = _fade_window(length, overlap, start > 0, end < total)
        # The four estimated stems reconstruct the mixture.  Keep only the
        # pitched instruments (drop drums), then overlap-add back to full length.
        harmonic[:, start:end] += sum(separated[sources.index(name)] for name in HARMONIC_SOURCES) * window
        if guitar_focus is not None:
            guitar_focus[:, start:end] += separated[sources.index("other")] * window
        weight_sum[start:end] += window
        for source_index, name in enumerate(SOURCES):
            source_energy[name] += float((separated[source_index].square() * window).sum())
        print(f"[separate] chunk {index}/{len(spans)} "
              f"{start / SAMPLE_RATE:.1f}-{end / SAMPLE_RATE:.1f}s "
              f"({time.monotonic() - started:.1f}s elapsed)", flush=True)
        del separated, chunk

    harmonic /= weight_sum.clamp_min(1e-6)
    mix_np = np.asarray(harmonic.numpy().T, dtype=np.float32)
    peak = float(np.max(np.abs(mix_np))) if mix_np.size else 0.0
    if peak > 1.0:
        mix_np = np.clip(mix_np, -1.0, 1.0)
    sf.write(str(out_path), mix_np, SAMPLE_RATE, subtype="PCM_16")

    if guitar_focus is not None:
        focus_np = np.asarray((guitar_focus / weight_sum.clamp_min(1e-6)).numpy().T, dtype=np.float32)
        focus_peak = float(np.max(np.abs(focus_np))) if focus_np.size else 0.0
        if focus_peak > 1.0:
            focus_np = np.clip(focus_np, -1.0, 1.0)
        sf.write(str(guitar_out_path), focus_np, SAMPLE_RATE, subtype="PCM_16")

    energy_total = sum(source_energy.values()) or 1.0
    stats = {
        "schemaVersion": "1.0",
        "source": audio_path.name,
        "output": out_path.name,
        "model": "torchaudio HDEMUCS_HIGH_MUSDB_PLUS (hdemucs_high_trained.pt)",
        "device": str(device),
        "sampleRate": SAMPLE_RATE,
        "channels": 2,
        "frames": total,
        "durationSeconds": round(total / SAMPLE_RATE, 6),
        "segmentSeconds": segment_seconds,
        "overlapSeconds": overlap_seconds,
        "harmonicSources": list(HARMONIC_SOURCES),
        "droppedSources": ["drums"],
        "sourceEnergyShare": {name: round(source_energy[name] / energy_total, 6) for name in SOURCES},
        "sourceEnergy": {name: round(source_energy[name], 6) for name in SOURCES},
        "outputPeak": round(peak, 6),
        "runtimeSeconds": round(time.monotonic() - started, 2),
    }
    if guitar_focus is not None:
        stats["guitarFocus"] = {
            "output": guitar_out_path.name,
            "source": "other",
            "peak": round(focus_peak, 6),
        }
    stats_path.write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[separate] wrote {out_path.name} ({out_path.stat().st_size} bytes); "
          f"energy share {stats['sourceEnergyShare']}", flush=True)
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Remove drums from an audio file for general transcription.")
    parser.add_argument("--id", required=True)
    parser.add_argument("--audio", default="00_audio.wav")
    parser.add_argument("--out", default="30_general_mix.wav")
    parser.add_argument("--stats", default="30_general_mix.json")
    parser.add_argument("--guitar-out", default=None,
    help="Legacy baseline only: optional path for the old HDEMUCS other stem (v1.6 guitar jobs use guitar_isolate.py).")
    parser.add_argument("--segment-seconds", type=float, default=30.0)
    parser.add_argument("--overlap-seconds", type=float, default=3.0)
    args = parser.parse_args()
    folder = ROOT / "曲目" / args.id
    separate(folder / args.audio, folder / args.out, folder / args.stats,
             guitar_out_path=(folder / args.guitar_out) if args.guitar_out else None,
             segment_seconds=args.segment_seconds, overlap_seconds=args.overlap_seconds)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
