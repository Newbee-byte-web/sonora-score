# v1.7.0 guitar validation — real guitar timbre + SynthTab clean-guitar path

Date: 2026-12-22 (Asia/Shanghai). Local QA only; none of the GuitarSet or
controlled-mix audio is in the public package. User's own audio was unavailable.

## What feedback this responds to

1. The guitar page visible button/credit and audio treated guitar like a grand
   piano. v1.6 literally embedded Salamander piano for **both** instruments.
2. Guitar transcription still missed notes or produced wrong string/fret
   decisions. Earlier work tuned Basic Pitch thresholds/fingerings and isolation;
   it never changed the underlying pitch-only recognizer.
3. Documentation did not warn strongly enough to choose clean piano/guitar audio.

## 1. Guitar playback now uses actual acoustic-guitar samples

- Added `assets/guitar/manifest.json`: **26 MP3 roots, 2,369,934 bytes**,
  covering MIDI **E2–D6 (40–86)**, the full range of the new guitar model.
- 12 roots E2–C5 are CC-BY 3.0 `tonejs-instruments/guitar-acoustic` recordings
  (commit `622c2f1c32c8cfce4158ddc3eb26e518ddef37e5`); 14 high-register roots
  C#5–D6 are CC-BY 3.0 FluidR3_GM `acoustic_guitar_steel` rendered by
  `gleitz/midi-js-soundfonts` (commit `044fab8e1456bfafc5776e86dfd6bb8697149aef`).
  Each source and every file SHA256 is recorded; nearest-root playback shifts at
  most one semitone. This is real guitar timbre, not an oscillator or piano.
- `tools/build_page.py` chooses the **guitar** bank only for guitar payloads.
  Piano pages still embed exactly the 30 Salamander roots and still show/use
  “播放（大钢琴）”; piano behavior is unchanged. Guitar pages show
  **“▶ 播放（原声吉他）”**, credit “原声吉他音色：Tone.js guitar-acoustic /
  FluidR3_GM 真实吉他采样 · CC BY 3.0 · 试听是识别后的重新演奏，不是原曲录音”,
  and `body.dataset.audioSource = acoustic-guitar-samples`.
- Chrome acceptance in `tools/guitar_page_test.py` now waits for 26 decoded roots,
  clicks play, sees time advance, `data-piano-scheduled > 0`, and
  `data-synth-scheduled == 0` (real sample buffers, not oscillator fallback), then
  pauses cleanly. It also checks there is no “大钢琴” in the guitar button/credit.
  Final run **35/35 PASS**.
- Guitar page size with embedded samples: ~3.52 MB for the tested job. No external
  audio requests. Sample license/attribution: `assets/guitar/README.md` and
  manifest; pages credit both libraries.

## 2. Clean-guitar model: official SynthTab guitar-tab checkpoint

v1.6 used Basic Pitch to predict only pitches, then TabSampler guessed strings/frets.
SynthTab instead predicts a tablature distribution directly for six strings ×
(20 frets + silence) every frame.

- Upstream: <https://github.com/yongyizang/SynthTab> (ICASSP 2024),
  commit `6136f79d04d8627f1fec57d31cd5667db9854bbc`;
  official file `demo_embedding/pretrained_models/finetuned/GuitarSet.pt`,
  Git blob `472a0f6bec165852fc4ed65ad0d34e566ce08578`, original SHA256
  `03c9486d1481472cde8668c04411be2e4314c7e4549268d194aa587aecd1b9c2`.
  13,141,374 parameters; TabCNN with model complexity 4, frame width 9.
- Runtime cache: **`synthtab_guitarset_fp32.onnx`**, 52,567,478 B, SHA256
  `52a81db20509f4c28f3177bf7ce96034952fb3eb090e24dd0d56e98010b308ae`.
  It is a fresh FP32 ONNX export loaded via already-installed `onnxruntime`
  (CPUExecutionProvider), no pickled Python classes. Not bundled in ZIP/Git;
  engine repair adds it as `synthtab_weights` (~52.6 MB) with Range resume + SHA256.
  On the same 954 CQT windows, Torch took 2.69 s and ONNX FP32 1.39–1.46 s,
  with **100% identical frame labels** and max probability difference 2.5e−5.
  Dynamic int8 was rejected: it was slower (~11.2 s) and less exact (max diff
  ~0.19). These are local timings, not speed guarantees.
