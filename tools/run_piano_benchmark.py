#!/usr/bin/env python3
"""Run the current Sonora piano pipeline on the public benchmark clips.

This is intentionally separate from evaluation: predictions are frozen files
under 曲目/<prefix><item id>/; tools/piano_benchmark.py scores them.

Usage (from repo root, real local cache configured like normal jobs):
  .venv\\Scripts\\python.exe tools\\run_piano_benchmark.py
  .venv\\Scripts\\python.exe tools\\piano_benchmark.py --split all \
      --out logs/web/piano_benchmark_v193.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "web"))
import transcribe_job  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=ROOT / "eval/piano_benchmark_v1/manifest.json")
    parser.add_argument("--pred-prefix", default="test_pianobench_v193_")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if not args.pred_prefix.startswith(("test_", "web_")):
        raise SystemExit("prediction prefix must start with test_ or web_")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    for item in manifest["items"]:
        score_id = args.pred_prefix + item["id"]
        folder = ROOT / "曲目" / score_id
        done = folder / "job_result.json"
        if (folder / "60_score_code.json").exists() and not args.force:
            print("skip existing", score_id, flush=True)
            continue
        if folder.exists():
            raise SystemExit(f"refusing to overwrite incomplete benchmark output: {folder} (remove it or choose a new prefix)")
        audio = args.manifest.parent / item["audio"]
        if not audio.is_file():
            raise SystemExit(f"missing benchmark audio: {audio}")
        print("RUN", score_id, audio.name, flush=True)
        result = transcribe_job.transcribe_new_audio(
            audio, title="PianoBench · " + item["shortTitle"],
            artist="Mutopia / Sonora synthetic benchmark", score_id=score_id, mode="piano",
        )
        print("DONE", score_id, "notes", result.get("noteCount"), "runtime", result.get("runtimeSeconds"), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
