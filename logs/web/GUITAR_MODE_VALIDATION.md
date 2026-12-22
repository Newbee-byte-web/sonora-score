# v1.5.0 guitar-mode validation (2026-12-22, Asia/Shanghai)

> **v1.6.0 follow-up:** the mixed-music route described below (HDEMUCS `other`)
> was replaced after user feedback by HTDemucs_6s guitar-stem isolation with
> cross-stem bleed filtering. See
> [`GUITAR_MIXED_VALIDATION.md`](GUITAR_MIXED_VALIDATION.md) for the new
> measured mixed-music results and the new “现在怎么弹” cue. The solo metrics in
> this file are still valid because the v1.6 auto branch preserves raw audio
> for guitar energy share ≥97%; the HDEMUCS-`other` mixed baseline is retained
> here only as historical evidence.

## What changed

- The workbench's `general` (“多乐器 / 混合音乐”) choice is replaced by **`guitar`**
  (“转吉他谱”). The piano mode and its Transkun path are unchanged; an old
  saved report with `mode:"general"` remains readable, but `general` is no longer
  accepted as a new job mode.
- Audio: a solo/guitar-dominant recording (HDEMUCS energy rule: drums < 0.005
  and other >= 0.98) keeps the untouched `00_audio.wav`. Other recordings use
  only HDEMUCS's `other` stem `30_guitar_focus.wav`, not the old bass+other+vocals
  harmonic mix. No audio leaves the machine.
- Pitch: Basic Pitch ONNX with onset 0.70, frame 0.40, minimum note 58 ms and a
  0.55 note-confidence gate. This is deliberately precision-oriented: light or
  very short notes can be missed.
- Fingering: TabSampler's MIT acoustic-guitar Viterbi/forward-backward decoder
  (vendored in `tools/tabsampler`). Standard low-E..high-e tuning MIDI
  `[40,45,50,55,59,64]`, frets 0..22. Each note records primary string/fret,
  confidence, a ranking score and up to four alternative positions.
  **The score is not a calibrated probability after our preset changes.**
- Quantised score and raw roll share positions by `eventId`; guitar-quantisation
  same-pitch overlaps shorten the previous note (or keep the higher-confidence
  note on identical onset) and report `overlapTrimmed`/`overlapDropped`.
- Render: six vertical string lanes (low E left → high e right), fret number
  printed inside each falling block, and a 6-string × 0–22 fretboard at the
  bottom. The staff is one MusicXML/Music21 guitar part with Treble8vb
  (`clef-octave-change -1`, written pitch = sounding + 12) and per-note technical
  string/fret plus a `G2`-style lyric. The jianpu uses sounding-pitch degrees and
  adds a string-letter/fret chip to every note. Guitar pages hide the piano L/R
  hand controls and explicitly say playback uses the existing piano samples,
  not a real guitar timbre.

## Accuracy probe (one openly licensed GuitarSet track, local only)

GuitarSet `05_Jazz1-130-D_solo_mic` (CC BY 4.0 audio; annotations from its JAMS
release; no audio or annotation is included in the public package). Its 22.15 s,
58-note ground truth has strings 0..5 low-E→high-e. We ran the real preprocessed
track through the shipped guitar job; raw evidence is in
`logs/web/guitar_accuracy_metrics.json` and the artifacts are under
`曲目/test_guitar_e2e_4/` locally.

| Measurement | Result |
|---|---:|
| predicted notes / JAMS notes | 60 / 58 |
| pitch precision, recall, F1 (onset ±50 ms, pitch ±0.5 st; offsets ignored) | 0.900 / 0.931 / **0.915** |
| notes matched by that protocol | 54 |
| exact chosen string+fret among matched notes | **41 / 54 = 75.9%** |
| mean absolute fret error among matched notes | 1.13 frets |
| same notes with upstream TabSampler clean weights | 4/54 exact, mean 6.04 frets |

The six extra predictions are false positives; the four missed reference notes
are false negatives. The Sonora decoder preset was selected on this same one
track (a plateau around high 0.4–0.6, low_region 0.65–1.0, move 0.35–0.5,
open_reward 0.2–0.3), so the string/fret number is **not a held-out benchmark**.
The pitch number is also one track, not a general accuracy guarantee. We do not
claim that every guitar recording reaches these numbers.

