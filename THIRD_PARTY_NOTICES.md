# Third-party notices

Sonora 的原创源代码与界面不包含下列组件的源代码；运行时通过 Python 依赖安装，或使用随仓库分发的素材。各组件仍适用其上游许可证。

## Bundled asset — Salamander Grand Piano

- **Salamander Grand Piano V2 (Yamaha C5)** samples — Author **Alexander Holm**
- License **CC BY 3.0**: <https://creativecommons.org/licenses/by/3.0/>
- Source: <https://github.com/Tonejs/audio/tree/master/salamander> (commit `869b6f8d9cddb47d966238c012041480b1ce517a`)
- Files: `assets/piano/salamander/*.mp3` (30 root samples, single velocity layer) + `manifest.json` + original upstream README

## Vendored source — TabSampler guitar fingering decoder

- **TabSampler** — Copyright (c) 2026 Ege Ayhan, **MIT License**; source: <https://github.com/Afillex/TabSampler>
- Files: `tools/tabsampler/**` (upstream `src/tabsampler` Python snapshot; full license in `tools/tabsampler/LICENSE`, provenance in `tools/tabsampler/SONORA_PROVENANCE.md`).
- Local change: `tools/tabsampler/decoder_acoustic.yaml` is a Sonora acoustic-guitar preset derived from upstream `configs/decoder_clean.yaml` (stronger mid-neck/low-region weights). The code performs probabilistic candidate scoring, Viterbi/forward-backward decoding and emits recommended string/fret alternatives. It is not an audio model; no TabSampler audio or dataset is included. Position scores are an uncalibrated ranking after our preset change.

## Bundled assets — acoustic-guitar playback samples (v1.7.0)

- **Tone.js guitar-acoustic** — repository by Nicholaus P. Brosowsky; the
  repository says its instrument samples come from various public-domain
  sources and are edited for consistency. **CC BY 3.0**:
  <https://creativecommons.org/licenses/by/3.0/>. Source:
  <https://github.com/nbrosowsky/tonejs-instruments/tree/master/samples/guitar-acoustic>
  (commit `622c2f1c32c8cfce4158ddc3eb26e518ddef37e5`).
  Files `assets/guitar/tonejs/*.mp3` (12 roots E2–C5) + provenance in
  `assets/guitar/manifest.json` / `README.md`.
