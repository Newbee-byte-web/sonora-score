# -*- coding: utf-8 -*-
"""Local, non-destructive audio → score job.

This is the worker behind ``web/bridge_server.py``.  It reuses the existing
clean01 pipeline tools (preprocess → Transkun → Beat This! → quantise →
staff/MIDI → single-file player) for a *new* song folder and writes the player
to ``dist/jobs/<scoreId>.html``.  It never modifies clean01, dist's official
player, or docs/index.html.

The roll uses the same C method the user picked for clean01:
raw Transkun onsets/offsets + CC64 pedal extension, while staff/jianpu use
the quantised score code.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

import soundfile as sf


ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from apply_edits import load_events, tick_to_seconds  # noqa: E402
import build_duration_variants as duration_variants  # noqa: E402


MAX_DURATION_SECONDS = 900.0
ALLOWED_EXTENSIONS = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".oga",
                      ".opus", ".wma", ".aiff", ".aif", ".amr", ".webm", ".mp4"}
TRANSCRIPTION_MODES = ("piano", "general")
PIANO_MODEL_LABEL = "Transkun V2 (pip transkun 2.0.1 default checkpoint)"
GENERAL_MODEL_LABEL = "Basic Pitch (ICASSP 2022 ONNX, instrument-agnostic)"
DRUM_SEPARATION_THRESHOLD = 0.005


class JobError(RuntimeError):
    """A user-facing pipeline failure."""


class JobCancelled(Exception):
    """The user requested cancellation; no score should be published."""


def _exe(name: str) -> Path:
    folder = Path(sys.executable).resolve().parent
    candidates = [folder / (name + ".exe"), folder / name]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise JobError(f"找不到本地可执行文件 {name}（{folder}）")


def new_score_id() -> str:
    return datetime.now().strftime("web_%Y%m%d_%H%M%S") + "_" + secrets.token_hex(2)


def _tail(path: Path, limit: int = 1400) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return text[-limit:].strip()


def _stop_process(proc):
    try:
        proc.terminate()
        try:
            proc.wait(timeout=3)
            return
        except subprocess.TimeoutExpired:
            pass
        proc.kill()
        proc.wait(timeout=3)
    except Exception:
        pass


def _run(name: str, args: list[str], log_path: Path, env: dict[str, str], cancel_event=None):
    """Run a command, append output to the job log, and watch for user cancellation."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with log_path.open("a", encoding="utf-8") as log:
        log.write("\n$ " + " ".join(str(x) for x in args) + "\n")
        log.flush()
        proc = subprocess.Popen(args, cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT, env=env)
        deadline = time.monotonic() + 1800
        while proc.poll() is None:
            if cancel_event is not None and cancel_event.is_set():
                _stop_process(proc)
                log.write("\n[cancelled by user]\n")
                log.flush()
                raise JobCancelled("用户取消了转谱。")
            if time.monotonic() > deadline:
                _stop_process(proc)
                raise JobError(f"{name} 超时（超过 30 分钟），已停止。")
            time.sleep(0.25)
        log.write(f"\n[exit {proc.returncode} · {time.monotonic() - started:.1f}s]\n")
    elapsed = time.monotonic() - started
    if proc.returncode != 0:
        tail = _tail(log_path)
        short = tail.splitlines()[-1] if tail else f"exit {proc.returncode}"
        raise JobError(f"{name} 失败：{short}")
    return elapsed


def _python_tool(name: str) -> list[str]:
    return [sys.executable, str(TOOLS / name)]


def _build_quantized_roll(score: dict, structure: dict, meta: dict, perf: dict) -> dict:
    """Roll in the shape expected by build_duration_variants.build_raw_roll."""
    events = load_events(score)
    notes = []
    for event in sorted(events.values(), key=lambda e: (e["onTick"], e["pitch"], e["eventId"])):
        on_ms = int(round(tick_to_seconds(event["onTick"], structure) * 1000))
        off_ms = int(round(tick_to_seconds(event["onTick"] + event["durTicks"], structure) * 1000))
        notes.append({
            "onMs": on_ms, "offMs": max(off_ms, on_ms + 10), "pitch": int(event["pitch"]),
            "vel": int(event["vel"]), "hand": event.get("hand") or "",
            "eventId": event["eventId"]
        })
    audio_ms = int(round(float(meta["audio"]["duration_s"]) * 1000))
    return {
        "schemaVersion": "2.1", "id": score["id"],
        "title": meta.get("title") or score.get("title") or score["id"],
        "artist": meta.get("artist") or "", "audioFile": "00_audio.wav",
        "source": "60_score_code.json", "durationMs": audio_ms,
        "noteCount": len(notes), "notes": notes,
        "eventIds": [n["eventId"] for n in notes],
    }