The earlier experiment with an MIT cascaded dual-HCQT+Mel CRNN checkpoint
(Eren Reyhanlioglu; fold 5, the best reported fold) was **not shipped**: on the
same raw GuitarSet audio we measured only ~0.55 honest frame-level string/fret
F1 (best threshold) and it missed several unambiguous notes. It did not meet
the accuracy requirement, so no 26.7 MB checkpoint was added to the package.
The vendored research-only files are intentionally absent from the release.

## Verified boundary

- Standard tuning only, no capo, maximum fret 22. Other tunings/capo are out of
  scope and must not be presented as supported.
- String/fret is a playability recommendation, not a claim to recover the
  actual player's fingering. Alternatives are retained in the payload/report.
- A guitar-dominant recording is not replaced by HDEMUCS. A band mix uses the
  `other` stem, which can still include other accompaniment; it is not a
  source-separation guarantee.
- Automatic beat/meter/key and quantisation remain estimates. The UI and
  report disclose this.
- The listening timbre is still Salamander piano; this is not an audio quality
  upgrade and the page says so.

## Check results

Run on the rebuilt local 0.8.0 server / the public `GuitarSet_05_Jazz1_solo_probe.wav`
fixture in `logs/web` (used for QA only, not in the public ZIP):

- `tools/guitar_page_test.py --id test_guitar_e2e_4 --html dist/jobs/test_guitar_e2e_4.html`
  — **26/26 PASS**. It checks one position per note, tuning-pitch agreement,
  guitar-clef metadata + SVG string/fret lyrics, 6-lane roll, 6×23 fretboard,
  guitar jianpu chips matching every score position, hidden hand controls,
  honest piano-timbre disclosure, and 1440/390/320 widths without horizontal
  overflow.
- `web/workbench_section_test.py` (isolated 8877 DB, real full track through
  the browser upload → guitar job → report → three views → library → piano
  rerun → mobile) — **82/82 PASS**.
- `web/engine_section_test.py` — **49/49 PASS**; `web/environment_check_test.py`
  — **48/48 PASS**; `web/engine_repair_test.py` — **23/23**;
  `web/transcription_report_test.py` — **26/26** (legacy general report is still
  rendered); `web/transcription_general_test.py` — **6/6** (unknown mode
  rejection now uses `kazoo`; `guitar` is a valid mode);
  `web/job_manager_test.py` — **12/12**; fresh-DB `web/smoke_test.py` —
  **83/83**.
- Rebuilt dual-mode template, piano regression: `tools/browser_smoke.py` —
  **105/105 PASS**; `tools/practice_page_test.py` — **84/84 PASS**.
- Python compile + `node --check web/app.js` pass.

Logs: `logs/web/guitar_workbench_section_test.log`,
`guitar_engine_section_test.log`, `guitar_environment_check_test.log`,
`guitar_transcription_report_regression.log`, `guitar_web_smoke_test_isolated.log`,
`guitar_engine_repair_regression.log`, `guitar_job_manager_regression.log`,
`guitar_page_test.log`, `guitar_rebuild_piano_browser_smoke.log`,
`guitar_rebuild_piano_practice_test.log`.

## Extracted public package (v1.5.0 ZIP)

The release ZIP was extracted to an ASCII sibling under `logs/web/release_probe_v150/`
(outside the archive) and run on isolated port 8894 with its own fresh SQLite DB,
using the installed local model cache. The QA-only GuitarSet audio was copied
outside the archive into that probe's `logs/web`, never committed/zipped.

- `web/public_portability_test.py` — **30/30 PASS** on the extracted package
  (bundled original sample playback/pause, library links no 404, practice deck,
  mocked missing-weight repair flow, health 0.8.0). Evidence:
  `logs/web/release_v150_public_portability_v150.log`.
- `web/workbench_section_test.py` — **82/82 PASS** on the extracted package
  (real guitar mode upload → full job → report → piano rerun → mobile/reduced
  motion). It generated `曲目/web_20261222_101453_d423/` inside the probe only;
  evidence `logs/web/release_v150_workbench_section_v150_public_probe.log`.
- `tools/guitar_page_test.py --id web_20261222_101453_d423` — **26/26 PASS** on
  that extracted-package job; evidence
  `logs/web/release_v150_guitar_page_test_v150_public_probe.log`.
- The archive contains 171 regular files, no `.venv`, `.sqlite3`, `__pycache__`,
  QA audio, research weights or generated user jobs. Its full CRC `testzip()`
  passed before extraction. The final uploaded archive SHA256 is recorded in the
  release publication log (the archive is rebuilt after documentation changes).
