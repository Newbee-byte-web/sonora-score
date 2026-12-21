#!/usr/bin/env python3
"""P1 note-level evaluation for 跟弹学习页_v2.

Examples (run from the project root with the venv Python):
    .venv\\Scripts\\python.exe tools\\eval.py --self-test
    .venv\\Scripts\\python.exe tools\\eval.py --split dev
    .venv\\Scripts\\python.exe tools\\eval.py --split test --out eval\\report_test.json
    .venv\\Scripts\\python.exe tools\\eval.py --pred a.json --gold b.json --id adhoc

Only the metrics in kpi.yaml are used:
  onset F1        pitch same + |onset error| <= 50 ms, offsets ignored
  onset+offset F1 same plus |offset error| <= max(50 ms, 20% * reference duration)
Matched with mir_eval.transcription.precision_recall_f1_overlap (one-to-one).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import warnings
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import yaml


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_KPI = ROOT / "kpi.yaml"
DEFAULT_MANIFEST = ROOT / "eval" / "gold_manifest.json"
DEFAULT_OUT = ROOT / "eval" / "report.json"


def load_kpi(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict) or "metrics" not in data:
        raise ValueError(f"kpi.yaml is missing 'metrics': {path}")
    return data


def _load_json_notes(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    raw = data["notes"] if isinstance(data, dict) else data
    if not isinstance(raw, list):
        raise ValueError(f"notes must be a list in {path}")
    notes: list[dict[str, Any]] = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"note #{i} is not an object in {path}")
        try:
            pitch = float(item["pitch"])
            onset = float(item["onset_s"])
            offset = float(item["offset_s"])
        except KeyError as exc:
            raise ValueError(f"note #{i} missing field {exc} in {path}") from exc
        if offset <= onset:
            raise ValueError(f"note #{i} has offset <= onset in {path}: {item}")
        notes.append({"pitch": pitch, "onset_s": onset, "offset_s": offset,
                      "velocity": item.get("velocity")})
    return sorted(notes, key=lambda n: (n["onset_s"], n["pitch"], n["offset_s"]))


def _load_midi_notes(path: Path) -> list[dict[str, Any]]:
    import mido

    midi = mido.MidiFile(str(path))
    # Iterating a MidiFile yields messages with .time in seconds (mido handles tempo).
    active: dict[tuple[int, int], deque] = defaultdict(deque)
    notes: list[dict[str, Any]] = []
    t = 0.0
    for msg in midi:
        # When iterating a MidiFile, msg.time is a *delta* in seconds (tempo-aware).
        t += float(msg.time)
        key = (getattr(msg, "channel", 0), getattr(msg, "note", 0))
        if msg.type == "note_on" and msg.velocity > 0:
            active[key].append((t, int(msg.velocity)))
        elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
            if active[key]:
                start, vel = active[key].popleft()
                if t > start:
                    notes.append({"pitch": float(key[1]), "onset_s": start,
                                  "offset_s": t, "velocity": vel})
    return sorted(notes, key=lambda n: (n["onset_s"], n["pitch"], n["offset_s"]))


def load_notes(path: Path) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix == ".json":
        return _load_json_notes(path)
    if suffix in (".mid", ".midi"):
        return _load_midi_notes(path)
    raise ValueError(f"unsupported notes file (use .json/.mid/.midi): {path}")


def _to_arrays(notes: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray]:
    if not notes:
        return np.zeros((0, 2), dtype=float), np.zeros((0,), dtype=float)
    intervals = np.asarray([[n["onset_s"], n["offset_s"]] for n in notes], dtype=float)
    midi = np.asarray([n["pitch"] for n in notes], dtype=float)
    import mir_eval

    return intervals, np.asarray(mir_eval.util.midi_to_hz(midi), dtype=float)


def _prf(ref_int: np.ndarray, ref_hz: np.ndarray, est_int: np.ndarray,
         est_hz: np.ndarray, *, onset_tol: float, pitch_tol: float,
         offset_ratio: float | None, offset_min_tol: float) -> dict[str, float]:
    import mir_eval

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        p, r, f1, _overlap = mir_eval.transcription.precision_recall_f1_overlap(
            ref_int, ref_hz, est_int, est_hz,
            onset_tolerance=onset_tol,
            pitch_tolerance=pitch_tol,
            offset_ratio=offset_ratio,
            offset_min_tolerance=offset_min_tol,
        )
    return {"precision": float(p), "recall": float(r), "f1": float(f1)}


def _match_count(ref_int: np.ndarray, ref_hz: np.ndarray, est_int: np.ndarray,
                 est_hz: np.ndarray, *, onset_tol: float, pitch_tol: float,
                 offset_ratio: float | None, offset_min_tol: float) -> int:
    import mir_eval

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        matches = mir_eval.transcription.match_notes(
            ref_int, ref_hz, est_int, est_hz,
            onset_tolerance=onset_tol,
            pitch_tolerance=pitch_tol,
            offset_ratio=offset_ratio,
            offset_min_tolerance=offset_min_tol,
        )
    return int(len(matches))


def evaluate(reference: list[dict[str, Any]], prediction: list[dict[str, Any]],
             kpi: dict[str, Any]) -> dict[str, Any]:
    """Return the two note-level metric groups plus counts."""
    cfg_on = kpi["metrics"]["onset_f1"]
    cfg_oo = kpi["metrics"]["onset_offset_f1"]
    ref_int, ref_hz = _to_arrays(reference)
    est_int, est_hz = _to_arrays(prediction)

    onset = _prf(ref_int, ref_hz, est_int, est_hz,
                 onset_tol=float(cfg_on["onset_tolerance_s"]),
                 pitch_tol=float(cfg_on["pitch_tolerance_cents"]),
                 offset_ratio=None,
                 offset_min_tol=float(cfg_on["offset_min_tolerance_s"]))
    both = _prf(ref_int, ref_hz, est_int, est_hz,
                onset_tol=float(cfg_oo["onset_tolerance_s"]),
                pitch_tol=float(cfg_oo["pitch_tolerance_cents"]),
                offset_ratio=float(cfg_oo["offset_ratio"]),
                offset_min_tol=float(cfg_oo["offset_min_tolerance_s"]))

    return {
        "n_ref": len(reference),
        "n_pred": len(prediction),
        "n_match_onset": _match_count(
            ref_int, ref_hz, est_int, est_hz,
            onset_tol=float(cfg_on["onset_tolerance_s"]),
            pitch_tol=float(cfg_on["pitch_tolerance_cents"]),
            offset_ratio=None,
            offset_min_tol=float(cfg_on["offset_min_tolerance_s"]),
        ),
        "n_match_onset_offset": _match_count(
            ref_int, ref_hz, est_int, est_hz,
            onset_tol=float(cfg_oo["onset_tolerance_s"]),
            pitch_tol=float(cfg_oo["pitch_tolerance_cents"]),
            offset_ratio=float(cfg_oo["offset_ratio"]),
            offset_min_tol=float(cfg_oo["offset_min_tolerance_s"]),
        ),
        "onset": onset,
        "onset_offset": both,
    }


def _mean(values: list[float]) -> float | None:
    return float(np.mean(values)) if values else None


def summarize(items: list[dict[str, Any]], *, bootstrap: int = 1000,
              seed: int = 0) -> dict[str, Any]:
    """Macro mean over evaluated clips; clip-level bootstrap CI when >=2 clips."""
    groups = ("onset", "onset_offset")
    summary: dict[str, Any] = {
        "n_items": len(items),
        "n_ref_total": sum(it["n_ref"] for it in items),
        "n_pred_total": sum(it["n_pred"] for it in items),
        "macro": {},
        "ci95": None,
        "ci_method": None,
    }
    for g in groups:
        summary["macro"][g] = {
            k: _mean([it[g][k] for it in items])
            for k in ("precision", "recall", "f1")
        }
    if len(items) >= 2 and bootstrap > 0:
        rng = np.random.default_rng(seed)
        idx = rng.integers(0, len(items), size=(bootstrap, len(items)))
        ci: dict[str, Any] = {}
        for g in groups:
            ci[g] = {}
            for k in ("precision", "recall", "f1"):
                values = np.asarray([it[g][k] for it in items], dtype=float)
                boot = values[idx].mean(axis=1)
                ci[g][k] = [float(np.percentile(boot, 2.5)),
                            float(np.percentile(boot, 97.5))]
        summary["ci95"] = ci
        summary["ci_method"] = (
            f"clip-level bootstrap, {bootstrap} resamples, seed {seed}; "
            "too few clips for a reliable CI"
        )
    return summary


def _resolve(p: str | None) -> Path | None:
    if not p:
        return None
    path = Path(p)
    return path if path.is_absolute() else (ROOT / path)


def _select_items(manifest: dict[str, Any], split: str) -> list[dict[str, Any]]:
    items = manifest.get("items", [])
    return [it for it in items if split == "all" or it.get("split") == split]


def run_manifest(manifest_path: Path, kpi: dict[str, Any], split: str,
                 *, pred_override: str | None = None) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    evaluated: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for it in _select_items(manifest, split):
        iid = it.get("id", "?")
        gold_path = _resolve(it.get("gold_performance"))
        if gold_path is None or not gold_path.exists():
            skipped.append({"id": iid, "reason": "no gold_performance file yet"})
            continue
        pred_path = _resolve(pred_override or it.get("prediction")
                             or f"曲目/{iid}/20_perf_primary.json")
        if pred_path is None or not pred_path.exists():
            skipped.append({"id": iid, "reason": f"prediction not found: {pred_path}"})
            continue
        ref = load_notes(gold_path)
        est = load_notes(pred_path)
        metrics = evaluate(ref, est, kpi)
        metrics.update({"id": iid, "split": it.get("split"),
                        "category": it.get("category"), "title": it.get("title")})
        evaluated.append(metrics)
    report = {
        "schemaVersion": "2.1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "split": split,
        "kpi_version": str(kpi.get("schema_version", "")),
        "manifest": str(manifest_path.relative_to(ROOT)) if manifest_path.is_relative_to(ROOT) else str(manifest_path),
        "items": evaluated,
        "skipped": skipped,
        "summary": summarize(evaluated),
    }
    return report


def write_report(report: dict[str, Any], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    csv_path = out_path.with_suffix(".csv")
    columns = ["id", "split", "category", "n_ref", "n_pred",
               "n_match_onset", "n_match_onset_offset",
               "onset_precision", "onset_recall", "onset_f1",
               "onset_offset_precision", "onset_offset_recall", "onset_offset_f1"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns)
        writer.writeheader()
        for it in report["items"]:
            writer.writerow({
                "id": it.get("id"), "split": it.get("split"),
                "category": it.get("category"),
                "n_ref": it["n_ref"], "n_pred": it["n_pred"],
                "n_match_onset": it["n_match_onset"],
                "n_match_onset_offset": it["n_match_onset_offset"],
                "onset_precision": f"{it['onset']['precision']:.6f}",
                "onset_recall": f"{it['onset']['recall']:.6f}",
                "onset_f1": f"{it['onset']['f1']:.6f}",
                "onset_offset_precision": f"{it['onset_offset']['precision']:.6f}",
                "onset_offset_recall": f"{it['onset_offset']['recall']:.6f}",
                "onset_offset_f1": f"{it['onset_offset']['f1']:.6f}",
            })


def print_report(report: dict[str, Any]) -> None:
    print(f"split={report['split']}  evaluated={len(report['items'])}  skipped={len(report['skipped'])}")
    for it in report["items"]:
        print(f"  {it['id']:<12} n_ref={it['n_ref']:>5} n_pred={it['n_pred']:>5} "
              f"onset F1={it['onset']['f1']:.4f}  onset+offset F1={it['onset_offset']['f1']:.4f}")
    for s in report["skipped"]:
        print(f"  [SKIP] {s['id']}: {s['reason']}")
    sm = report["summary"]
    print(f"  evaluated clips: {sm['n_items']}; ref notes: {sm['n_ref_total']}; pred notes: {sm['n_pred_total']}")
    if sm["n_items"]:
        for g in ("onset", "onset_offset"):
            m = sm["macro"][g]
            print(f"  macro {g}: P={m['precision']:.4f} R={m['recall']:.4f} F1={m['f1']:.4f}")
    if sm["ci95"]:
        for g in ("onset", "onset_offset"):
            lo, hi = sm["ci95"][g]["f1"]
            print(f"  CI95 {g} F1: [{lo:.4f}, {hi:.4f}]  ({sm['ci_method']})")
    else:
        print("  CI95: not computed (needs >=2 evaluated clips)")


def _shifted(base: list[dict[str, Any]], *, d_onset: float = 0.0,
             d_offset: float = 0.0, d_pitch: float = 0.0,
             extra: bool = False) -> list[dict[str, Any]]:
    out = [{"pitch": n["pitch"] + d_pitch,
            "onset_s": n["onset_s"] + d_onset,
            "offset_s": n["offset_s"] + d_offset,
            "velocity": n.get("velocity")} for n in base]
    if extra:
        out.append({"pitch": 72.0, "onset_s": 5.0, "offset_s": 6.0, "velocity": 50})
    return out


def self_test(kpi: dict[str, Any]) -> int:
    """Self-test the metric implementation without needing gold audio."""
    base = [
        {"pitch": 60.0, "onset_s": 1.0, "offset_s": 2.0, "velocity": 80},
        {"pitch": 64.0, "onset_s": 2.0, "offset_s": 3.0, "velocity": 80},
        {"pitch": 67.0, "onset_s": 3.0, "offset_s": 4.0, "velocity": 80},
    ]
    ok = True

    def check(name: str, condition: bool, detail: str = "") -> None:
        nonlocal ok
        print(f"[{'PASS' if condition else 'FAIL'}] {name}{(' — ' + detail) if detail else ''}")
        ok = ok and condition

    same = evaluate(base, base, kpi)
    check("prediction == gold -> onset F1 = 1", abs(same["onset"]["f1"] - 1.0) < 1e-9,
          str(same["onset"]))
    check("prediction == gold -> onset+offset F1 = 1",
          abs(same["onset_offset"]["f1"] - 1.0) < 1e-9, str(same["onset_offset"]))

    shifted = evaluate(base, _shifted(base, d_onset=0.1), kpi)
    check("onset shifted 100 ms -> onset F1 drops to 0", shifted["onset"]["f1"] == 0.0,
          str(shifted["onset"]["f1"]))

    no_off = evaluate(base, _shifted(base, d_offset=-0.7), kpi)
    check("offset wrong only -> onset F1 stays 1", abs(no_off["onset"]["f1"] - 1.0) < 1e-9,
          str(no_off["onset"]["f1"]))
    check("offset wrong only -> onset+offset F1 drops to 0",
          no_off["onset_offset"]["f1"] == 0.0, str(no_off["onset_offset"]["f1"]))

    wrong_pitch = evaluate(base, _shifted(base, d_pitch=1.0), kpi)
    check("pitch +1 semitone -> both F1 = 0",
          wrong_pitch["onset"]["f1"] == 0.0 and wrong_pitch["onset_offset"]["f1"] == 0.0)

    extra = evaluate(base, _shifted(base, extra=True), kpi)
    check("one extra prediction -> recall stays 1 and precision < 1",
          extra["onset"]["recall"] == 1.0 and extra["onset"]["precision"] < 1.0,
          str(extra["onset"]))

    missing = evaluate(base, base[:-1], kpi)
    check("one missing prediction -> precision stays 1 and recall < 1",
          missing["onset"]["precision"] == 1.0 and missing["onset"]["recall"] < 1.0,
          str(missing["onset"]))

    print("\nSELFTEST: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate piano note transcription (mir_eval).")
    parser.add_argument("--kpi", type=Path, default=DEFAULT_KPI)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--split", choices=["dev", "test", "all"], default="all")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--pred", type=Path, help="single prediction JSON/MIDI (with --gold)")
    parser.add_argument("--gold", type=Path, help="single gold JSON/MIDI (with --pred)")
    parser.add_argument("--id", default="adhoc")
    parser.add_argument("--bootstrap", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--no-write", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)

    kpi = load_kpi(args.kpi)

    if args.self_test:
        return self_test(kpi)

    if args.pred or args.gold:
        if not (args.pred and args.gold):
            parser.error("--pred and --gold must be given together")
        if not args.pred.exists() or not args.gold.exists():
            parser.error("--pred or --gold file does not exist")
        report = {
            "schemaVersion": "2.1",
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "split": "adhoc",
            "kpi_version": str(kpi.get("schema_version", "")),
            "items": [{"id": args.id, "split": "adhoc", "category": None,
                        **evaluate(load_notes(args.gold), load_notes(args.pred), kpi)}],
            "skipped": [],
            "summary": {},
        }
        report["summary"] = summarize(report["items"], bootstrap=args.bootstrap, seed=args.seed)
    else:
        report = run_manifest(args.manifest, kpi, args.split)
        report["summary"] = summarize(report["items"], bootstrap=args.bootstrap, seed=args.seed)

    print_report(report)
    if not args.no_write:
        write_report(report, args.out)
        print(f"\nwrote {args.out} and {args.out.with_suffix('.csv')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
