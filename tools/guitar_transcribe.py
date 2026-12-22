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
import os
import sys
import tempfile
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
import guitar_isolate  # noqa: E402
import synthtab_guitar  # noqa: E402


TUNING = (40, 45, 50, 55, 59, 64)  # low E2 .. high E4, standard tuning
TUNING_NAME = "标准调弦 E2 A2 D3 G3 B3 E4"
TUNING_LABELS = ("E", "A", "D", "G", "B", "e")
MAX_FRET = 22
DECODER_CONFIG = TOOLS / "tabsampler" / "decoder_acoustic.yaml"
MODEL_LABEL = "SynthTab TabCNNx4 (GuitarSet-finetuned) + Basic Pitch onset helper"
LEGACY_MODEL_LABEL = "Guitar-tuned Basic Pitch ONNX + TabSampler fingering decoder"
MIXED_MODEL_LABEL = "HTDemucs_6s + guitar-tuned Basic Pitch ONNX + TabSampler fingering decoder"

# Basic Pitch is not trusted for any pitch on the new clean-guitar path.  It
# only supplies candidate re-attack times to split SynthTab's same-fret runs.
SYNTHTAB_ONSET_PARAMS = {
    "onset_threshold": 0.50,
    "frame_threshold": 0.30,
    "minimum_note_ms": 40.0,
    "minimum_confidence": 0.20,
}

# TabSampler validated these on GuitarSet validation data; confidence filtering is
# the guitar-focused extra precision gate.  Settings are recorded in the report.
DEFAULTS = {
    "onset_threshold": 0.70,
    "frame_threshold": 0.40,
    "minimum_note_ms": 58.0,
    "minimum_confidence": 0.55,
}

# 6-stem separated guitar benefits from a slightly lower onset threshold; the
# other five stems are then used to remove notes that are actually piano/vocal/
# bass/other bleed.  These values were selected only on the synthetic mixed QA
# probe in logs/web/GUITAR_MIXED_VALIDATION.md, not a held-out generalization set.
MIXED_DEFAULTS = {
    "onset_threshold": 0.60,
    "frame_threshold": 0.50,
    "minimum_note_ms": 58.0,
    "minimum_confidence": 0.55,
}
ISOLATION_PURITY_THRESHOLD = 0.97
BLEED_RATIO = 0.80
BLEED_ONSET_TOL_SEC = 0.05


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


def _predict_events(predict, model_path, path: Path, params: dict) -> list[tuple[float, float, int, float]]:
    _, _, raw = predict(
        str(path), model_or_model_path=model_path,
        onset_threshold=float(params["onset_threshold"]),
        frame_threshold=float(params["frame_threshold"]),
        minimum_note_length=float(params["minimum_note_ms"]),
        midi_tempo=120,
    )
    return [(float(e[0]), float(e[1]), int(e[2]), float(e[3])) for e in (raw or [])]


def _confidence_gate(raw_events, minimum_confidence: float) -> list[tuple[float, float, int, float]]:
    kept = []
    for start, end, pitch, amp in raw_events:
        if end <= start or amp < minimum_confidence:
            continue
        if not (TUNING[0] <= pitch <= TUNING[-1] + MAX_FRET):
            continue
        kept.append((start, end, pitch, max(0.0, min(1.0, amp))))
    return kept


