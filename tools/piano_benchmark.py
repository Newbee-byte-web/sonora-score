#!/usr/bin/env python3
"""Evaluate the Sonora piano transcription pipeline on the v1 benchmark.

Reuses the frozen P1 note metrics in tools/eval.py (mir_eval, one-to-one).
Adds:
  * hand accuracy / per-hand precision-recall-F1 against Mutopia upper/lower
    reference tracks (only on one-to-one onset-matched notes);
  * tempo error, beat/downbeat F1 @70ms, meter and key exact match;
  * notation-quantized onset F1: predicted 60_score_code events mapped back
    to seconds through the predicted beat structure, vs reference MIDI onset.

The dataset is synthetic clean solo piano (public-domain Mutopia MIDI rendered
with bundled Salamanca-root samples).  It measures this pipeline under known
conditions; it is NOT a general real-recording accuracy claim.

Usage:
  python tools/piano_benchmark.py --split all --pred-prefix test_pianobench_v193_ \
      --out logs/web/piano_benchmark_v193.json
  python tools/piano_benchmark.py --self-test
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import eval as base_eval  # tools/eval.py (not Python's builtin eval)
from apply_edits import load_events, tick_to_seconds


DEFAULT_MANIFEST = ROOT / "eval" / "piano_benchmark_v1" / "manifest.json"
DEFAULT_PREFIX = "test_pianobench_v193_"
BEAT_TOLERANCE_S = 0.070


def _load_notes_with_hands(path: Path, qmap: dict | None = None) -> list[dict]:
    notes = json.loads(path.read_text(encoding="utf-8"))["notes"]
    hand_by_source = {}
    if qmap is not None:
        for event in qmap.get("events", []):
            if "sourceIndex" in event:
                hand_by_source[int(event["sourceIndex"])] = event.get("hand") or ""
    result = []
    for i, n in enumerate(notes):
        item = {"pitch": float(n["pitch"]), "onset_s": float(n["onset_s"]),
                "offset_s": float(n["offset_s"]),
                "velocity": int(n.get("velocity") or 0),
                "hand": n.get("hand") or ""}
        if qmap is not None:
            item["hand"] = hand_by_source.get(i, "")
        result.append(item)
    result.sort(key=lambda n: (n["onset_s"], n["pitch"], n["offset_s"]))
    return result


def _matches(ref: list[dict], est: list[dict]) -> list[tuple[int, int]]:
    import mir_eval

    ref_i, ref_hz = base_eval._to_arrays(ref)
    est_i, est_hz = base_eval._to_arrays(est)
    with base_eval.warnings.catch_warnings():
        base_eval.warnings.simplefilter("ignore")
        matches = mir_eval.transcription.match_notes(
            ref_i, ref_hz, est_i, est_hz,
            onset_tolerance=0.05, pitch_tolerance=50.0,
            offset_ratio=None, offset_min_tolerance=0.05)
    return [(int(a), int(b)) for a, b in matches]


def hand_metrics(ref: list[dict], est: list[dict], matches: list[tuple[int, int]]) -> dict:
    evaluated = [(ref[ri].get("hand", ""), est[ei].get("hand", "")) for ri, ei in matches
                 if ref[ri].get("hand") in ("L", "R") and est[ei].get("hand") in ("L", "R")]
    correct = sum(1 for a, b in evaluated if a == b)
    out = {
        "evaluated_on_onset_matches": len(evaluated),
        "n_matched_onset": len(matches),
        "correct": correct,
        "accuracy": (correct / len(evaluated)) if evaluated else None,
        "prediction_label_coverage": (sum(1 for n in est if n.get("hand") in ("L", "R")) / len(est)) if est else 0.0,
        "gold_counts": {h: sum(1 for n in ref if n.get("hand") == h) for h in ("L", "R")},
        "predicted_counts": {h: sum(1 for n in est if n.get("hand") == h) for h in ("L", "R")},
        "per_hand": {},
        "note": "Accuracy on one-to-one onset-matched notes only; gold is edition upper/lower track designation, not performer ground truth.",
    }
    for h in ("L", "R"):
        tp = sum(1 for a, b in evaluated if a == h and b == h)
        n_pred = sum(1 for a, b in evaluated if b == h)
        n_gold = sum(1 for a, b in evaluated if a == h)
        out["per_hand"][h] = {
            "precision": (tp / n_pred) if n_pred else None,
            "recall": (tp / n_gold) if n_gold else None,
            "f1": (2 * tp / (n_pred + n_gold)) if (n_pred + n_gold) else None,
            "support": n_gold,
        }
    return out


def event_f1(ref_times: list[float], pred_times: list[float], tolerance: float = BEAT_TOLERANCE_S) -> dict:
    """Greedy one-to-one event matching. Tolerance is absolute seconds."""
    predicted = sorted(float(x) for x in pred_times)
    used = [False] * len(predicted)
    matches = 0
    for r in sorted(float(x) for x in ref_times):
        best_i, best_d = None, None
        for i, p in enumerate(predicted):
            if used[i]:
                continue
            d = abs(p - r)
            if d <= tolerance and (best_d is None or d < best_d):
                best_i, best_d = i, d
        if best_i is not None:
            used[best_i] = True
            matches += 1
    precision = matches / len(predicted) if predicted else None
    recall = matches / len(ref_times) if ref_times else None
    f1 = (2 * precision * recall / (precision + recall)) if precision is not None and recall is not None and (precision + recall) > 0 else None
    return {"n_ref": len(ref_times), "n_pred": len(predicted), "matches": matches,
            "precision": precision, "recall": recall, "f1": f1}


def _norm_key(value: str) -> str:
    # music21 (used by build_structure) writes B-flat as "B- major".
    tokens = str(value).lower().replace("♭", "flat").replace("♯", "sharp").split()
    if tokens:
        # "b- major" and "b-flat major" name the same tonic spelling.
        if tokens[0].endswith("-"):
            tokens[0] = tokens[0][:-1] + "flat"
        tokens[0] = tokens[0].replace("-", "")
    return " ".join(tokens)


def rhythm_metrics(gold: dict, structure: dict) -> dict:
    ref_beats = [float(x) for x in gold["beats"]]
    ref_downbeats = [float(x) for x in gold["downbeats"]]
    pred_beats = [float(x) for x in structure.get("beatTimes", [])]
    pred_downbeats = [float(x) for x in structure.get("downbeats", [])]
    predicted_bpm = float(structure.get("bpm") or 0.0)
    ref_bpm = float(gold["tempo_bpm"])
    beat = event_f1(ref_beats, pred_beats)
    down = event_f1(ref_downbeats, pred_downbeats)
    pred_meter = str(structure.get("timeSignature") or structure.get("timeSig") or "")
    pred_key = str((structure.get("key") or {}).get("name") or "")
    return {
        "reference_bpm": ref_bpm, "predicted_bpm": predicted_bpm,
        "tempo_relative_error": abs(predicted_bpm - ref_bpm) / ref_bpm if ref_bpm else None,
        "beat_f1_70ms": beat, "downbeat_f1_70ms": down,
        "reference_time_signature": gold["timeSignature"], "predicted_time_signature": pred_meter,
        "time_signature_match": pred_meter == gold["timeSignature"],
        "reference_key": gold["key"], "predicted_key": pred_key,
        "key_match": _norm_key(pred_key) == _norm_key(gold["key"]),
        "note": "Reference beats/downbeats are exact constant-tempo grid from the source MIDI; synthetic render has no rubato.",
    }


def notation_metrics(gold_notes: list[dict], score: dict, structure: dict, kpi: dict,
                     *, qmap: dict | None = None, raw_notes: list[dict] | None = None) -> dict:
    events = load_events(score)
    pred = []
    grace_ids = {str(x) for x in (score.get("ornaments") or {})}
    for event_id, e in events.items():
        on = tick_to_seconds(int(e["onTick"]), structure)
        off = tick_to_seconds(int(e["onTick"] + e["durTicks"]), structure)
        if off <= on:
            off = on + 0.01
        pred.append({"pitch": float(e["pitch"]), "onset_s": float(on), "offset_s": float(off),
                     "velocity": int(e["vel"]), "hand": e.get("hand", ""), "eventId": event_id})
    pred.sort(key=lambda n: (n["onset_s"], n["pitch"], n["offset_s"]))
    cfg = kpi["metrics"]["onset_f1"]
    result = {}
    prf = {}
    matches = _matches(gold_notes, pred)
    n_ref, n_pred = len(gold_notes), len(pred)
    matches = len(matches)
    result["onset"] = {
        "precision": matches / n_pred if n_pred else None,
        "recall": matches / n_ref if n_ref else None,
        "f1": (2 * matches / (n_ref + n_pred)) if (n_ref + n_pred) else None,
    }
    result["score_event_count"] = n_pred
    result["grace_event_count"] = sum(1 for n in pred if n["eventId"] in grace_ids)
    result["note"] = "Final quantized score events converted back to seconds through predicted beatTimes; onset-only ±50ms."
    # Grace ornaments are written as unmeasured ornaments at the principal;
    # their performed lead-in onset must not be compared as a measured onset.
    # Report a second, paired metric that removes predicted grace events and
    # their nearest source notes from both sides.
    if qmap is not None and raw_notes is not None:
        grace_source = {int(e["sourceIndex"]) for e in qmap.get("events", [])
                        if str(e.get("eventId")) in grace_ids and "sourceIndex" in e}
        grace_raw = [raw_notes[i] for i in sorted(grace_source) if 0 <= i < len(raw_notes)]
        used_ref: set[int] = set()
        for g in grace_raw:
            candidates = [(abs(float(n["onset_s"]) - float(g["onset_s"])), i)
                          for i, n in enumerate(gold_notes)
                          if i not in used_ref and int(round(float(n["pitch"]))) == int(round(float(g["pitch"])))]
            if candidates:
                delta, i = min(candidates)
                if delta <= 0.20:
                    used_ref.add(i)
        gold_measured = [n for i, n in enumerate(gold_notes) if i not in used_ref]
        pred_measured = [n for n in pred if n["eventId"] not in grace_ids]
        measured_pairs = _matches(gold_measured, pred_measured)
        matched_measured = len(measured_pairs)
        nr, np = len(gold_measured), len(pred_measured)
        qmap_by_id = {str(e.get("eventId")): e for e in qmap.get("events", [])}
        # Same matched pairs, comparing the canonical adaptive onset with what
        # the old binary 60-tick snap would have written. This isolates the
        # onset-grid choice; it ignores all other old/new differences.
        def _old_binary_seconds(event_id: str) -> float | None:
            qe = qmap_by_id.get(str(event_id))
            if not qe or "raw_on_tick" not in qe:
                return None
            old_tick = int(math.floor(float(qe["raw_on_tick"]) / 60.0 + 0.5)) * 60
            return tick_to_seconds(old_tick, structure)
        new_mae = [abs(float(pred_measured[pi]["onset_s"]) - float(gold_measured[ri]["onset_s"]))
                   for ri, pi in measured_pairs]
        old_mae = []
        for ri, pi in measured_pairs:
            old_s = _old_binary_seconds(pred_measured[pi]["eventId"])
            if old_s is not None:
                old_mae.append(abs(old_s - float(gold_measured[ri]["onset_s"])))
        triplet_ids = {str(e.get("eventId")) for e in qmap.get("events", [])
                       if e.get("gridKind") == "triplet"}
        triplet_pairs = [(ri, pi) for ri, pi in measured_pairs
                         if str(pred_measured[pi]["eventId"]) in triplet_ids]
        triplet_new, triplet_old = [], []
        for ri, pi in triplet_pairs:
            triplet_new.append(abs(float(pred_measured[pi]["onset_s"]) - float(gold_measured[ri]["onset_s"])))
            old_s = _old_binary_seconds(pred_measured[pi]["eventId"])
            if old_s is not None:
                triplet_old.append(abs(old_s - float(gold_measured[ri]["onset_s"])))
        result["onset_measured_excluding_grace"] = {
            "precision": matched_measured / np if np else None,
            "recall": matched_measured / nr if nr else None,
            "f1": (2 * matched_measured / (nr + np)) if (nr + np) else None,
            "n_ref": nr, "n_pred": np, "matches": matched_measured,
            "grace_events_excluded": len(grace_ids),
            "reference_notes_excluded": len(used_ref),
            "onset_mae_ms": round(statistics.fmean(new_mae) * 1000, 3) if new_mae else None,
            "onset_mae_ms_legacy_binary": round(statistics.fmean(old_mae) * 1000, 3) if old_mae else None,
            "onset_mae_note": "Matched measured notes only; legacy-binary is same pairs snapped to 60 ticks, isolating grid-choice error versus gold performance onsets on this synthetic constant-tempo set.",
            "triplet_grid_matched_notes": len(triplet_pairs),
            "triplet_grid_onset_mae_ms": round(statistics.fmean(triplet_new) * 1000, 3) if triplet_new else None,
            "triplet_grid_onset_mae_ms_legacy_binary": round(statistics.fmean(triplet_old) * 1000, 3) if triplet_old else None,
        }
    return result


def evaluate_item(item: dict, folder: Path, kpi: dict, dataset_dir: Path | None = None) -> dict:
    gold_path = (dataset_dir or DEFAULT_MANIFEST.parent) / item["gold"]
    gold = json.loads(gold_path.read_text(encoding="utf-8"))
    gold_notes = gold["notes"]
    raw_path = folder / "20_perf_primary.json"
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    qmap_path = folder / "60_quantize_map.json"
    qmap = json.loads(qmap_path.read_text(encoding="utf-8")) if qmap_path.exists() else None
    pred = _load_notes_with_hands(raw_path, qmap)
    perf = base_eval.evaluate(gold_notes, pred, kpi)
    matches = _matches(gold_notes, pred)
    hands = hand_metrics(gold_notes, pred, matches)
    structure_path = folder / "41_structure.json"
    structure = json.loads(structure_path.read_text(encoding="utf-8")) if structure_path.exists() else {}
    rhythm = rhythm_metrics(gold, structure) if structure else None
    score_path = folder / "60_score_code.json"
    notation = None
    if score_path.exists() and structure:
        score = json.loads(score_path.read_text(encoding="utf-8"))
        notation = notation_metrics(gold_notes, score, structure, kpi,
                                    qmap=qmap, raw_notes=raw.get("notes", []))
    result = {
        "id": item["id"], "title": item["title"], "split": item.get("split"),
        "category": item.get("category"), "n_ref": gold["noteCount"], "n_pred": len(pred),
        "performance": perf, "hands": hands, "rhythm": rhythm, "notation": notation,
    }
    job_result = folder / "job_result.json"
    if job_result.exists():
        try:
            jr = json.loads(job_result.read_text(encoding="utf-8"))
            result["runtimeSeconds"] = jr.get("runtimeSeconds")
        except Exception:
            pass
    return result


def _summary(items: list[dict]) -> dict:
    if not items:
        return {"n_clips": 0}
    def mean(path):
        vals = []
        for it in items:
            x = it
            for key in path:
                x = (x or {}).get(key) if isinstance(x, dict) else None
            if isinstance(x, (int, float)):
                vals.append(float(x))
        return statistics.fmean(vals) if vals else None
    return {
        "n_clips": len(items),
        "onset_precision": mean(["performance", "onset", "precision"]),
        "onset_recall": mean(["performance", "onset", "recall"]),
        "onset_f1": mean(["performance", "onset", "f1"]),
        "onset_offset_f1": mean(["performance", "onset_offset", "f1"]),
        "hand_accuracy": mean(["hands", "accuracy"]),
        "tempo_relative_error": mean(["rhythm", "tempo_relative_error"]),
        "beat_f1": mean(["rhythm", "beat_f1_70ms", "f1"]),
        "downbeat_f1": mean(["rhythm", "downbeat_f1_70ms", "f1"]),
        "time_signature_match_rate": (sum(1 for i in items if (i.get("rhythm") or {}).get("time_signature_match")) / len(items)),
        "key_match_rate": (sum(1 for i in items if (i.get("rhythm") or {}).get("key_match")) / len(items)),
        "notation_onset_f1": mean(["notation", "onset", "f1"]),
        "notation_onset_measured_f1": mean(["notation", "onset_measured_excluding_grace", "f1"]),
        "notation_onset_mae_ms": mean(["notation", "onset_measured_excluding_grace", "onset_mae_ms"]),
        "runtime_seconds": mean(["runtimeSeconds"]),
    }


def make_report(manifest: dict, all_items: list[dict], split: str, prefix: str) -> dict:
    items = [it for it in all_items if split in ("all", it["split"])]
    return {
        "schemaVersion": "1.0", "dataset": manifest["name"], "datasetKind": manifest["kind"],
        "datasetScopeNote": manifest["purpose"], "split": split, "predictionPrefix": prefix,
        "kpiVersion": "2.1 (note metrics from tools/eval.py; hand/rhythm/notation additions in v1.9.3)",
        "items": items,
        "summary": _summary(items),
        "bySplit": {s: _summary([it for it in items if it["split"] == s]) for s in sorted({it["split"] for it in items})},
    }


def _fmt(x, digits=4):
    return "—" if x is None else f"{x:.{digits}f}"


def write_markdown(report: dict, path: Path) -> None:
    lines = [f"# Piano benchmark — {report['dataset']} ({report['split']})", "",
             "数据为公版Mutopia MIDI经随包CC-BY Salamander采样合成的干净独奏，**合成数据、非真人录音/非通用准确率承诺**。",
             "手别参考是源MIDI upper=右/lower=左的版本标签，非演奏者真实手别。", "",
             "| id | split | notes ref/pred | onset F1 | onset+offset F1 | hand acc | matched | tempo err | beat F1 | downbeat F1 | meter | key | notation onset F1 | notation measured F1 | runtime s |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---:|---:|---:|"]
    for it in report["items"]:
        p, h, r, n = it["performance"], it["hands"], it.get("rhythm") or {}, it.get("notation") or {}
        lines.append("| {id} | {split} | {nr}/{np} | {on} | {oo} | {ha} | {hm} | {te} | {bf} | {df} | {tm} | {km} | {no} | {nm} | {rt} |".format(
            id=it["id"], split=it.get("split", ""), nr=it["n_ref"], np=it["n_pred"],
            on=_fmt(p["onset"]["f1"]), oo=_fmt(p["onset_offset"]["f1"]),
            ha=_fmt(h.get("accuracy")), hm=str(h.get("evaluated_on_onset_matches", 0)) + "/" + str(h.get("n_matched_onset", 0)),
            te=_fmt(r.get("tempo_relative_error")), bf=_fmt((r.get("beat_f1_70ms") or {}).get("f1")),
            df=_fmt((r.get("downbeat_f1_70ms") or {}).get("f1")),
            tm=("✓" if r.get("time_signature_match") else "✗") + str(r.get("predicted_time_signature", "")),
            km=("✓" if r.get("key_match") else "✗") + str(r.get("predicted_key", "")),
            no=_fmt((n.get("onset") or {}).get("f1")),
            nm=_fmt((n.get("onset_measured_excluding_grace") or {}).get("f1")),
            rt=_fmt(it.get("runtimeSeconds"), 1)))
    lines += ["", "## 口径",
              "- **onset F1**：同音高（±50 cents=整数MIDI必须同音）+ `|onset_pred-onset_ref|≤50ms` + mir_eval一对一最大匹配；不计offset。",
              "- **onset+offset F1**：再加 `|offset误差|≤max(50ms, 参考时值20%)`。",
              "- **hand acc**：仅在onset一对一匹配上的音符比较预测L/R vs 参考upper/lower；matched列=有手别可比较数/全部onset匹配数。",
              "- **tempo**：|BPM预测-参考|/参考；**beat/downbeat F1**：70ms一对一匹配（参考是合成MIDI恒定节拍网格）；**meter/key**为精确匹配。",
              "- **notation onset F1**：取最终量化60_score_code，用预测beatTimes换回秒，与参考MIDI onset ±50ms匹配；反映固定网格/节拍估计带来的记谱层偏差。带装饰音的版本另报 **notation measured F1**：从预测删除被标记为grace的行并成对删除其最近同音高源参考音，剩余实测音符再按同口径匹配；因为真正的装饰音本就不保留原performance onset。",
              "- 这些数值只适用于本合成基准；现有MAESTRO真实录音仅测performance note F1/offset，不能替代真人录音总体准确率。"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def self_test() -> int:
    passed = 0
    failed = []
    def check(ok, label):
        nonlocal passed
        if ok: passed += 1; print("[PASS] "+label)
        else: failed.append(label); print("[FAIL] "+label)
    m = event_f1([0, 1, 2], [0, 1, 2])
    check(m["f1"] == 1.0 and m["matches"] == 3, "identical beat grids -> F1 1")
    m2 = event_f1([0, 1, 2], [0.05, 1.05, 2.05])
    check(m2["f1"] == 1.0 and m2["matches"] == 3, "70ms beat tolerance accepts a 50ms shift")
    m3 = event_f1([0, 1, 2], [0.10, 1.10, 2.10])
    check((m3["f1"] in (0.0, None)) and m3["matches"] == 0, "100ms beat shift is outside 70ms tolerance")
    m4 = event_f1([0, 1, 2], [0, 1])
    check(abs(m4["precision"] - 1.0) < 1e-9 and abs(m4["recall"] - 2 / 3) < 1e-9,
          "one missing beat lowers recall but not precision")
    # Mir transcription matcher contract for hand metric
    ref = [{"pitch": 60.0, "onset_s": 1.0, "offset_s": 2.0, "hand": "R"},
           {"pitch": 48.0, "onset_s": 1.0, "offset_s": 2.0, "hand": "L"}]
    est = [{"pitch": 60.0, "onset_s": 1.01, "offset_s": 2.0, "hand": "L"},
           {"pitch": 48.0, "onset_s": 1.02, "offset_s": 2.0, "hand": "L"}]
    ms = _matches(ref, est)
    hm = hand_metrics(ref, est, ms)
    check(hm["evaluated_on_onset_matches"] == 2 and hm["accuracy"] == 0.5,
          "hand accuracy compares labels on transcribed matched notes (1/2)")
    check(hm["per_hand"]["L"]["recall"] == 1.0 and hm["per_hand"]["R"]["recall"] == 0.0,
          "per-hand recall reflects gold labels")
    check(_norm_key("B- major") == _norm_key("B-flat major") == "bflat major",
          "music21 flat spelling is equivalent to benchmark key text")
    print(f"RESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed+len(failed)} checks")
    return 0 if not failed else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--pred-prefix", default=DEFAULT_PREFIX)
    parser.add_argument("--split", choices=["all", "dev", "test"], default="all")
    parser.add_argument("--out", type=Path, default=ROOT / "logs" / "web" / "piano_benchmark_v193.json")
    parser.add_argument("--pipeline-label", default="v1.9.3 / API 0.12.3")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    manifest_path = args.manifest if args.manifest.is_absolute() else ROOT / args.manifest
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    kpi = base_eval.load_kpi(ROOT / "kpi.yaml")
    items = []
    for item in manifest["items"]:
        if args.split != "all" and item.get("split") != args.split:
            continue
        folder = ROOT / "曲目" / (args.pred_prefix + item["id"])
        if not (folder / "20_perf_primary.json").exists():
            raise SystemExit(f"missing benchmark prediction folder: {folder}")
        result = evaluate_item(item, folder, kpi, manifest_path.parent)
        items.append(result)
        p, h, r, n = result["performance"], result["hands"], result.get("rhythm") or {}, result.get("notation") or {}
        print(f"{item['id']}: onset F1={p['onset']['f1']:.4f} onset+offset={p['onset_offset']['f1']:.4f} "
              f"handAcc={h['accuracy']:.4f} beatF1={(r.get('beat_f1_70ms') or {}).get('f1')} "
              f"notationOnsetF1={(n.get('onset') or {}).get('f1')}", flush=True)
    report = make_report(manifest, items, args.split, args.pred_prefix)
    report["generatedAt"] = "2026-12-25"
    report["pipelineLabel"] = args.pipeline_label
    out = args.out if args.out.is_absolute() else ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md = out.with_suffix(".md")
    write_markdown(report, md)
    print("wrote", out, "and", md)
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
