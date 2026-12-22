# v1.6.0 mixed-music guitar validation (2026-12-22, Asia/Shanghai)

> **v1.7.0 update:** the mixed validation below is historical. v1.7 adds actual
> acoustic-guitar playback and a SynthTab clean-guitar path; mixed gates keep
> this v1.6 fallback because SynthTab was worse on separated bleed. Mixed
> accuracy is still limited: prefer clean piano/guitar recordings. See
> `GUITAR_V170_VALIDATION.md` and `guitar_v170_validation_metrics.json`.

This is the evidence for the follow-up fixes after the v1.5 feedback:
“效果不是特别清楚知道怎么弹，其次转谱准确度不高，放的音乐不是纯吉他，包含人声及其它乐器”.
It is **local QA evidence only**. GuitarSet audio/JAMS, the synthetic mixtures,
Demucs checkpoints and test jobs are not in the public ZIP or Git history.

## 1. What changed in the product

### Mixed music now uses a dedicated guitar stem + bleed removal

Every guitar-mode job first preprocesses the upload to 44.1 kHz. It then runs
**Demucs 4.1.0 HTDemucs_6s** (CPU) and obtains six stems:
`drums`, `bass`, `other`, `vocals`, **`guitar`**, `piano`.

- Model: `adefossez/HTDemucs-6s`, HF revision
  `3c5ee475be622df764938de97e4281a7b07ffa58`, checkpoint file
  `5c90dfd2.safetensors`, **54,885,744 bytes**, SHA256
  `d2a1745f0744721f6b8ca5bf469b67c651ea5ed1b52998cab033b2158609d411`.
  The checkpoint is downloaded into `torch hub/demucs_hf/` (not bundled).
  `engine_status` / `engine_repair` now check and one-click download this weight.
- Separation is averaged over **shifts=3**, overlap=0.25 with both torch and
  Python RNG pinned to seed 0. This is deterministic and was steadier than one
  draw on the mixed QA probe. The run metadata records `shifts`/`randomSeed`.
- `sourceEnergyShare` of the six stems is recorded. If **guitar share ≥ 0.97**,
  the job keeps the untouched original audio and uses the v1.5 solo thresholds
  (onset 0.70 / frame 0.40 / min 58 ms / confidence 0.55). If it is below 0.97,
  `30_guitar_isolated.wav` is transcribed with mixed thresholds
  (onset 0.60 / frame 0.50 / min 58 ms / confidence 0.55).
- `30_guitar_isolation.json` stores per-stem energy, shares, purity decision,
  thresholds, candidate counts, model revision and filter details. The report
  names the selected audio and the energy shares. Old `guitarFocus*` and
  `drum*EnergyShare` fields remain as numeric/boolean compatibility aliases only.

For a mixed source, **Basic Pitch is run on all six isolated stems**. A guitar
candidate is removed as likely bleed if another stem has a prediction with the
same MIDI pitch and onset within **0.05 s** whose confidence is at least **80% of
the guitar-stem confidence**. Rejected candidates (up to 30 in the report) and
counts are recorded; if the filter would remove more than half of the gated
guitar notes, a conservative safeguard falls back to the unfiltered guitar stem
and flags `safeguardFallback` (it did not trigger in either QA mixture).
Only the guitar stem goes to TabSampler/fingering. The other stems are not
turned into score notes.

The v1.5 HDEMUCS-`other` path is no longer used for guitar jobs. Its helper
`tools/separate_stems.py` remains only as a legacy research helper.

### “怎么弹” is now explicit at the point of playing

The guitar roll has a large gold cue above the canvas that updates with seek and
playback:

- **before the next attack**: “下一个：3弦 · 2品”;
- **during a note**: “3弦 · 2品” with “左手按住3弦（G）第2品（靠近品丝，不要压在品丝上）；右手拨响这一根弦。”;
- **open strings**: “1弦 · 空弦（0）” and “左手不用按……右手直接拨响1弦”；
- **simultaneous notes** (within 55 ms attack grouping): lists every string/fret
  with “左手同时按住…” / “右手拨响这些弦”, rather than calling sustained old
  notes a new chord;