def _auto_isolation(folder: Path, audio_path: Path, predict, model_path) -> tuple[dict, list[tuple[float, float, int, float]] | None]:
    """Run pinned six-stem separation; return isolation metadata and mixed notes.

    A pure-guitar source (guitar energy share >= 0.97) will be ignored here and
    transcribed from the untouched original audio with the solo thresholds.
    For a mixed source the guitar stem supplies the notes; same-pitch/onset
    events that another stem explains at >=80% of the guitar amplitude are
    rejected as bleed before fingering.
    """
    # hf_hub_download reads the environment when huggingface_hub is first
    # imported, so pin the deterministic cache before loading the model.
    os.environ["HF_HUB_CACHE"] = str(guitar_isolate.cache_dir())
    started = time.monotonic()
    info, stems = guitar_isolate.separate(audio_path)
    info["purityThreshold"] = ISOLATION_PURITY_THRESHOLD
    use_isolated = float(info["guitarEnergyShare"]) < ISOLATION_PURITY_THRESHOLD
    info["isolationUsed"] = bool(use_isolated)
    info["selectedAudio"] = "30_guitar_isolated.wav" if use_isolated else audio_path.name
    info["selectionReason"] = (
        "detected vocal/bass/drums/other/piano energy in the guitar stem mix; use isolated guitar stem"
        if use_isolated else "guitar stem contains >=97% of separated energy; transcribe untouched original")
    info["separationSeconds"] = round(time.monotonic() - started, 3)
    if not use_isolated:
        del stems
        info["crossStemFilter"] = {"enabled": False, "reason": "pure guitar branch uses original audio"}
        return info, None

    iso_path = folder / "30_guitar_isolated.wav"
    guitar_isolate.write_guitar_stem(stems, iso_path)
    raw_by_stem: dict[str, list[tuple[float, float, int, float]]] = {}
    try:
        with tempfile.TemporaryDirectory(prefix="sonora-guitar-stems-") as td:
            for name in guitar_isolate.SOURCES:
                tmp = Path(td) / f"{name}.wav"
                sf.write(str(tmp), stems[name], 44100, subtype="FLOAT")
                raw_by_stem[name] = _predict_events(predict, model_path, tmp, MIXED_DEFAULTS)
    finally:
        del stems

    if not raw_by_stem["guitar"]:
        info["guitarStemRawDetected"] = 0
        info["crossStemFilter"] = {
            "enabled": True, "ratio": BLEED_RATIO, "onsetToleranceSec": BLEED_ONSET_TOL_SEC,
            "guitarBefore": 0, "rejected": 0, "retained": 0, "rejectedNotes": [],
        }
        return info, []
    info["guitarStemRawDetected"] = len(raw_by_stem["guitar"])
    gated = _confidence_gate(raw_by_stem["guitar"], MIXED_DEFAULTS["minimum_confidence"])
    kept_raw: list[tuple[float, float, int, float]] = []
    rejected = []
    for start, end, pitch, amp in gated:
        leaks = []
        for other in guitar_isolate.SOURCES:
            if other == "guitar":
                continue
            best = 0.0
            for ostart, _oend, opitch, oamp in raw_by_stem[other]:
                if opitch == pitch and abs(ostart - start) <= BLEED_ONSET_TOL_SEC and oamp > best:
                    best = oamp
            if best >= BLEED_RATIO * amp:
                leaks.append((other, best))
        if leaks:
            other, other_amp = max(leaks, key=lambda x: x[1])
            rejected.append({
                "onset_s": round(start, 4), "pitch": pitch,
                "guitarConfidence": round(amp, 4),
                "otherStem": other, "otherConfidence": round(other_amp, 4),
            })
        else:
            kept_raw.append((start, end, pitch, amp))
    safeguard = False
    # If an unusually contaminated separation would remove most of the guitar,
    # prefer the conservative unfiltered guitar-stem result over an empty tab.
    if gated and len(kept_raw) < len(gated) * 0.5:
        kept_raw = gated
        safeguard = True
    info["crossStemFilter"] = {
        "enabled": True,
        "ratio": BLEED_RATIO,
        "onsetToleranceSec": BLEED_ONSET_TOL_SEC,
        "guitarBefore": len(gated),
        "rejected": len(gated) - len(kept_raw) if not safeguard else len(rejected),
        "retained": len(kept_raw),
        "safeguardFallback": safeguard,
        "rejectedNotes": rejected[:30],
    }
    info["mixedParameters"] = dict(MIXED_DEFAULTS)
    return info, kept_raw