- Preprocessing matches the upstream recipe: 22.05 kHz mono, hop 512, 192-bin
  CQT/VQT gamma=0, bins_per_octave 24, dB /80 +1, centered 9-frame windows.
  Output softmax per string/fret; active class 0..19 is a fret, class 20 silence.
- **Repeated attacks:** a frame classifier cannot show a new onset when the same
  fret stays selected on following frames. We use raw Basic Pitch events only as
  onset-boundary helpers for that same already-selected pitch (helper thresholds
  onset .50/frame .30/min 40 ms/amp ≥.20; internal boundaries at least .12 s
  apart). Basic Pitch **cannot add, delete or re-pitch a note** on this path.
- Decode selected on the local six-track evaluation: per-frame prob threshold
  **.30**, at least **4 frames** (one-hop ~23.22 ms), mean frame confidence ≥.50;
  a one-frame same-fret decode hole is filled. Script records model/revision/
  weight SHA256/decode/onset-helper details in `guitar.synthtab` and report.
- This clean path runs only when the existing six-stem energy gate finds guitar
  ≥97% (or no automatic isolation was requested). Mixed gates keep the v1.6
  HTDemucs_6s + cross-stem filter + Basic Pitch + TabSampler fallback. The new
  model was tested on mixed isolated stems and was clearly worse there
  (see below), so it is not used blindly for mixed songs.

### Real GuitarSet tracks (not synthetic audio)

Evaluation: `mir_eval.transcription` onset ±50 ms, pitch ±0.5 semitone, offset
ignored; string/fret exact is one-to-one matched notes. Dataset/audio only under
ignored `logs/web/research/guitar_v170_tracks/`; not packaged.

| GuitarSet track (solo mic) | v1.6 BasicPitch P / R / F1 | **v1.7 SynthTab P / R / F1** | string/fret exact (v1.6 → v1.7) |
|---|---:|---:|---:|
| 01_Funk3-112-C#_comp | .942 / .699 / .803 | **.936 / .913 / .925** | 95.7% → **100%** |
| 02_Funk2-119-G_comp | .882 / .490 / .630 | **.928 / .849 / .887** | 36.1% → **100%** |
| 03_BN2-166-Ab_solo | .986 / .921 / .952 | **.961 / .961 / .961** | 71.4% → **98.6%** |
| 03_Funk1-97-C_solo | .900 / .857 / .878 | **.926 / .952 / .939** | 58.9% → **99.0%** |
| 04_BN2-166-Ab_solo | .846 / .917 / .880 | **.939 / .958 / .949** | 27.3% → **100%** |
| 04_Jazz3-150-C_comp | .900 / .650 / .755 | **.936 / .978 / .957** | 49.6% → **100%** |
| **average of six** | **.909 / .756 / .816** | **.938 / .935 / .936** | **56.5% → 99.6%** |

F1 +.120 absolute / +14.6% relative, recall +.179 absolute, string/fret exact
+43.1 points on this local set. All six notes: `synthtab_v170_final_metrics.json`.

**Selection caveat (important):** upstream's GuitarSet split uses
`os.listdir(annotation)` + Python `random.Random(505)`; filesystem order isn't
in the repo. We downloaded official GuitarSet annotation/audio via Zenodo
(audio_mono-mic, CC-BY), reconstructed splits under two reproducible orders
(archive order and alphabetic order), and picked the six tracks that land in the
**last two validation/test chunks under both** orderings. The exact upstream
filesystem order cannot be reproduced here. Treat these as “held-out by
reconstructed split” real-recording QA, **not a formal blind generalization
guarantee**. The old v1.6 thresholds/TabSampler were also not tuned on these
six; still use this only as local evidence, not a promise about arbitrary songs.