- **FluidR3_GM acoustic_guitar_steel** (high register) — FluidR3_GM SoundFont
  rendered to MP3 by the MIT-licensed **gleitz/midi-js-soundfonts** project;
  the project says FluidR3_GM is released under **CC BY 3.0**:
  <https://creativecommons.org/licenses/by/3.0/>. Source:
  <https://github.com/gleitz/midi-js-soundfonts/tree/gh-pages/FluidR3_GM>
  (commit `044fab8e1456bfafc5776e86dfd6bb8697149aef`).
  Files `assets/guitar/fluidr3/*.mp3` (14 roots C#5–D6) + per-file SHA256 in
  `assets/guitar/manifest.json`.
- The playback engine is original code; it chooses the nearest root and shifts
  at most one semitone. Guitar pages use these real guitar samples instead of
  Salamander piano. The piano sample bank above is unchanged for piano pages.
- **v1.8.0 original demo audio**: `web/assets/sonora-guitar-demo.wav` is an
  original four-bar C–Am–F–G fingerpicked composition rendered only from those
  already-credited CC BY 3.0 roots by `tools/build_guitar_demo_audio.py`; it is
  not a copy of any commercial recording. Its generated practice page/MIDI uses
  the same SynthTab guitar path and the same credited guitar playback samples.

## Python packages used at runtime

Most of these are installed with `requirements.lock.txt`; the project should be used with the license files shipped in their respective distributions.

| Package | Version | License (per package metadata) | Upstream |
|---|---:|---|---|
| PyTorch / torchaudio | 2.4.1+cpu | BSD-3-Clause | <https://pytorch.org/> / <https://github.com/pytorch/audio> |
| Transkun | 2.0.1 | see upstream (model weights are not included in this repository) | <https://github.com/Yujia-Yan/Skipping-The-Frame-Level> |
| Beat This! | 1.1.0 | MIT | <https://github.com/CPJKU/beat_this> |
| Basic Pitch | 0.4.0 | see upstream (Spotify Basic Pitch; ONNX Runtime used, optional TensorFlow not installed) | <https://github.com/spotify/basic-pitch> |
| Demucs (mixed-music six-stem separation) | 4.1.0 | MIT | <https://github.com/adefossez/demucs> |
| SynthTab (clean-guitar tablature model, weights downloaded separately) | official GuitarSet-finetuned checkpoint | repository LICENSE CC BY 4.0; synthetic SynthTab dataset separately CC BY-NC 4.0 | <https://github.com/yongyizang/SynthTab> |
| Hugging Face Hub / safetensors / hf-xet | 2.8.0 / 0.8.0 / 1.8.2 | Apache-2.0 (per package metadata) | <https://huggingface.co/> / <https://github.com/huggingface/safetensors> |
| Julius / sphn (Demucs runtime audio libraries) | 0.2.8 / 0.2.1 | see package metadata/upstream | <https://github.com/adefossez/julius> / <https://github.com/kyutai-labs/sphn> |
| lameenc | 1.9.0 | LGPL-3.0-or-later (per package metadata) | <https://github.com/zhuker/lameenc> |
| ONNX Runtime | 1.32.0 | MIT | <https://onnxruntime.ai/> |
| music21 | 10.5.2 | BSD-3-Clause | <https://web.mit.edu/music21/> |
| Verovio | 6.4.1 | LGPL-3.0-only | <https://www.verovio.org/> |
| NumPy / SciPy | 2.5.5 / 1.18.1 | BSD-style | <https://numpy.org/> / <https://scipy.org/> |
| librosa / resampy | 1.0.1 / 0.4.3 | ISC | <https://librosa.org/> / <https://github.com/bmcfee/resampy> |
| scikit-learn | 1.10.0 | BSD-3-Clause | <https://scikit-learn.org/> |
| soundfile | 0.14.0 | BSD-3-Clause | <https://github.com/bastibe/python-soundfile> |
| mido / pretty_midi | 1.3.3 / 0.2.11.post0 | MIT | <https://mido.readthedocs.io/> / <https://github.com/craffel/pretty-midi> |
| mir_eval | 0.8.2 | MIT | <https://github.com/mir-evaluation/mir_eval> |
| Playwright (tests only) | 1.66.0 | Apache-2.0 | <https://playwright.dev/> |

## Models & dynamic downloads

- **SynthTab** (v1.7 clean-guitar path): source repository
  `yongyizang/SynthTab` (ICASSP 2024), revision
  `6136f79d04d8627f1fec57d31cd5667db9854bbc`, official checkpoint
  `demo_embedding/pretrained_models/finetuned/GuitarSet.pt` (Git blob
  `472a0f6bec165852fc4ed65ad0d34e566ce08578`, SHA256
  `03c9486d1481472cde8668c04411be2e4314c7e4549268d194aa587aecd1b9c2`).
  The runtime cache stores a fresh **FP32 ONNX export** (no pickled Python
  classes): `guitar_models/synthtab_guitarset_fp32.onnx`, 52,567,478 B, SHA256
  `52a81db20509f4c28f3177bf7ce96034952fb3eb090e24dd0d56e98010b308ae`, downloaded
  by the engine page's one-click repair with Range resume/SHA verification.
  **No SynthTab weights are committed to this repository.** Upstream
  repository LICENSE is CC BY 4.0; the synthetic dataset is separately CC BY-NC
  4.0, so verify upstream terms before commercial redistribution. GuitarSet
  recordings/scores used for local QA are not bundled.
- Transkun and Beat This! install via their Python packages. The v1.6 guitar mixed-music path uses **Demucs HTDemucs_6s**: its Python code comes from the MIT-licensed `demucs==4.1.0` package; the model weights are **not bundled**. The app downloads the pinned file `5c90dfd2.safetensors` (54,885,744 B, SHA256 `d2a1745f0744721f6b8ca5bf469b67c651ea5ed1b52998cab033b2158609d411`) from `adefossez/HTDemucs-6s` (revision `3c5ee475be622df764938de97e4281a7b07ffa58`), via the Hugging Face mirror or canonical host. The upstream Demucs repository is MIT; the Hugging Face model card does not declare a separate SPDX license, so check upstream terms before redistribution. **No model weights are committed to this repository.**
- The older `torchaudio` HDEMUCS code/checkpoint is no longer a guitar-mode requirement; v1.5 users upgrading do not need to delete it. A missing HTDemucs_6s weight is offered by the engine page's one-click repair (with progress, resume and SHA verifier).
- Check each model/dependency's upstream terms before commercial or public redistribution. Transkun's package metadata does not declare a license in all distributions; verify the upstream repository/model card for your use.

## Excluded material

For copyright and privacy, this public repository excludes the locally supplied One night source recording, user-uploaded audio, generated One night transcriptions/pages, logs, SQLite accounts and `.venv`. Those files remain on the author's machine only.
