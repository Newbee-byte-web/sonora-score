# -*- coding: utf-8 -*-
"""Iteration 2 checks: report helpers, clearer failures, API validation and failure UI.

Requires a running Sonora server (default 8765, or SONORA_BASE for isolated 8877).
Does not run a model job; the real general report is covered by
workbench_section_test.py.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time

import requests
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "logs" / "web"
OUT.mkdir(parents=True, exist_ok=True)
BASE = os.environ.get("SONORA_BASE", "http://127.0.0.1:8765/web/").rstrip("/") + "/"
API = BASE.rsplit("/web/", 1)[0]
sys.path.insert(0, str(ROOT / "web"))
import transcribe_job  # noqa: E402

passed = 0
failed: list[str] = []


def check(condition: bool, label: str) -> None:
    global passed
    if condition:
        passed += 1
        print(f"[PASS] {label}")
    else:
        failed.append(label)
        print(f"[FAIL] {label}")


def main() -> int:
    # ---- pure failure classification ----
    f = transcribe_job.explain_job_failure(
        "没有识别到有音高的音符。请换一段更清晰、音量更大的音乐。", "guitar", "guitar")
    check(f["code"] == "no_pitched_notes" and f["title"] == "没有识别到有音高的声部",
          "no-note general failure gets a specific title")
    check("15–60 秒" in f["hint"] and "相互独立" in f["hint"] and f["suggestedMode"] is None,
          "no-note failure asks for a clearer guitar clip but does not cross into the piano workspace")
    f = transcribe_job.explain_job_failure("HTDemucs_6s 吉他六轨分离失败：CUDA out of memory", "guitar", "guitar")
    check(f["code"] == "separation_failed" and "HTDemucs_6s" in f["hint"] and
          "补全" in f["hint"] and "不会自动切换" in f["hint"] and f["suggestedMode"] is None,
          "HTDemucs_6s failure points to guitar engine repair/retry without a piano fallback")
    f = transcribe_job.explain_job_failure("音频短于 1 秒，无法转谱。", "copy", "general")
    check(f["code"] == "audio_too_short" and f["suggestedMode"] is None,
          "short-audio failure does not falsely suggest piano mode")
    f = transcribe_job.explain_job_failure("这是全新的未分类失败", "page", "general")
    check(f["code"] == "transcription_failed" and bool(f["title"]) and bool(f["hint"]) and f["stage"] == "page",
          "unknown failures still receive a useful title, hint and stage")
    messages = [
        ("Basic Pitch 通用转谱 失败：解码异常", "general_pitch_failed"),
        ("Beat This! 节拍 失败：x", "beat_failed"),
        ("量化后没有音符，未生成页面。", "quantize_empty"),
        ("MIDI 导出 失败：UnicodeEncodeError", "midi_export_failed"),
        ("跟弹页构建 失败：oops", "score_build_failed"),
        ("内部错误：x", "internal_error"),
    ]
    classified = [transcribe_job.explain_job_failure(msg, "test", "general") for msg, _ in messages]
    check([item["code"] for item in classified] == [code for _, code in messages] and
          all(item["hint"] for item in classified),
          "general failure categories are stable and all include a next-step hint")

    # ---- rhythm report classification ----
    regular = transcribe_job.build_rhythm_report({
        "timeSignatureSource": "Beat This! beat positions 1..N repeating (N observed = 4)",
        "timeSignature": "4/4", "observedBeatCount": 20, "inferredBeats": [1, 2],
        "pickupBeats": 1, "sourceBeatModel": "Beat This! final0",
    })
    check(regular["status"] == "regular" and regular["isRegular"] is True and
          regular["warnings"] == [] and regular["inferredBeatCount"] == 2 and regular["pickupBeats"] == 1,
          "regular rhythm report has no warning and includes inferred/pickup counts")
    irregular = transcribe_job.build_rhythm_report({
        "timeSignatureSource": "Beat This! beat positions were irregular (max observed=5, not 2/3/4); fallback 4/4 grid is approximate",
        "timeSignature": "4/4",
    })
    check(irregular["status"] == "irregular_fallback_4_4" and irregular["isRegular"] is False and
          irregular["usedFallback4"] is True and irregular["warnings"][0]["code"] == "irregular_meter_fallback",
          "irregular beat positions are explicitly reported as approximate 4/4 fallback")
    approximate = transcribe_job.build_rhythm_report({
        "timeSignatureSource": "Beat This! beat positions were not consistently repeating on the full track; 4/4 grid from its max position and earlier excerpt is approximate",
        "timeSignature": "4/4",
    })
    check(approximate["status"] == "approximate_meter" and approximate["warnings"][0]["code"] == "approximate_meter",
          "full-track inconsistency is reported as an approximate meter warning")
    check("fallback 4/4" not in regular["timeSignatureSource"] and
          "fallback 4/4" in irregular["timeSignatureSource"],
          "raw time-signature source is preserved alongside the friendly warning")

    # ---- API validation and failure UI ----
    no_auth = requests.post(API + "/api/v1/jobs/doesnotexist/rerun", json={"transcriptionMode": "piano"}, timeout=10)
    check(no_auth.status_code == 401, "rerun endpoint requires a signed-in session")

    sess = requests.Session()
    login = sess.post(API + "/api/auth/login", json={"email": "demo@sonora.app", "password": "demo1234"}, timeout=10)
    check(login.status_code == 200, "demo login works for rerun API validation")
    invalid_mode = sess.post(API + "/api/v1/jobs/doesnotexist/rerun", json={"transcriptionMode": "nonsense"}, timeout=10)
    check(invalid_mode.status_code == 400 and "不支持的转谱模式" in invalid_mode.text,
          "rerun endpoint rejects an invalid target mode before lookup")
    missing = sess.post(API + "/api/v1/jobs/doesnotexist/rerun", json={"transcriptionMode": "piano"}, timeout=10)
    check(missing.status_code == 404 and "找不到" in missing.text,
          "rerun endpoint returns 404 for an unknown job")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=True)
        page = ctx.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.goto(BASE + "#/login", wait_until="load")
        page.wait_for_selector("#authForm")
        page.locator("[data-action=fill-demo]").click()
        page.locator("#authForm button[type=submit]").click()
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=12000)
        page.wait_for_timeout(300)
        failure = transcribe_job.explain_job_failure(
            "没有识别到有音高的音符。请换一段更清晰、音量更大的音乐。", "guitar", "guitar")
        # Enter the guitar route first, then write the fixture.  renderRoute
        # persists its in-memory state; writing localStorage before changing
        # route would be overwritten by the old hub state.
        page.evaluate("location.hash = '#/app/guitar'")
        page.wait_for_function("document.body.dataset.route === '/app/guitar'", timeout=5000)
        page.evaluate("""(f) => {
          const s = JSON.parse(localStorage.getItem('sonora.app.v1'));
          delete s.transcriptionMode;
          s.activeJobs = { piano: null, guitar: {jobId: 'job_iter2_failure_demo', scoreId: 'web_iter2_failure_demo',
            ownerEmail: 'demo@sonora.app', draftId: null, title: '吉他转谱失败示例', filename: 'guitar.wav',
            model: 'transkun-2+beat-this', baseUrl: '', transcriptionMode: 'guitar', status: 'error',
            progress: 42, stage: 'error', stageLabel: '转谱失败',
            error: '没有识别到有音高的音符。请换一段更清晰、音量更大的音乐。', failure: f} };
          s.activeJob = null;
          localStorage.setItem('sonora.app.v1', JSON.stringify(s));
        }""", failure)
        page.reload(wait_until="load")
        page.wait_for_function("document.body.dataset.route === '/app/guitar'", timeout=12000)
        page.wait_for_selector("#jobView.is-error", timeout=6000)
        page.wait_for_timeout(350)
        check(page.locator(".job-error strong").inner_text() == "没有识别到有音高的声部",
              "failure card shows the task-specific title from the backend")
        check("吉他模式会按高置信度阈值" in page.locator(".job-error-hint").inner_text() and
              "相互独立" in page.locator(".job-error-hint").inner_text() and
              "改用钢琴模式" not in page.locator(".job-error-hint").inner_text(),
              "failure card gives a same-workspace next step without suggesting a cross-mode switch")
        check(page.locator("[data-action='retry-with-piano']").count() == 0 and
              page.locator("[data-action='retry-transcribe']").count() == 1 and
              page.locator("[data-action='view-engine-log']").count() == 1,
              "guitar failure offers retry/log in place, never a piano fallback button")
        check("没有生成乐谱" not in page.locator("#jobView").inner_text() and
              "没有识别到有音高的音符" in page.locator(".job-error").inner_text(),
              "old generic wording is replaced while the raw model message remains visible")
        page.evaluate("() => { document.getElementById('toastRoot').replaceChildren(); window.scrollTo(0,0); }")
        page.wait_for_timeout(100)
        page.screenshot(path=str(OUT / "56-general-failure-guidance.png"), full_page=True)
        # With no draft attached to this synthetic error, same-workspace retry
        # explains the missing draft and never changes into another workspace.
        page.locator("[data-action='retry-transcribe']").click()
        page.wait_for_timeout(350)
        after = page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1'))")
        check(page.evaluate("document.body.dataset.route") == "/app/guitar" and
              after.get("activeJobs", {}).get("guitar") is None and
              after.get("activeJobs", {}).get("piano") is None,
              "retry stays in the guitar workspace and only clears the guitar job")
        check("找不到这份草稿" in page.locator("#toastRoot").inner_text(),
              "same-workspace retry with a missing draft fails safely with a clear message")
        check(not errors, "no uncaught JavaScript errors during failure-guidance test")
        ctx.close()

        # ---- irregular fallback from a real Beat This! structure renders as a warning ----
        structure_file = ROOT / "曲目" / "test_general_trumpet_5s" / "41_structure.json"
        if structure_file.is_file():
            structure = json.loads(structure_file.read_text(encoding="utf-8"))
        else:
            # Public package omits local generated 曲目 data; keep the real
            # fallback strings as a test fixture so this UI warning path runs.
            structure = {
                "timeSignature": "4/4",
                "timeSignatureSource": "Beat This! beat positions were irregular (max observed=5, not 2/3/4); fallback 4/4 grid is approximate",
                "observedBeatCount": 8, "inferredBeats": [{}] * 8,
                "pickupBeats": 0, "extendedBeyondAudio": 0.467, "keySig": "1=B-",
            }
        rhythm = transcribe_job.build_rhythm_report(structure)
        fixture_id = f"iter2_rhythm_fixture_{time.time_ns()}"
        fixture_title = "小号拍位回退报告（测试夹具）"
        fixture_report = {
            "schemaVersion": 1, "mode": "general", "modeLabel": "多乐器 / 混合音乐（实验）",
            "engine": "HDEMUCS + Basic Pitch ONNX", "experimental": True,
            "sourceFilename": "general_trumpet_5s.ogg", "sourceFormat": "OGG",
            "inputAudio": {
                "selected": "00_audio.wav",
                "label": "原始预处理音频（00_audio.wav；鼓能量低于阈值，未使用去鼓混音）",
                "drumSeparationUsed": False, "drumEnergyShare": 0.000003, "drumSeparationThreshold": 0.005,
            },
            "audioDurationSec": 5.333, "runtimeSeconds": 15.14,
            "stageSeconds": {"preprocess": 1.27, "separate": 4.51, "general": 2.52, "notes": 0.27,
                             "beat": 3.0, "staff": 1.01, "page": 1.25},
            "noteCount": 12, "measureCount": 4, "bpm": 166.67, "key": "B- major", "keySig": "1=B-",
            "rhythm": rhythm, "limitations": [
                "复杂编曲的节奏、和声和声部可能失真，请对照原音频核对后再用于练习。",
                "拍号、小节线与调性来自模型估计，不是人工定谱。",
            ],
        }
        made = sess.post(API + "/api/scores", json={
            "id": fixture_id, "title": fixture_title, "artist": "", "durationSec": 5.333,
            "noteCount": 12, "measureCount": 4, "bpm": 166.67, "key": "B- major",
            "badge": "通用转谱", "status": "ready", "createdAt": "2026-12-21", "sourceType": "upload",
            "link": "../dist/jobs/" + fixture_id + ".html", "buildId": "fixture",
            "transcriptionMode": "general", "sourceJobId": "job_test_general_trumpet_5s", "report": fixture_report,
        }, timeout=10)
        check(made.status_code in (200, 201), "saved irregular-fallback report fixture for the current user")
        try:
            wctx = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=True)
            wpage = wctx.new_page()
            werrors: list[str] = []
            wpage.on("pageerror", lambda err: werrors.append(str(err)))
            wpage.goto(BASE + "#/login", wait_until="load")
            wpage.wait_for_selector("#authForm")
            wpage.locator("[data-action=fill-demo]").click()
            wpage.locator("#authForm button[type=submit]").click()
            wpage.wait_for_function("document.body.dataset.route === '/app'", timeout=12000)
            wpage.goto(BASE + "#/library", wait_until="load")
            wpage.wait_for_function("document.body.dataset.route === '/library'", timeout=12000)
            wpage.wait_for_selector(f"[data-action='open-report'][data-id='{fixture_id}']", timeout=10000)
            wpage.locator(f"[data-action='open-report'][data-id='{fixture_id}']").click()
            wpage.wait_for_selector(".report-grid", timeout=5000)
            wpage.wait_for_timeout(400)
            warning = rhythm["warnings"][0]
            check(wpage.locator(".report-rhythm.is-warn").count() == 1 and
                  wpage.locator(".report-rhythm-state").inner_text() == warning["title"],
                  "irregular fallback renders the amber warning state and its friendly title")
            check("拍位标签不连续" in wpage.locator(".report-warning-detail").inner_text() and
                  "近似 4/4 网格" in wpage.locator(".report-meter").inner_text(),
                  "fallback report explains the approximate 4/4 grid and what may be misaligned")
            warned_before_facts = wpage.evaluate("""() => {
              const a = document.querySelector('.report-rhythm'), b = document.querySelector('.report-grid');
              return !!a && !!b && !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
            }""")
            check(warned_before_facts, "rhythm warnings appear before the facts grid so they are seen first")
            wpage.evaluate("document.getElementById('toastRoot').replaceChildren()")
            wpage.screenshot(path=str(OUT / "57-general-rhythm-fallback-report.png"))
            check(not werrors, "no uncaught JavaScript errors on the rhythm warning report")
            wctx.close()
        finally:
            sess.delete(API + "/api/scores/" + fixture_id, timeout=10)
        browser.close()

    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    if failed:
        print("FAILED:", failed)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