Original 05_Jazz1 solo probe (used since v1.5; likely inside upstream training,
so only an integration sanity check): v1.6 P/R/F1 .900/.931/.915, matched54,
exact string/fret41/54=75.9%; v1.7 **.966/.983/.974**, matched57/57,
exact **100%**, mean abs fret0. This track is *not* counted in the six-track claim.

### Mixed-music honesty: still limited by source separation

On v1.6 controlled MixA/MixB (same GuitarSet guitar + other instruments), v1.6
fallback was P/R/F1 .828/.828/.828 and .759/.707/.732. Running SynthTab directly
on those isolated guitar stems scored only .448/.672/.538 and .415/.586/.486:
bleed causes many extra tab notes even though clean-frame accuracy is high.
Therefore v1.7 selects the new model only for the clean gate and keeps the old
conservative mixed fallback. **We do not claim mixed-music accuracy is fixed.**
The user-facing recommendation is now explicit in workbench mode hints, engine
cards, transcription reports, READMEs and GitHub release notes: **use clean solo
piano or guitar, not songs dominated by vocals/other instruments**. A clean
guitar recording with vocals/drums is still a mixed input and goes to fallback.

## 3. Efficiency and end-to-end check

- ONNX FP32 model inference is roughly 2× faster than the Torch checkpoint in a
  same-input benchmark, with identical labels. We avoided int8 because it lost
  accuracy and was slower in our CPU test.
- Final workbench real upload (`GuitarSet05` 22.15 s, isolated fresh DB on port
  8879, Windows CPU): all stages **62.83 s**, guitar stage45.84 s (HTDemucs_6s
  separation32.59 s + SynthTab/BasicPitch onset helper/postprocessing ~13.25 s),
  Beat This8.28 s. Earlier Torch-state route under similar workbench conditions
  took ~113–118 s total, so the FP32 ONNX change materially helps; timings
  vary with CPU load and are not a guarantee.
- Final workbench real job: `web_20261222_163053_6616`, 59 placed notes.
  `web/workbench_section_test.py` **83/83 PASS** on8879, including real GUI
  upload->complete->report/limitations->three views->guitar samples->piano rerun.
- `tools/guitar_page_test.py` **35/35 PASS** on the rebuilt mixed probe page after
  guitar timbre and playback-scheduling assertions. On the final extracted pure
  guitar job (`web_20261222_164319_24cc`, 59 notes) it is **34/34** because that
  prediction has no open-string note, so the existing conditional open-string
  subcheck is skipped; all other cues/audio/timbre checks pass.
- Final ZIP extracted into a fresh QA-only directory with fresh DB on port8882:
  portability **30/30**, workbench **83/83** with a real pure-guitar job, guitar
  page **34/34** as above. Logs: root `release_v170_*.log` (copied from package).
- **Real one-click repair from the published Release:** in a temporary hub
  pre-filled only with the other weights, the SynthTab weight was missing and
  the manager downloaded all **52,567,478 B** in **137.4 s** (network-dependent;
  no progress guarantee), SHA256 matched `52a81db…b308ae`, and guitar became
  ready. The first single-URL live probe hit `github.com` connect timeouts; the
  shipped URL list now starts with the public release-asset API/CDN endpoint
  (`Accept: application/octet-stream`) with SHA-checked mirror/direct fallbacks.
  Test evidence: `guitar_v170_real_synthtab_repair_result.json` (author-local).
- Other engine/repair/cache UI suites updated for the new fifth weight and pass
  (see final publication log). Public ZIP extraction rerun is recorded there.

## Bottom line

The clear, measurable win is **clean guitar**: direct string/fret frame modeling
with real guitar audio. It is not a general mixed-music solution. If your own
song still transcribes poorly, try a solo/clean guitar section first; for mixed
songs keep expectations low until a stronger source-separation model is selected.
