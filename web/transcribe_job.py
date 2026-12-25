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
import math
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


MAX_DURATION_SECONDS = 600.0
ALLOWED_EXTENSIONS = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".oga",
                      ".opus", ".wma", ".aiff", ".aif", ".amr", ".webm", ".mp4"}
TRANSCRIPTION_MODES = ("piano", "guitar")
PIANO_MODEL_LABEL = "Transkun V2 (pip transkun 2.0.1 default checkpoint)"
GUITAR_MODEL_LABEL = "SynthTab TabCNNx4 (GuitarSet-finetuned) + Basic Pitch onset helper"
MIXED_GUITAR_MODEL_LABEL = "HTDemucs_6s + guitar-tuned Basic Pitch ONNX + TabSampler string/fret decoder"


def portable_profile() -> str:
    """Return the optional distribution profile ('' in the full source tree)."""
    return os.environ.get("SONORA_PORTABLE_PROFILE", "").strip().lower()


class JobError(RuntimeError):
    """A user-facing pipeline failure."""


class JobCancelled(Exception):
    """The user requested cancellation; no score should be published."""


def explain_job_failure(message: str, stage: str = "", mode: str = "piano") -> dict:
    """Turn a pipeline error into a clear, task-specific explanation for the UI.

    The raw error stays on the job as ``error``; this adds a stable code, a
    user-facing title, one concrete next step, and (when appropriate) a
    suggested fallback mode.  It intentionally does not invent a confidence
    score or hide the original message.
    """
    text = str(message or "").strip()
    low = text.lower()
    general = mode in ("general", "guitar")

    def result(code: str, title: str, hint: str, suggested_mode: str | None = None) -> dict:
        return {"code": code, "title": title, "hint": hint,
                "stage": stage or "unknown", "suggestedMode": suggested_mode}

    if "没有识别到有音高的音符" in text or "没有识别到音符" in text:
        hint = ("吉他模式会按高置信度阈值过滤和声泛音等杂音。请在这个吉他工作区换一段以吉他为主、音量更大、旋律更清晰的 15–60 秒片段。"
                "钢琴与吉他工作区相互独立，不会自动改用另一个模式；如果文件其实是钢琴，请回到工作台入口进入钢琴工作区重新上传。") if general else (
                "请在这个钢琴工作区换一段更清晰、音量更大的钢琴录音。钢琴与吉他工作区相互独立，不会自动改用另一个模式；如果文件其实是吉他，请回到工作台入口进入吉他工作区重新上传。")
        return result("no_pitched_notes", "没有识别到有音高的声部", hint, None)
    if "htdemucs_6s" in low or "demucs" in low or "hdemucs" in low:
        return result(
            "separation_failed", "吉他六轨分离没有完成",
            "吉他模式用 Demucs HTDemucs_6s 分出独立 guitar 轨，再过滤其它轨串音。"
            "先到转谱引擎页确认“吉他六线谱”已就绪并补全 HTDemucs_6s 权重；查看最近转谱日志；"
            "如仍失败，请在吉他工作区保留草稿后重试；不会自动切换到钢琴模式。",
            None,
        )
    if "basic pitch" in low:
        return result(
            "general_pitch_failed" if mode == "general" else "guitar_pitch_failed",
            "Basic Pitch 没有完成吉他音高识别",
            "先查看最近转谱日志确认失败原因；在这个吉他工作区换一段 15–60 秒、以吉他为主的清晰片段重试。",
            None,
        )
    if "transkun" in low or "钢琴音符" in text:
        return result(
            "piano_pitch_failed", "Transkun 没有完成钢琴识别",
            "先查看最近转谱日志；在这个钢琴工作区换一段更清晰的钢琴录音再试。钢琴工作区不会改用吉他模式。",
            None,
        )
    if "beat this" in low or "节拍" in text:
        return result(
            "beat_failed", "节拍估计没有完成",
            "先保留草稿再试一次，并查看最近转谱日志。如果连续失败，换一段鼓点或拍点更清楚的片段。",
        )
    if "音频短于 1 秒" in text:
        return result("audio_too_short", "音频太短", "请换一段至少 1 秒的录音；15–60 秒通常最容易判断转谱效果。")
    if "超过" in text and ("10 分钟" in text or "上限" in text):
        return result("audio_too_long", "音频超过本机 10 分钟上限",
                      "先用其他软件截取 15–60 秒的片段，再上传试听。")
    if "无法读取这段音频" in text:
        return result("unreadable_audio", "无法读取这段音频",
                      "请转成 WAV、MP3 或 FLAC 后重试；尽量使用常见编码与正常音量，不要上传空文件。")
    if "量化后没有音符" in text:
        return result("quantize_empty", "量化后没有可用的谱面音符",
                      "换一段节奏更清楚、演奏更完整的片段，再在吉他工作区重试；不会改用钢琴模式。",
                      None)
    if "midi 导出" in low or "unicodeencodeerror" in low:
        return result("midi_export_failed", "谱面 MIDI 导出失败",
                      "请保留草稿并查看最近转谱日志；这是导出阶段，不是识别阶段失败。可以再试一次。")
    if any(name in text for name in ("结构构建", "谱面量化", "五线谱构建", "跟弹页构建")):
        return result("score_build_failed", "谱面整理阶段没有完成",
                      "识别已经走到成谱阶段。请查看最近转谱日志；可以换一段更短、节拍更稳定的片段再试。")
    if "内部错误" in text:
        return result("internal_error", "转谱遇到了内部错误",
                      "请查看最近转谱日志并再试一次；如果问题重复出现，把这回的日志或任务 ID 提供给开发者。")
    return result("transcription_failed", "转谱没有完成",
                  "请查看最近转谱日志，保留草稿后再试一次；也可以先用 15–60 秒的清晰片段验证。",
                  None)