def transcribe(folder: Path, *, audio_name: str = "00_audio.wav",
               out_json: str = "20_perf_primary.json",
               out_midi: str = "20_perf_primary.mid",
               out_diag: str = "20_guitar_tab.json",
               onset_threshold: float = DEFAULTS["onset_threshold"],
               frame_threshold: float = DEFAULTS["frame_threshold"],
               minimum_note_ms: float = DEFAULTS["minimum_note_ms"],
               minimum_confidence: float = DEFAULTS["minimum_confidence"],
               auto_isolate: bool = False, legacy_pitch: bool = False) -> dict:
    audio_path = folder / audio_name
    if not audio_path.is_file():
        raise SystemExit(f"guitar audio not found: {audio_path}")
    # Pin the Hugging Face cache for the pinned HTDemucs_6s weight; the cache
    # path is also what web/engine_status.py and web/engine_repair.py inspect.
    os.environ["HF_HUB_CACHE"] = str(guitar_isolate.cache_dir())
    logging.disable(logging.WARNING)
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import predict

    started = time.monotonic()
    params = {
        "onset_threshold": float(onset_threshold), "frame_threshold": float(frame_threshold),
        "minimum_note_ms": float(minimum_note_ms), "minimum_confidence": float(minimum_confidence),
    }
    isolation = None
    used_mixed = False
    used_synthtab = False
    raw_events = None
    synth_stats = None
    gated_count = 0
    detected = 0
    pre_kept = []
    if auto_isolate:
        isolation, mixed_kept_raw = _auto_isolation(folder, audio_path, predict, ICASSP_2022_MODEL_PATH)
        if isolation.get("isolationUsed"):
            used_mixed = True
            params = dict(MIXED_DEFAULTS)
            raw_events = None
            pre_kept = mixed_kept_raw
            gated_count = int(isolation.get("crossStemFilter", {}).get("guitarBefore", len(pre_kept)))
            detected = int(isolation.get("guitarStemRawDetected", gated_count))
        elif not legacy_pitch:
            used_synthtab = True
        else:
            raw_events = _predict_events(predict, ICASSP_2022_MODEL_PATH, audio_path, params)
            pre_kept = _confidence_gate(raw_events, float(params["minimum_confidence"]))
            gated_count = len(pre_kept)
            detected = len(raw_events or [])
    else:
        if not legacy_pitch:
            used_synthtab = True
        else:
            raw_events = _predict_events(predict, ICASSP_2022_MODEL_PATH, audio_path, params)
            pre_kept = _confidence_gate(raw_events, float(params["minimum_confidence"]))
            gated_count = len(pre_kept)
            detected = len(raw_events or [])

    if used_synthtab:
        # Highest-accuracy clean-guitar route.  Basic Pitch is only an onset
        # helper for repeated notes at the same string/fret; it cannot add,
        # remove or re-pitch a note here.
        onset_raw = _predict_events(predict, ICASSP_2022_MODEL_PATH, audio_path, SYNTHTAB_ONSET_PARAMS)
        synth_notes, synth_stats = synthtab_guitar.transcribe_pure(audio_path, onset_raw)
        gated_count = len(synth_notes)
        detected = int(synth_stats.get("rawFrameRuns", len(synth_notes)))
        kept = []
        placed = synth_notes
        decoder = {
            "mode": "synthtab_direct_frame_classifier",
            "nFrameRuns": int(synth_stats.get("rawFrameRuns", 0)),
            "nSplitPoints": int(synth_stats.get("splitPointsFromOnsetHelper", 0)),
            "nDroppedSubRuns": int(synth_stats.get("droppedSubRuns", 0)),
            "details": [],
        }
        model_label = MODEL_LABEL
        report_params = {
            "threshold": float(synthtab_guitar.DECODE_DEFAULTS["threshold"]),
            "minimumNoteFrames": int(synthtab_guitar.DECODE_DEFAULTS["minimum_note_frames"]),
            "minimumConfidence": float(synthtab_guitar.DECODE_DEFAULTS["minimum_confidence"]),
            "onsetSplitMinSeparatorSeconds": float(synthtab_guitar.DECODE_DEFAULTS["onset_split_min_separator_s"]),
            "onsetHelperMinConfidence": float(SYNTHTAB_ONSET_PARAMS["minimum_confidence"]),
            "onsetHelperOnsetThreshold": float(SYNTHTAB_ONSET_PARAMS["onset_threshold"]),
            "onsetHelperFrameThreshold": float(SYNTHTAB_ONSET_PARAMS["frame_threshold"]),
            "onsetHelperMinNoteMs": float(SYNTHTAB_ONSET_PARAMS["minimum_note_ms"]),
            "modelMaxFret": int(synthtab_guitar.MODEL_MAX_FRET),
        }
    else:
        kept = [NoteEvent(start, end, pitch, max(0.0, min(1.0, amp)))
                for start, end, pitch, amp in pre_kept]
        kept.sort(key=lambda n: (n.onset, n.pitch, n.offset))
        model_label = MIXED_MODEL_LABEL if used_mixed else LEGACY_MODEL_LABEL
        report_params = dict(params)
    if isolation is not None:
        isolation["detectedGuitarStemNotes"] = detected if used_mixed else None
        isolation["confidenceKeptCount"] = gated_count
        isolation["placedNoteCount"] = len(placed) if used_synthtab else len(kept)
        (folder / "30_guitar_isolation.json").write_text(
            json.dumps({"schemaVersion": 1, "id": folder.name, **isolation}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")
    if not (placed if used_synthtab else kept):
            raise SystemExit("吉他模式没有识别到足够明确的音符。请换一段更清晰、以吉他为主的录音；钢琴与吉他工作区相互独立，不会自动切换模式。")

    if not used_synthtab:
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

    audio_info = sf.info(str(audio_path))
    duration_s = float(audio_info.frames) / float(audio_info.samplerate)
    elapsed = round(time.monotonic() - started, 3)
    if used_synthtab:
        pitch_model = "SynthTab TabCNNx4 (official GuitarSet-finetuned checkpoint)"
        fingering_model = "SynthTab direct six-string / 20-fret frame classifier (no heuristic fingering)"
        note_text = ("弦/品为 SynthTab 对六个声部的直接分类推荐，不是录音演奏者的指法金标。"
                     "推荐优先使用独奏或较纯净的吉他录音；含人声/鼓/其它乐器的混音会改走保守回退路径。")
        posterior_note = ("positionPosterior 是 SynthTab 选中帧的平均 softmax 置信度，仅用于排序，"
                          "不是校准的按法正确概率；alternatives 为空。")
        velocity_note = "velocity 由 SynthTab 平均帧置信度映射，用于卷帘动画，不是实测力度。"
    else:
        pitch_model = "Basic Pitch ICASSP 2022 ONNX"
        fingering_model = "TabSampler probabilistic fingering decoder (MIT)"
        note_text = ("弦/品是按标准调弦和可演奏性推断的推荐按法，不是录音指法金标；"
                     "alternatives 是同一音高的其它候选按法。")
        posterior_note = "位置 posterior 是修改后的 Sonora 声学吉他预设下的未校准排序分数，不当作概率置信度显示。"
        velocity_note = "velocity 由 Basic Pitch 置信度映射，用于既有卷帘动画，不是实测力度。"
    if synth_stats is not None:
        synth_diagnostics = {
            "modelParameters": int(synth_stats.get("modelParameters", 0)),
            "frameCount": int(synth_stats.get("frameCount", 0)),
            "frameHopMs": round(1000.0 * synthtab_guitar.HOP_LENGTH / synthtab_guitar.SAMPLE_RATE, 4),
            "rawFrameRuns": int(synth_stats.get("rawFrameRuns", 0)),
            "splitPointsFromOnsetHelper": int(synth_stats.get("splitPointsFromOnsetHelper", 0)),
            "droppedSubRuns": int(synth_stats.get("droppedSubRuns", 0)),
            "upstreamRepo": synthtab_guitar.UPSTREAM_REPO,
            "upstreamRevision": synthtab_guitar.UPSTREAM_REVISION,
            "upstreamCheckpoint": synthtab_guitar.UPSTREAM_CHECKPOINT,
            "upstreamCheckpointGitBlob": synthtab_guitar.UPSTREAM_CHECKPOINT_GIT_BLOB,
            "upstreamCheckpointSha256": synthtab_guitar.UPSTREAM_CHECKPOINT_SHA256,
            "runtimeWeightRelativePath": synthtab_guitar.WEIGHT_RELATIVE.as_posix(),
            "runtimeWeightBytes": synthtab_guitar.WEIGHT_BYTES,
            "runtimeWeightSha256": synthtab_guitar.WEIGHT_SHA256,
            "runtimeWeightLicense": synthtab_guitar.WEIGHT_LICENSE,
            "onsetHelper": {
                "model": "Basic Pitch ICASSP 2022 ONNX",
                "purpose": "候选同音高/同弦品重复拨弦的切分点；不新增或改写 SynthTab 的音高/弦品",
                "parameters": dict(SYNTHTAB_ONSET_PARAMS),
            },
        }
    else:
        synth_diagnostics = None
    guitar = {
        "schemaVersion": 2,
        "model": model_label,
        "transcriptionEngine": "synthtab_clean_guitar" if used_synthtab else (
            "basic_pitch_tabsampler_mixed" if used_mixed else "basic_pitch_tabsampler_legacy"),
        "pitchModel": pitch_model,
        "fingeringModel": fingering_model,
        "cleanGuitarModel": "SynthTab-GuitarSet" if used_synthtab else None,
        "synthtab": synth_diagnostics,
        "tuning": list(TUNING),
        "tuningName": TUNING_NAME,
        "stringLabels": list(TUNING_LABELS),
        "stringOrder": "low-to-high E2,A2,D3,G3,B3,E4; UI displays high e first",
        "maxFret": MAX_FRET,
        "parameters": report_params,
        "selectedAudio": isolation["selectedAudio"] if isolation is not None else audio_name,
        "autoIsolationAttempted": bool(auto_isolate),
        "isolation": isolation,
        "detectedNoteCount": detected,
        "confidenceKeptCount": gated_count,
        "placedNoteCount": len(placed),
        "decoder": decoder,
        "note": note_text,
        "positionPosteriorNote": posterior_note,
        "velocityNote": velocity_note,
    }
    payload = {
        "schemaVersion": "2.1", "id": folder.name, "title": "",
        "audio": audio_name, "sourceMidi": out_midi, "model": model_label,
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
        "schemaVersion": 2, "id": folder.name, "model": model_label,
        "audio": audio_name, "runtimeSeconds": elapsed, "guitar": guitar,
        "rawDetectedNotes": detected, "placedNotes": placed,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _write_midi(placed, folder / out_midi)
    if not payload["title"]:
        payload["title"] = folder.name
    # Re-write the title after reading optional metadata (keeps the normal contract).
    (folder / out_json).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if used_synthtab:
        print(f"{folder.name}: SynthTab clean-guitar placed {len(placed)} notes "
              f"(frame runs {detected}, onset split points {synth_stats.get('splitPointsFromOnsetHelper', 0)}) "
              f"in {elapsed}s -> {out_json} / {out_midi}", flush=True)
    else:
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
    parser.add_argument("--auto-isolate", action="store_true",
                        help="Run pinned HTDemucs_6s; use original for pure guitar, guitar stem + cross-stem bleed filter for mixed music.")
    parser.add_argument("--legacy-pitch", action="store_true",
                        help="Research/regression only: use the old Basic Pitch + TabSampler pure-guitar route.")
    args = parser.parse_args()
    folder = ROOT / "曲目" / args.id
    transcribe(folder, audio_name=args.audio, out_json=args.out_json, out_midi=args.out_midi,
               out_diag=args.out_diag, onset_threshold=args.onset_threshold,
               frame_threshold=args.frame_threshold, minimum_note_ms=args.minimum_note_ms,
               minimum_confidence=args.minimum_confidence, auto_isolate=args.auto_isolate,
               legacy_pitch=args.legacy_pitch)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