- **then**: the next attack's string/fret (“然后：3弦 · 7品”), so a beginner
  can see what to prepare.

The bottom 6×23 fretboard still highlights the exact active string/fret. The
staff and jianpu continue to use the same string/fret data; the cue itself has
`data-mode`, `data-positions`, and the text is covered by Playwright assertions.

## 2. Accuracy on controlled mixed probes

Ground truth is the GuitarSet `05_Jazz1-130-D_solo_mic` 22.15 s solo guitar clip
(58 JAMS reference notes; local CC BY research copy). We added known non-guitar
components to that guitar target:

- **Mix A**: the GuitarSet guitar + looped original Sonora piano demo + local
  English Zira TTS speech + scaled real drum/bass stems from an earlier local
  probe. All layers are audible; six-stem guitar share was 0.6188 in the final
  job.
- **Mix B (harder)**: different TTS vocal segment and rotated piano phase,
  guitar quieter by ~2 dB and louder accompaniment. Guitar share 0.4071.

These are **constructed stress mixtures, not the user's song and not held-out
generalization benchmarks**. Metrics: `mir_eval.transcription` onset ±50 ms,
pitch ±0.5 semitone, offsets ignored; string/fret compared on one-to-one
onset+pitch matches. Numbers were produced by the real final API job for A and
the same deterministic pipeline function for B.

| Local probe | Pipeline | Notes | TP | FP | Pitch P | Pitch R | Pitch F1 |
|---|---|---:|---:|---:|---:|---:|---:|
| A | raw mixed audio, no isolation | 59 | 27 | 32 | .458 | .466 | .462 |
| A | v1.5 HDEMUCS-`other` + guitar thresholds | 73 | 37 | 36 | .507 | .638 | .565 |
| A | **v1.6 HTDemucs_6s guitar + bleed filter** | **58** | **48** | **10** | **.828** | **.828** | **.828** |
| B (harder) | v1.5 HDEMUCS-`other` + guitar thresholds | 60 | 26 | 34 | .433 | .448 | .441 |
| B (harder) | **v1.6 HTDemucs_6s guitar + bleed filter** | **54** | **41** | **13** | **.759** | **.707** | **.732** |

On Mix A the new pipeline removes about 72% of the v1.5 false positives
(36 → 10) while finding 11 more of the 58 reference guitar notes; pitch F1 is
**+0.263 absolute / +46.5% relative** versus v1.5 (0.565 → 0.828). On harder B
it is **+0.291 absolute / +66% relative** (0.441 → 0.732). This is a real
measured gain on guitar-bearing mixtures, not a promise for arbitrary songs.

The final A API job (`job_20261222_111833_8d90f8`,
`web_20261222_111833_1c44`) recorded: detected guitar-stem candidates 84 →
confidence gate 76 → cross-stem filter rejected 18 → 58 placed notes. Six-stem
shares: drums .1521, bass .0228, other .0904, vocals .1049, guitar .6188,
piano .0111. It took **48.81 s** end-to-end on this CPU (guitar stage 35.92 s,
including three shifts and predictions on six stems). This is a local timing,
not a speed guarantee.

### String/fret caution

The pitch gain does **not** make string/fret choices a gold-standard
transcription. On Mix A's matched notes the exact string+fret rate was
35/48 = **72.9%**, mean absolute fret error 1.27; the old pipeline was
28/37 = 75.7% on its different matched set. On harder B it was 30/41 = 73.2%,
mean error 1.22. These are recommended playable positions from TabSampler's
same multi-track-trained preset, not the original player's fingerings. Very
light/short notes can be missed and the 0.55 confidence gate is still a
trade-off.

### Solo path is preserved

On the original solo GuitarSet probe the auto branch detected guitar energy
share .99984 and kept raw audio. It produced 60 notes, matching pitch
P/R/F1 **.900/.931/.915** with **41/54 = 75.9%** exact string/fret and mean
absolute fret error 1.13 — identical to the shipped v1.5 solo numbers. The
classifier therefore does not downgrade the pure-guitar case just to run a
separator.

### Reproducibility / seed sweep