def transcribe_new_audio(audio_source: str | Path, *, title: str | None = None,
                         artist: str = "", score_id: str | None = None,
                         log_path: str | Path | None = None, progress=None,
                         cancel_event=None, mode: str = "piano") -> dict:
    """Run the complete pipeline for one uploaded file.

    ``audio_source`` is the uploaded file (the browser normally sends a WAV it
    decoded from a common format).  The original delivered file is preserved in
    the new ``曲目/<scoreId>/00_source.*`` folder; the clean01 assets are never
    touched.  ``progress(stage, percent, label)`` receives coarse, honest phase
    updates (not fake continuous percentages).
    """
    src = Path(audio_source).resolve()
    if not src.is_file():
        raise JobError("找不到上传的音频文件。")
    mode = str(mode or "piano").strip().lower()
    if mode not in TRANSCRIPTION_MODES:
        raise JobError(f"不支持的转谱模式：{mode}")
    score_id = score_id or new_score_id()
    if not (score_id.startswith("web_") or score_id.startswith("test_")):
        # Prevent accidental overwrite of production songs such as clean01.
        raise JobError("新曲目 id 必须以 web_ 或 test_ 开头。")
    folder = ROOT / "曲目" / score_id
    if folder.exists():
        raise JobError(f"曲目目录已存在，未覆盖：{folder}")
    folder.mkdir(parents=False, exist_ok=False)
    log_path = Path(log_path) if log_path else ROOT / "logs" / "web" / "jobs" / f"{score_id}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(
        f"Sonora local transcription job\nscoreId: {score_id}\naudio: {src.name}\nstarted: {datetime.now().isoformat(timespec='seconds')}\n",
        encoding="utf-8",
    )

    def report(stage: str, percent: int, label: str):
        if cancel_event is not None and cancel_event.is_set():
            raise JobCancelled("用户取消了转谱。")
        if progress:
            try:
                progress(stage, int(percent), label)
            except Exception:
                pass
        print(f"[{percent:3d}%] {stage}: {label}", flush=True)

    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    stage_times: dict[str, float] = {}
    started = time.monotonic()
    try:
        report("copy", 3, "正在保存原始音频")
        suffix = src.suffix.lower()
        if suffix not in ALLOWED_EXTENSIONS:
            suffix = ".wav"
        dest = folder / ("00_source" + suffix)
        shutil.copy2(src, dest)
        try:
            info = sf.info(str(dest))
        except Exception as exc:
            raise JobError("无法读取这段音频。请换成 WAV、MP3 或 FLAC 再试。") from exc
        duration = float(info.frames) / float(info.samplerate)
        if duration < 1.0:
            raise JobError("音频短于 1 秒，无法转谱。")
        if duration > MAX_DURATION_SECONDS:
            raise JobError(f"这段音频 {duration:.0f} 秒，超过本机桥接当前 15 分钟上限。请先截取一段再上传。")
        display_title = (title or "").strip()[:80] or Path(src.name).stem[:80] or score_id
        report("preprocess", 8, "预处理音频（44.1 kHz WAV）")
        t0 = time.monotonic()
        _run("预处理", _python_tool("preprocess.py") + [
            "--id", score_id, "--start", "0", "--end", str(round(duration, 6)),
            "--fade-ms", "10", "--title", display_title, "--artist", artist,
            "--why", "full user-uploaded audio; resampled by the local Sonora bridge",
        ], log_path, env, cancel_event=cancel_event)
        stage_times["preprocess"] = round(time.monotonic() - t0, 2)

        general_stage = None
        if mode == "general":
            # General/mixed music first separates drums; if drums are only a
            # tiny part of the energy, the original audio is safer (HDEMUCS can
            # slightly colour solo instruments).  Basic Pitch then transcribes
            # all pitched stems instrument-agnostically.
            report("separate", 22, "HDEMUCS 正在分离鼓点与有音高的声部")
            t0 = time.monotonic()
            _run("HDEMUCS 鼓点分离", _python_tool("separate_stems.py") + ["--id", score_id],
                 log_path, env, cancel_event=cancel_event)
            stage_times["separate"] = round(time.monotonic() - t0, 2)
            stem_meta_path = folder / "30_general_mix.json"
            if not stem_meta_path.exists():
                raise JobError("HDEMUCS 没有写出分离结果。")
            stem_meta = json.loads(stem_meta_path.read_text(encoding="utf-8"))
            drum_share = float(stem_meta.get("sourceEnergyShare", {}).get("drums", 0.0))
            general_audio = "30_general_mix.wav" if drum_share >= DRUM_SEPARATION_THRESHOLD else "00_audio.wav"
            stage_times["general"] = 0.0
            general_stage = {
                "engine": "HDEMUCS + Basic Pitch ONNX",
                "drumEnergyShare": round(drum_share, 6),
                "separatedMix": "30_general_mix.wav",
                "selectedAudio": general_audio,
                "drumSeparationUsed": general_audio == "30_general_mix.wav",
                "sourceEnergyShare": stem_meta.get("sourceEnergyShare", {}),
            }
            report("general", 42, "Basic Pitch 正在识别多乐器与和声旋律")
            t0 = time.monotonic()
            _run("Basic Pitch 通用转谱", _python_tool("basic_pitch_transcribe.py") + [
                "--id", score_id, "--audio", general_audio,
            ], log_path, env, cancel_event=cancel_event)
            stage_times["general"] = round(time.monotonic() - t0, 2)
            engine_label = GENERAL_MODEL_LABEL
            engine_runtime = stage_times.get("separate", 0.0) + stage_times["general"]
        else:
            report("transkun", 22, "Transkun 正在识别钢琴音符")
            t0 = time.monotonic()
            _run("Transkun 转谱", [
                str(_exe("transkun")), str(folder / "00_audio.wav"), str(folder / "20_perf_primary.mid"),
                "--device", "cpu",
            ], log_path, env, cancel_event=cancel_event)
            stage_times["transkun"] = round(time.monotonic() - t0, 2)
            engine_label = PIANO_MODEL_LABEL
            engine_runtime = stage_times["transkun"]
        if not (folder / "20_perf_primary.mid").exists():
            raise JobError("转谱引擎没有写出 MIDI。")
        report("notes", 58, "把演奏 MIDI 转成音符与踏板数据")
        t0 = time.monotonic()
        _run("演奏 MIDI 读取", _python_tool("midi_to_notes.py") + [
            "--id", score_id, "--runtime-seconds", str(engine_runtime), "--device", "cpu",
            "--model", engine_label,
        ], log_path, env, cancel_event=cancel_event)
        stage_times["notes"] = round(time.monotonic() - t0, 2)
        perf = json.loads((folder / "20_perf_primary.json").read_text(encoding="utf-8"))
        if not perf.get("notes"):
            if mode == "general":
                raise JobError("没有识别到有音高的音符。请换一段更清晰、音量更大的音乐。")
            raise JobError("没有识别到音符。请换一段更清晰的钢琴录音。")
        perf["transcriptionMode"] = mode
        (folder / "20_perf_primary.json").write_text(
            json.dumps(perf, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        report("beat", 62, "Beat This! 正在估计节拍")
        t0 = time.monotonic()
        _run("Beat This! 节拍", [
            str(_exe("beat_this")), str(folder / "00_audio.wav"),
            "--output", str(folder / "41_beats.txt"), "--gpu", "-1",
        ], log_path, env, cancel_event=cancel_event)
        stage_times["beat"] = round(time.monotonic() - t0, 2)
        if not (folder / "41_beats.txt").exists():
            raise JobError("Beat This! 没有写出节拍文件。")

        report("structure", 72, "整理节拍、小节与调性")
        _run("结构构建", _python_tool("build_structure.py") + ["--id", score_id], log_path, env, cancel_event=cancel_event)
        report("score", 78, "量化成 PPQ 480 的谱面")
        _run("谱面量化", _python_tool("build_score.py") + ["--id", score_id], log_path, env, cancel_event=cancel_event)
        score = json.loads((folder / "60_score_code.json").read_text(encoding="utf-8"))
        if not score.get("noteCount"):
            raise JobError("量化后没有音符，未生成页面。")

        report("roll", 82, "按识别的原始音符时长生成卷帘" if mode == "general"
               else "按 C 方案生成卷帘时长（原始时长 + 踏板延音）")
        structure = json.loads((folder / "41_structure.json").read_text(encoding="utf-8"))
        meta = json.loads((folder / "00_meta.json").read_text(encoding="utf-8"))
        qmap = json.loads((folder / "60_quantize_map.json").read_text(encoding="utf-8"))
        quantized_roll = _build_quantized_roll(score, structure, meta, perf)
        raw_roll = duration_variants.build_raw_roll(quantized_roll, perf, qmap)
        if mode == "general":
            pedal_roll = raw_roll
            pedal_roll["durationMode"] = "general-raw"
            pedal_roll["source"] = "Basic Pitch note durations (general mode, no sustain pedal)"
            pedal_stats = {"pedalIntervalsRaw": 0, "pedalIntervalsMerged": 0,
                           "notesExtended": 0, "extendedClippedBySamePitchRestamp": 0}
        else:
            pedal_roll, pedal_stats = duration_variants.build_pedal_roll(raw_roll, perf)
        # The player assumes notes end at or before its duration.  A pedal tail
        # may be a few milliseconds past the container's duration.
        audio_ms = int(round(duration * 1000))
        max_end = max((int(n["offMs"]) for n in pedal_roll["notes"]), default=audio_ms)
        pedal_roll["durationMs"] = max(audio_ms, max_end)
        for name, data in (("60_roll_quantized_A.json", quantized_roll),
                           ("61_roll_raw.json", raw_roll),
                           ("61_roll_pedal.json", pedal_roll),
                           ("60_roll.json", pedal_roll)):
            (folder / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        report("staff", 86, "绘制五线谱")
        t0 = time.monotonic()
        _run("五线谱构建", _python_tool("build_staff.py") + ["--id", score_id], log_path, env, cancel_event=cancel_event)
        stage_times["staff"] = round(time.monotonic() - t0, 2)
        report("midi", 92, "导出谱面 MIDI")
        _run("MIDI 导出", _python_tool("export_midi.py") + ["--id", score_id], log_path, env, cancel_event=cancel_event)

        report("page", 95, "生成单文件跟弹页")
        out_html = ROOT / "dist" / "jobs" / f"{score_id}.html"
        out_html.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.monotonic()
        _run("跟弹页构建", _python_tool("build_page.py") + [
            "--id", score_id, "--out", str(out_html), "--midi-filename", f"Sonora_{score_id}_score.mid",
        ], log_path, env, cancel_event=cancel_event)
        stage_times["page"] = round(time.monotonic() - t0, 2)
        export_log = json.loads((folder / "60_export_log.json").read_text(encoding="utf-8"))
        out_midi = out_html.with_suffix(".mid")

        report("done", 100, "转谱完成")
        result = {
            "scoreId": score_id, "title": display_title, "artist": artist,
            "durationSec": round(duration, 3), "noteCount": int(score["noteCount"]),
            "measureCount": int(score["measureCount"]), "bpm": score["bpm"], "key": score["key"],
            "keySig": score.get("keySig", ""),
            "playerUrl": f"../dist/jobs/{out_html.name}",
            "midiUrl": f"../dist/jobs/{out_midi.name}",
            "buildId": export_log.get("buildId"), "htmlBytes": out_html.stat().st_size,
            "midiBytes": out_midi.stat().st_size, "createdAt": datetime.now().isoformat(timespec="seconds"),
            "durationMode": "raw+pedal", "pedalExtensionStats": pedal_stats,
            "transcriptionMode": mode, "transcriptionEngine": engine_label,
            "stageSeconds": stage_times, "runtimeSeconds": round(time.monotonic() - started, 2),
            "log": str(log_path.relative_to(ROOT)).replace("\\", "/"),
        }
        if general_stage is not None:
            result["general"] = general_stage
            result["durationMode"] = "general-raw"
        (folder / "job_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return result
    except JobCancelled as exc:
        with log_path.open("a", encoding="utf-8") as log:
            log.write("\n[JobCancelled] " + str(exc) + "\n")
        raise
    except JobError as exc:
        with log_path.open("a", encoding="utf-8") as log:
            log.write("\n[JobError] " + str(exc) + "\n")
        raise
    except Exception as exc:
        with log_path.open("a", encoding="utf-8") as log:
            log.write("\n" + traceback.format_exc() + "\n")
        raise JobError(f"内部错误：{exc}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description="Run one non-destructive local transcription job.")
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--title", default=None)
    parser.add_argument("--artist", default="")
    parser.add_argument("--id", default=None)
    parser.add_argument("--log", type=Path, default=None)
    args = parser.parse_args()
    try:
        result = transcribe_new_audio(args.audio, title=args.title, artist=args.artist,
                                      score_id=args.id, log_path=args.log)
    except JobError as exc:
        print("JOB FAILED:", exc, file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