def build_rhythm_report(structure: dict) -> dict:
    """Summarise what Beat This! was able to infer without overstating certainty."""
    source = str(structure.get("timeSignatureSource") or "")
    low = source.lower()
    warnings = []
    if "irregular" in low:
        status = "irregular_fallback_4_4"
        warnings.append({
            "code": "irregular_meter_fallback",
            "title": "拍位不规则，已回退到近似 4/4",
            "detail": "Beat This! 给出的拍位标签不连续。系统保留了谱面，但小节线、节奏和 BPM 可能错位，请重点对照原音频。",
        })
        used_fallback = True
    elif "not consistently repeating" in low or "4/4 grid from its max position" in low:
        status = "approximate_meter"
        warnings.append({
            "code": "approximate_meter",
            "title": "整曲拍位并非始终规律，拍号是近似结果",
            "detail": "Beat This! 的拍位标签没有整曲重复；系统按已观察到的拍位生成 4/4 网格，小节线可能偏移。",
        })
        used_fallback = True
    else:
        status = "regular"
        used_fallback = False
    inferred = structure.get("inferredBeats")
    return {
        "status": status,
        "isRegular": status == "regular",
        "usedFallback4": used_fallback,
        "timeSignature": structure.get("timeSignature") or "",
        "timeSignatureSource": source,
        "sourceModel": structure.get("sourceBeatModel") or "Beat This!",
        "observedBeatCount": int(structure.get("observedBeatCount") or 0),
        "inferredBeatCount": len(inferred) if isinstance(inferred, list) else 0,
        "pickupBeats": int(structure.get("pickupBeats") or 0),
        "extendedBeyondAudio": structure.get("extendedBeyondAudio"),
        "warnings": warnings,
    }


def _exe(name: str) -> Path:
    folder = Path(sys.executable).resolve().parent
    candidates = [folder / (name + ".exe"), folder / name]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise JobError(f"找不到本地可执行文件 {name}（{folder}）")


