# TabSampler (vendored MIT decoder)

Source: <https://github.com/Afillex/TabSampler>, upstream `main` snapshot
downloaded on 2026-12-22 (the archive's `src/tabsampler` Python files are kept
unchanged except for the local preset noted below). Upstream license is in
[`LICENSE`](LICENSE): MIT, Copyright (c) 2026 Ege Ayhan.

Sonora uses this project's playable-guitar string/fret decoder:

`tabsampler.types` → `tabsampler.fingering.candidates` / `states` / `costs`
→ `tabsampler.decode.robust.decode_best_effort` (Viterbi plus
forward-backward), wrapped by `tools/guitar_transcribe.py`.

Local change: `decoder_acoustic.yaml` is derived from upstream
`configs/decoder_clean.yaml`, with stronger mid-neck / low-region cost and a
softer move weight for the single-track Sonora probe.  Its header explains
the measured trade-off and why position posteriors are not calibrated
probabilities.  No upstream audio or dataset is included. The other package
modules are vendored as-is for import completeness and may be unused.
