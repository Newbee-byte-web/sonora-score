# -*- coding: utf-8 -*-
"""Fast regression checks for the general transcription and guitar mode validation fixes.

No model inference: builds a synthetic short-clip folder, runs build_structure.py
twice (irregular and regular Beat This! beat positions), checks the 4/4 fallback
and removes the test folder.  Also verifies that an unknown transcription mode is
rejected before any job folder is created.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"

passed = 0
failed: list[str] = []


def check(condition: bool, label: str) -> None:
    global passed
    if condition:
        passed += 1
        print(f"[PASS] {label}", flush=True)
    else:
        failed.append(label)
        print(f"[FAIL] {label}", flush=True)


def main() -> int:
    nonce = str(time.time_ns())
    score_id = f"test_structure_fallback_{nonce}"
    folder = ROOT / "曲目" / score_id
    folder.mkdir(parents=False, exist_ok=False)
    try:
        notes = [{"pitch": p, "onset_s": i * 0.5, "offset_s": i * 0.5 + 0.4, "velocity": 80}
                 for i, p in enumerate([60, 62, 64, 65, 67, 65, 64, 62])]
        payload = {
            "schemaVersion": "2.1", "id": score_id, "title": "irregular-beat regression",
            "audio": "00_audio.wav", "model": "test", "device": "cpu",
            "audioDurationSeconds": 5.333, "pedalExtensionApplied": False,
            "noteCount": len(notes), "notes": notes, "pedal": [],
        }
        (folder / "20_perf_primary.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        irregular = "0.02 1\n0.58 1\n1.1 1\n1.68 1\n2.04 2\n2.2 3\n2.38 4\n2.56 5\n"
        (folder / "41_beats.txt").write_text(irregular, encoding="utf-8")
        run = subprocess.run([sys.executable, str(TOOLS / "build_structure.py"), "--id", score_id],
                             cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
        check(run.returncode == 0, "short non-piano beat positions >4 no longer abort build_structure")
        if run.returncode == 0:
            structure = json.loads((folder / "41_structure.json").read_text(encoding="utf-8"))
            check(structure["timeSig"] == [4, 4], "irregular Beat This! output falls back to an approximate 4/4 grid")
            check("irregular" in structure["timeSignatureSource"] and "fallback" in structure["timeSignatureSource"],
                  "fallback time signature is explicitly marked approximate in structure metadata")
            check(len(structure["measures"]) >= 1 and structure["scoreEndS"] >= payload["audioDurationSeconds"],
                  "fallback grid still covers the whole short clip with at least one measure")
        regular = "0.02 1\n0.58 2\n1.10 3\n1.68 4\n2.04 1\n2.60 2\n3.10 3\n3.68 4\n"
        (folder / "41_beats.txt").write_text(regular, encoding="utf-8")
        run2 = subprocess.run([sys.executable, str(TOOLS / "build_structure.py"), "--id", score_id],
                              cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
        regular_structure = json.loads((folder / "41_structure.json").read_text(encoding="utf-8"))
        check(run2.returncode == 0 and "repeating" in regular_structure["timeSignatureSource"],
              "normal repeating 1..4 Beat This! meter path is unchanged")

        if str(ROOT / "web") not in sys.path:
            sys.path.insert(0, str(ROOT / "web"))
        import transcribe_job  # noqa: E402
        rejected = False
        rejected_id = f"test_invalid_mode_{nonce}"
        try:
            transcribe_job.transcribe_new_audio(ROOT / "logs" / "web" / "Bridge E2E 15s.wav",
                                                score_id=rejected_id, mode="kazoo")
        except transcribe_job.JobError as exc:
            rejected = "不支持的转谱模式" in str(exc)
        check(rejected and not (ROOT / "曲目" / rejected_id).exists(),
              "unknown transcription mode is rejected before creating a job folder")
    finally:
        if folder.exists():
            shutil.rmtree(folder)
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    if failed:
        print("FAILED:")
        for item in failed:
            print(" -", item)
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