def _tool_command(name: str, args: list[str]) -> list[str]:
    """Run a console tool via an adjacent launcher, or via its Python module.

    A copied offline Python runtime has no pip-generated absolute-path
    ``Scripts/*.exe`` wrappers.  Calling the same installed entry points with
    ``sys.executable -c`` keeps the package relocatable (also used on POSIX).
    """
    if portable_profile() != "piano":
        try:
            return [str(_exe(name)), *args]
        except JobError:
            pass
    entry_points = {
        "transkun": ("transkun.transcribe", "main"),
        "beat_this": ("beat_this.cli", "main"),
    }
    if name not in entry_points:
        raise JobError(f"找不到本地可执行文件 {name}")
    module, func = entry_points[name]
    code = f"import sys; sys.argv[0]={name!r}; from {module} import {func}; raise SystemExit({func}())"
    return [sys.executable, "-c", code, *args]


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
    guitar_meta = dict(score.get("guitar") or {})
    positions = {str(p["eventId"]): p for p in guitar_meta.get("positions", [])}
    ornaments = score.get("ornaments") or {}
    notes = []
    for event in sorted(events.values(), key=lambda e: (e["onTick"], e["pitch"], e["eventId"])):
        on_ms = int(round(tick_to_seconds(event["onTick"], structure) * 1000))
        off_ms = int(round(tick_to_seconds(event["onTick"] + event["durTicks"], structure) * 1000))
        note = {
            "onMs": on_ms, "offMs": max(off_ms, on_ms + 10), "pitch": int(event["pitch"]),
            "vel": int(event["vel"]), "hand": event.get("hand") or "",
            "eventId": event["eventId"]
        }
        ornament = ornaments.get(event["eventId"])
        if isinstance(ornament, dict) and ornament.get("kind"):
            note["ornament"] = dict(ornament)
        position = positions.get(str(event["eventId"]))
        if position is not None:
            note.update({
                "string": int(position["string"]), "fret": int(position["fret"]),
                "stringNumber": int(position["stringNumber"]),
                "positionPosterior": float(position.get("positionPosterior") or 0.0),
                "confidence": float(position.get("confidence") or 0.0),
                "alternatives": position.get("alternatives") or [],
            })
        notes.append(note)
    audio_ms = int(round(float(meta["audio"]["duration_s"]) * 1000))
    roll = {
        "schemaVersion": "2.1", "id": score["id"],
        "title": meta.get("title") or score.get("title") or score["id"],
        "artist": meta.get("artist") or "", "audioFile": "00_audio.wav",
        "source": "60_score_code.json", "durationMs": audio_ms,
        "noteCount": len(notes), "notes": notes,
        "eventIds": [n["eventId"] for n in notes],
    }
    if score.get("transcriptionMode") != "guitar" and score.get("handAssignment"):
        roll["handAssignment"] = score["handAssignment"]
    if score.get("transcriptionMode") == "guitar":
        roll["transcriptionMode"] = "guitar"
        roll["guitar"] = {k: v for k, v in guitar_meta.items() if k != "positions"}
    return roll