A single-shift seed sweep on Mix A (same probe) gave pitch F1 .780–.852 across
seeds 0–5, showing that the tiny random shift materially changes borderline
notes. With multi-shift averaging: shifts=2 seed0 F1 .824; **shifts=3 seed0
F1 .828**; shifts=4 seed3 F1 .817. Production pins **shifts=3, seed=0**. Seed0
was chosen as the neutral seed, not the top single-shift score; the selected
multi-shift result is reproducible (the final API run matched the direct probe:
P/R/F1 .828/.828/.828, 58 notes). The sweep is in
`logs/web/research/guitar_v160_probe/demucs_determinism_sweep.json` and
`demucs_multishift_sweep.json`; it is QA-only.

## 3. Implementation / acceptance evidence

- `tools/guitar_isolate.py` — pinned HTDemucs_6s loading from deterministic
  cache; `tools/guitar_transcribe.py --auto-isolate` — six-stem energy branch,
  predictions on all stems, bleed filter, TabSampler; thresholds and metadata
  in `20_perf_primary.json.guitar.isolation`; `30_guitar_isolated.wav` and
  `30_guitar_isolation.json` only for the mixed branch.
- `web/transcribe_job.py` — always requests the guitar branch with
  `--auto-isolate`, writes six-stem report metadata and accurate limitations.
  `web/bridge_server.py` API **0.9.0**, `SonoraApp/0.9`, features
  `guitar_mix_isolation` and `guitar_play_hints`.
- `web/engine_status.py` / `web/engine_repair.py` — replace the HDEMUCS guitar
  requirement with package checks for Demucs/Hugging Face Hub/safetensors and
  weight `demucs6s_weights` (54,885,744 B). Both the Hugging Face mirror and
  canonical URL are used with resume/SHA verification. A **real** temp-cache
  repair downloaded the full weight in 7.0 s, verified the SHA256, then both
  modes reported ready (`logs/web/guitar_v160_real_demucs_repair_test.log`).
  `requirements.txt`/`requirements.lock.txt` pin Demucs 4.1.0 plus its new
  dependencies. v1.5 users who already downloaded HDEMUCS need the new 52.3 MB
  HTDemucs_6s weight; the engine page offers the one-click repair.
- `60_page/跟弹学习页_v2.html` — new `#guitarCue` (shown only on guitar pages),
  current/next attack grouping, open-string and multiple-note instructions.
  CSS stacks it at ≤700px. `tools/guitar_page_test.py` now **31/31 PASS** on
  both the pure-guitar job and the final mixed API job (cue text/state/positions,
  original three views/data, 1440/390/320 no overflow).
- `web/workbench_section_test.py` — **82/82 PASS** on isolated fresh DB server
  8877 with the final deterministic pipeline and rebuilt page; it checks
  six-stem metadata, report engine/energy/purity threshold, real library and
  piano rerun. `web/engine_section_test.py` **49/49**; 
  `web/environment_check_test.py` **48/48**; `web/engine_repair_test.py`
  **23/23**; `web/transcription_report_test.py` **26/26**; other unchanged
  mode/job tests remain green.
- Rebuilt official piano page with hidden guitar cue:
  `tools/browser_smoke.py` **105/105**, `tools/practice_page_test.py`
  **84/84**; official MIDI SHA256 stays
  `0423349570533bb047433d9b1a8af539e7228bf0b61f8b698b76a2212e4c6f15`.
- Machine-readable summary: `logs/web/guitar_v160_mixed_metrics.json`.

## 4. Honest remaining limits

- We did not have the user's uploaded song; a synthetic stress mix is useful
  engineering evidence but not proof on their audio. A strong vocal/piano/EDM
  arrangement can still produce guitar false notes, and a source with no
  meaningful guitar cannot be made into a correct guitar tab by this pipeline.
- Separation and bleed filtering are statistical. The threshold/clip choices
  should be considered tuning on the same local probe, not held-out accuracy.
- This update improves **guitar pitch detection on guitar-bearing mixed songs**;
  it does not turn recommended string/fret into ground-truth fingering, does
  not add tunings/capo support, and does not change piano playback samples.
- Full-length songs with three shifts will take longer (CPU); a 15-minute file
  is allowed by the bridge but expect noticeably longer than the 22-second
  probe. Very long files need more memory for six stems.