def transcribe_new_audio(audio_source: str | Path, *, title: str | None = None,
                         artist: str = "", score_id: str | None = None,
                         log_path: str | Path | None = None, progress=None,
                         cancel_event=None, mode: str = "piano",
                         start_seconds: float | None = None,
                         end_seconds: float | None = None) -> dict:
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
    if portable_profile() == "piano" and mode != "piano":
        raise JobError("这是离线钢琴便携包，只包含钢琴转谱引擎。吉他转谱请使用完整版。")
    score_id = score_id or new_score_id()
    if not (score_id.startswith("web_") or score_id.startswith("test_")):
        # Prevent accidental overwrite of production songs such as clean01.
        raise JobError("新曲目 id 必须以 web_ 或 test_ 开头。")
    folder = ROOT / "曲目" / score_id
    if folder.exists():
        raise JobError(f"曲目目录已存在，未覆盖：{folder}")
    folder.mkdir(parents=False, exist_ok=False)
    log_path = Path(log_path).resolve() if log_path else ROOT / "logs" / "web" / "jobs" / f"{score_id}.log"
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
    if portable_profile() == "piano":
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        env["PIP_NO_INDEX"] = "1"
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
        source_duration = float(info.frames) / float(info.samplerate)
        # Piano workspace interval selection (v1.9.1).  The uploaded source may
        # be longer than ten minutes; only the selected excerpt runs through
        # expensive preprocessing/transcription and counts against the cap.
        try:
            clip_start = 0.0 if start_seconds is None else float(start_seconds)
            clip_end = source_duration if end_seconds is None else float(end_seconds)
        except (TypeError, ValueError) as exc:
            raise JobError("转谱区间的起点和终点必须是秒数。") from exc
        if not (math.isfinite(clip_start) and math.isfinite(clip_end)):
            raise JobError("转谱区间包含无效数值。")
        if clip_start < -1e-6 or clip_end > source_duration + 0.05 or clip_end <= clip_start:
            raise JobError("转谱区间超出音频范围或终点不在起点之后，请重新选择。")
        clip_start = max(0.0, min(clip_start, source_duration))
        clip_end = min(source_duration, clip_end)
        clip_duration = clip_end - clip_start
        if clip_duration < 1.0:
            raise JobError("所选区间短于 1 秒，请扩大区间再试。")
        if clip_duration > MAX_DURATION_SECONDS:
            raise JobError(f"所选区间 {clip_duration:.1f} 秒，超过本机桥接当前 10 分钟上限。请缩短区间再试。")
        selection_text = f"{clip_start:.3f}–{clip_end:.3f}s of {source_duration:.3f}s source"
        with log_path.open("a", encoding="utf-8") as log:
            log.write(f"selected interval: {selection_text}\n")
        display_title = (title or "").strip()[:80] or Path(src.name).stem[:80] or score_id
        report("preprocess", 8, f"预处理所选区间 {clip_start:.1f}–{clip_end:.1f} 秒（44.1 kHz WAV）")
        t0 = time.monotonic()
        _run("预处理", _python_tool("preprocess.py") + [
            "--id", score_id, "--start", str(round(clip_start, 6)), "--end", str(round(clip_end, 6)),
            "--fade-ms", "10", "--title", display_title, "--artist", artist,
            "--why", f"selected interval {selection_text}; resampled by the local Sonora bridge",
        ], log_path, env, cancel_event=cancel_event)
        stage_times["preprocess"] = round(time.monotonic() - t0, 2)

        guitar_stage = None
        if mode == "guitar":
            # HTDemucs_6s separates a dedicated guitar stem from vocals, bass,
            # drums, piano and other instruments.  A pure-guitar source is
            # detected from the six-stem energy and keeps the untouched input;
            # mixed sources are transcribed from the guitar stem and receive a
            # cross-stem bleed check before fingering.
            report("guitar", 28,
                   "吉他转谱：优先 SynthTab 直接六弦/品位识别；含其它声部时先做 HTDemucs_6s 六轨隔离回退（可能稍等 10–90 秒）")
            t0 = time.monotonic()
            _run("吉他六轨隔离与音高/弦品解码", _python_tool("guitar_transcribe.py") + [
                "--id", score_id, "--audio", "00_audio.wav", "--auto-isolate",
            ], log_path, env, cancel_event=cancel_event)
            stage_times["guitar"] = round(time.monotonic() - t0, 2)
            engine_label = GUITAR_MODEL_LABEL
            engine_runtime = stage_times["guitar"]
        else:
            report("transkun", 22, "Transkun 正在识别钢琴音符")
            t0 = time.monotonic()
            _run("Transkun 转谱", _tool_command("transkun", [
                str(folder / "00_audio.wav"), str(folder / "20_perf_primary.mid"),
                "--device", "cpu",
            ]), log_path, env, cancel_event=cancel_event)
            stage_times["transkun"] = round(time.monotonic() - t0, 2)
            engine_label = PIANO_MODEL_LABEL
            engine_runtime = stage_times["transkun"]
        if not (folder / "20_perf_primary.mid").exists():
            raise JobError("转谱引擎没有写出 MIDI。")
        if mode == "guitar":
            # guitar_transcribe.py already wrote the performance note JSON
            # including the per-note string/fret and confidence evidence.
            stage_times["notes"] = 0.0
        else:
            report("notes", 58, "把演奏 MIDI 转成音符与踏板数据")
            t0 = time.monotonic()
            _run("演奏 MIDI 读取", _python_tool("midi_to_notes.py") + [
                "--id", score_id, "--runtime-seconds", str(engine_runtime), "--device", "cpu",
                "--model", engine_label,
            ], log_path, env, cancel_event=cancel_event)
            stage_times["notes"] = round(time.monotonic() - t0, 2)
        perf = json.loads((folder / "20_perf_primary.json").read_text(encoding="utf-8"))
        if not perf.get("notes"):
            if mode == "guitar":
                raise JobError("吉他模式没有识别到足够明确的音符。请换一段更清晰、以吉他为主的录音。")
                raise JobError("没有识别到音符。请换一段更清晰的钢琴录音。")
        if mode == "guitar":
            gmeta = perf.get("guitar") or {}
            iso = gmeta.get("isolation") or {}
            if not iso.get("sourceEnergyShare"):
                raise JobError("HTDemucs_6s 没有写出吉他六轨隔离结果。")
            shares = iso.get("sourceEnergyShare", {})
            use_isolated = bool(iso.get("isolationUsed"))
            guitar_engine_kind = gmeta.get("transcriptionEngine") or (
                "basic_pitch_tabsampler_mixed" if use_isolated else "basic_pitch_tabsampler_legacy")
            used_synthtab = guitar_engine_kind == "synthtab_clean_guitar"
            guitar_stage = {
                "engine": (
                    "SynthTab TabCNNx4 clean-guitar direct six-string/fret model + Basic Pitch onset boundary helper"
                    if used_synthtab else
                    "Demucs HTDemucs_6s guitar-stem isolation + cross-stem bleed filter + guitar-tuned Basic Pitch + TabSampler"
                ),
                "transcriptionEngine": guitar_engine_kind,
                "tabModel": gmeta.get("cleanGuitarModel") or gmeta.get("pitchModel"),
                "synthtab": gmeta.get("synthtab"),
                "pitchModel": gmeta.get("pitchModel"),
                "fingeringModel": gmeta.get("fingeringModel"),
                "isolation": iso,
                "isolationUsed": use_isolated,
                "guitarEnergyShare": round(float(shares.get("guitar", 0.0)), 6),
                "sourceEnergyShare": shares,
                "selectedAudio": iso.get("selectedAudio", "00_audio.wav"),
                "guitarFocus": "30_guitar_isolated.wav" if use_isolated else None,
                # Old report readers: these now mean "the isolated guitar stem
                # was actually used" and "guitar-focused source", respectively.
                "guitarFocusUsed": use_isolated,
                "drumSeparationUsed": use_isolated,
                # Compatibility numeric aliases: drums energy and all non-guitar
                # energy in the six-stem decomposition.
                "drumEnergyShare": round(float(shares.get("drums", 0.0)), 6),
                "otherEnergyShare": round(
                    sum(float(v) for k, v in shares.items() if k != "guitar"), 6),
                "crossStemFilter": iso.get("crossStemFilter"),
                "parameters": gmeta.get("parameters"),
            }
            engine_label = perf.get("model", GUITAR_MODEL_LABEL)
            engine_runtime = float(perf.get("runtimeSeconds") or stage_times["guitar"])
        perf["transcriptionMode"] = mode
        (folder / "20_perf_primary.json").write_text(
            json.dumps(perf, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        report("beat", 62, "Beat This! 正在估计节拍")
        t0 = time.monotonic()
        _run("Beat This! 节拍", _tool_command("beat_this", [
            str(folder / "00_audio.wav"),
            "--output", str(folder / "41_beats.txt"), "--gpu", "-1",
        ]), log_path, env, cancel_event=cancel_event)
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

        report("roll", 82, "按吉他原始音符时长生成六线谱卷帘" if mode == "guitar"
               else "按 C 方案生成卷帘时长（原始时长 + 踏板延音）")
        structure = json.loads((folder / "41_structure.json").read_text(encoding="utf-8"))
        meta = json.loads((folder / "00_meta.json").read_text(encoding="utf-8"))
        qmap = json.loads((folder / "60_quantize_map.json").read_text(encoding="utf-8"))
        quantized_roll = _build_quantized_roll(score, structure, meta, perf)
        raw_roll = duration_variants.build_raw_roll(quantized_roll, perf, qmap)
        if mode == "guitar":
            pedal_roll = raw_roll
            pedal_roll["durationMode"] = "guitar-raw"
            pedal_roll["source"] = (
                "SynthTab direct string/fret frame predictions (Basic Pitch only splits repeated attacks; no sustain pedal)"
                if guitar_stage.get("transcriptionEngine") == "synthtab_clean_guitar" else
                "Guitar-tuned Basic Pitch note durations + inferred string/fret (no sustain pedal)"
            )
            pedal_stats = {"pedalIntervalsRaw": 0, "pedalIntervalsMerged": 0,
                           "notesExtended": 0, "extendedClippedBySamePitchRestamp": 0}
        else:
            pedal_roll, pedal_stats = duration_variants.build_pedal_roll(raw_roll, perf)
        # The player assumes notes end at or before its duration.  A pedal tail
        # may be a few milliseconds past the container's duration.
        audio_ms = int(round(clip_duration * 1000))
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
            "durationSec": round(clip_duration, 3), "noteCount": int(score["noteCount"]),
            "measureCount": int(score["measureCount"]), "bpm": score["bpm"], "key": score["key"],
            "keySig": score.get("keySig", ""),
            "playerUrl": f"../dist/jobs/{out_html.name}",
            "midiUrl": f"../dist/jobs/{out_midi.name}",
            "buildId": export_log.get("buildId"), "htmlBytes": out_html.stat().st_size,
            "midiBytes": out_midi.stat().st_size, "createdAt": datetime.now().isoformat(timespec="seconds"),
            "durationMode": "raw+pedal", "pedalExtensionStats": pedal_stats,
            "handAssignment": score.get("handAssignment"),
            "quantization": {
                "version": (score.get("quantization") or {}).get("version"),
                "tripletBeatCount": int((score.get("quantization") or {}).get("tripletBeatCount") or 0),
                "tripletOnsetCount": int((score.get("quantization") or {}).get("tripletOnsetCount") or 0),
                "graceCount": int((score.get("quantization") or {}).get("graceCount") or 0),
                "note": "Triplet/grace classification is a deterministic rhythm estimate, not original notation ground truth.",
            },
            "clip": {"startSec": round(clip_start, 3), "endSec": round(clip_end, 3),
                     "durationSec": round(clip_duration, 3),
                     "sourceDurationSec": round(source_duration, 3)},
            "transcriptionMode": mode, "transcriptionEngine": engine_label,
            "stageSeconds": stage_times, "runtimeSeconds": round(time.monotonic() - started, 2),
            "log": str(log_path.relative_to(ROOT)).replace("\\", "/"),
        }
        if guitar_stage is not None:
            result["guitar"] = guitar_stage
            result["durationMode"] = "guitar-raw"
            selected_audio_label = (
                "Demucs HTDemucs_6s 独立 guitar 轨（30_guitar_isolated.wav；"
                "其它五轨不入谱，同音高/同起音串音会剔除）"
                if guitar_stage["guitarFocusUsed"] else
                "原始预处理音频（00_audio.wav；六轨能量显示吉他 ≥97%，保留原音频、不替换声部）")
            used_synthtab = guitar_stage.get("transcriptionEngine") == "synthtab_clean_guitar"
            report_engine = (
                "SynthTab TabCNNx4 clean-guitar direct six-string/fret model + Basic Pitch onset boundary helper"
                if used_synthtab else
                "Demucs HTDemucs_6s guitar-stem + cross-stem bleed filter + Guitar-tuned Basic Pitch + TabSampler"
            )
            gp = guitar_stage.get("parameters") or {}
            filter_info = guitar_stage.get("crossStemFilter") or {}
            if guitar_stage["guitarFocusUsed"]:
                isolation_text = (
                    f"先由 Demucs HTDemucs_6s 分出独立吉他轨（guitar 能量占比 {guitar_stage['guitarEnergyShare']:.1%}）。"
                    "其它五轨（人声/鼓/贝斯/钢琴/其它）不进入谱面；同音高、起音相差 ≤0.05s 且其它轨置信度 "
                    "≥ 吉他轨 80% 的音会被剔除，以减少串音误音。"
                    f"本次移除 {filter_info.get('rejected', 0)} 个疑似串音候选。"
                )
            else:
                isolation_text = (
                    f"Demucs HTDemucs_6s 六轨能量显示吉他轨占 {guitar_stage['guitarEnergyShare']:.1%}"
                    "（达到 ≥97% 的独奏保护阈值），因此保留原音频识别，不替换声部。"
                )
            clean_advice = (
                "请尽量找较纯净的钢琴或吉他曲目：优先独奏、吉他为主的清唱伴奏，避免以人声、钢琴、鼓或合成器为主而吉他不可闻的录音。"
                "吉他的独奏/纯净输入准确率明显更高；含多种乐器的混音仍有较高误差，不能保证可直接跟弹。"
            )
            if used_synthtab:
                report_limitations = [
                    clean_advice + isolation_text,
                    f"本次为干净吉他路径：SynthTab 对六个声部逐帧直接分类（每帧阈值 ≥ {gp.get('threshold', 0.5):.2f}、"
                    f"至少 {gp.get('minimumNoteFrames', 3)} 帧，模型可识别 0–{gp.get('modelMaxFret', 19)} 品）。"
                    "Basic Pitch 只补回同弦同品的重复拨弦切分点，不新增、删除或改写 SynthTab 的音高/弦品。",
                    "SynthTab 的弦/品是模型直接预测的推荐按法（positionPosterior 是平均帧置信度，不是校准概率，也没有备选指法），不保证是原演奏者的实际按法；很轻、极短或模型训练范围外的音可能漏检。",
                    "仅支持标准调弦 E-A-D-G-B-e，无变调夹；超过 19 品或特殊定弦/变调夹录音会漏音或移位。高把位与重复拨弦仍请对照原音频。",
                    "节拍、拍号、小节线与调性是 Beat This! / 量化模型估计，不是人工定谱；高把位、扫弦与闷音等奏法可能误判。",
                ]
            else:
                report_limitations = [
                    clean_advice + isolation_text,
                    f"混音回退路径的吉他音高阈值（onset {gp.get('onsetThreshold', 0.70):.2f} / frame {gp.get('frameThreshold', 0.40):.2f} / "
                    f"最短 {gp.get('minimumNoteMs', 58):g} ms / 置信度 ≥ {gp.get('minimumConfidence', 0.55):.2f}）"
                    "优先减少泛音误音；很轻或很短的音可能漏检，请对照原音频。",
                    "弦/品由标准调弦与可演奏性打分解码推荐（posterior 为排序分数，非校准概率），不保证是原演奏者的实际按法；每个音的备选位置随数据保留。",
                    "仅支持标准调弦 E-A-D-G-B-e，无变调夹；超过 22 品或特殊定弦/变调夹录音会漏音或移位。",
                    "混音分离与串音剔除仍是统计模型，不能保证零误音或每段录音都提升；拍号、小节线与调性为模型估计，不是人工定谱。",
                ]
        else:
            selected_audio_label = "原始预处理音频（00_audio.wav）"
            report_engine = "Transkun 2 + Beat This!"
            report_limitations = [
                "请尽量找较纯净的钢琴曲目：没有鼓、人声或其它乐器的独奏录音，准确率会明显更高；含多种乐器的混音不应期待这条钢琴转谱能直接跟弹。",
                "钢琴独奏模式保留原始音符时长与 CC64 踏板延音；拍号与调性仍是模型估计。",
            ]
        result["report"] = {
            "schemaVersion": 1,
            "mode": mode,
            "modeLabel": "吉他六线谱" if mode == "guitar" else "钢琴独奏",
            "engine": report_engine,
            "engineDetail": engine_label,
            "experimental": False,
            "inputAudio": {
                "selected": guitar_stage["selectedAudio"] if guitar_stage is not None else "00_audio.wav",
                "label": selected_audio_label,
                "drumSeparationUsed": guitar_stage["guitarFocusUsed"] if guitar_stage is not None else None,
                "guitarFocusUsed": guitar_stage["guitarFocusUsed"] if guitar_stage is not None else None,
                "guitarFocus": guitar_stage["guitarFocus"] if guitar_stage is not None else None,
                "isolationUsed": guitar_stage.get("isolationUsed") if guitar_stage is not None else None,
                "isolationModel": "Demucs HTDemucs_6s" if guitar_stage is not None else None,
                "isolationPurityThreshold": (guitar_stage.get("isolation") or {}).get("purityThreshold") if guitar_stage is not None else None,
                "guitarEnergyShare": guitar_stage.get("guitarEnergyShare") if guitar_stage is not None else None,
                "drumEnergyShare": guitar_stage["drumEnergyShare"] if guitar_stage is not None else None,
                "otherEnergyShare": guitar_stage["otherEnergyShare"] if guitar_stage is not None else None,
                "sourceEnergyShare": guitar_stage.get("sourceEnergyShare") if guitar_stage is not None else None,
                "crossStemFilter": guitar_stage.get("crossStemFilter") if guitar_stage is not None else None,
            },
            "audioDurationSec": round(clip_duration, 3),
            "clip": {"startSec": round(clip_start, 3), "endSec": round(clip_end, 3),
                     "durationSec": round(clip_duration, 3),
                     "sourceDurationSec": round(source_duration, 3)},
            "runtimeSeconds": result["runtimeSeconds"],
            "stageSeconds": dict(stage_times),
            "noteCount": int(score["noteCount"]),
            "measureCount": int(score["measureCount"]),
            "bpm": score["bpm"], "key": score["key"], "keySig": score.get("keySig", ""),
            "rhythm": build_rhythm_report(structure),
            "handAssignment": result.get("handAssignment"),
            "quantization": result.get("quantization"),
            "limitations": report_limitations,
        }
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
