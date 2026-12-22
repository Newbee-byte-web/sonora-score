# -*- coding: utf-8 -*-
"""Browser acceptance for the 2026-12-21 workbench section refinement.

Covers: equal-height alignment of the three top blocks, the recent-score
strip (playable bundled original demo on the left + latest generated score on the
right), real audio playback/progress/notes, navigation cleanup, the new
transcription-mode picker, a real guitar-mode job on a 15s clip with a
Chinese title, mobile layout and reduced-motion behavior.

Run against an isolated server:
    set SONORA_BASE=http://127.0.0.1:8877/web/
    .venv\\Scripts\\python.exe web\\workbench_section_test.py
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "logs" / "web"
BASE = os.environ.get("SONORA_BASE", "http://127.0.0.1:8765/web/").rstrip("/") + "/"
API = BASE.rsplit("/web/", 1)[0]
CLIP = OUT / "GuitarSet_05_Jazz1_solo_probe.wav"

if str(ROOT / "web") not in sys.path:
    sys.path.insert(0, str(ROOT / "web"))
from auth_smoke_test import Client  # noqa: E402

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


def clear_toasts(page) -> None:
    page.evaluate("() => { const el = document.getElementById('toastRoot'); if (el) el.innerHTML = ''; }")


def login(page, email: str, password: str) -> None:
    page.goto(BASE + "#/login", wait_until="load")
    page.wait_for_selector("#authForm")
    page.fill("#authEmail", email)
    page.fill("#authPassword", password)
    page.locator("#authForm button[type=submit]").click()
    page.wait_for_function("document.body.dataset.route === '/app'", timeout=15000)
    # Measure the top-row alignment only after the staggered .reveal.d1/.d2
    # routeIn transforms finish; a fixed sleep is flaky on a slow extracted CPU.
    page.wait_for_function(
        "Array.from(document.getAnimations()).filter(a => a.animationName === 'routeIn')"
        ".every(a => a.playState === 'finished')", timeout=10000)
    page.wait_for_timeout(200)
    clear_toasts(page)


def box(page, selector: str) -> dict:
    value = page.locator(selector).bounding_box()
    if not value:
        raise AssertionError(f"no bounding box for {selector}")
    return value


def main() -> int:
    if not CLIP.is_file():
        print("Missing test clip:", CLIP)
        return 1
    nonce = str(time.time_ns())
    email = f"workbench-section-{nonce}@sonora.app"
    password = "WorkbenchSection123"
    seed_id = f"web_workbench_seed_{nonce}"
    seed_title = "上一张生成谱 " + nonce[-5:]
    job_title = "中文歌名 · 吉他六线谱 " + nonce[-5:]

    api = Client(API)
    status, body, _ = api.request("/api/auth/register", {
        "name": "工作台测试", "email": email, "password": password,
    })
    if status != 201:
        print("Could not register workbench test account:", status, body)
        return 1

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=True)
        page = ctx.new_page()
        page_errors: list[str] = []
        page.on("pageerror", lambda e: page_errors.append(str(e)))

        login(page, email, password)
        check("工作台测试" in page.locator(".app-header h1").inner_text(), "workbench greets the logged-in account")
        check(page.locator(".recent-score-empty").count() == 1, "fresh account shows the empty latest-score slot")

        # ---- three top blocks: equal row height and equal right cards ----
        upload = box(page, ".upload-panel")
        sidebar = box(page, ".sidebar-stack")
        sides = [box(page, ".sidebar-stack .side-card:nth-child(1)"),
                 box(page, ".sidebar-stack .side-card:nth-child(2)")]
        check(abs(upload["y"] - sidebar["y"]) <= 1, "upload panel and sidebar start on the same line")
        check(abs((upload["y"] + upload["height"]) - (sidebar["y"] + sidebar["height"])) <= 1,
              "upload panel and stacked sidebar end on the same line")
        check(abs(sides[0]["height"] - sides[1]["height"]) <= 1, "MODEL LINK and YOUR SOUND cards are equal height")
        check(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),
              "workbench has no horizontal overflow at 1440px")

        # ---- recent strip: player left, latest generated score right ----
        check(page.locator(".recent-grid > .recent-player").count() == 1, "recent strip has the sample player at left")
        check(page.locator(".recent-player h3").inner_text() == "Sonora 示例练习", "player card names the bundled original demo")
        check(page.locator(".recent-score-empty").count() == 1, "right slot explains there is no generated score yet")
        check(page.locator(".recent-player #recentAudio").get_attribute("src") == "assets/sonora-demo.wav",
              "player points at the bundled original demo audio")
        check(page.locator(".recent-score-empty").count() == 1, "right slot stays empty before the first generated score")

        # ---- seed a generated score: the right slot switches to it ----
        seed_payload = {
            "id": seed_id, "title": seed_title, "artist": "我的录音", "durationSec": 15.0,
            "noteCount": 95, "measureCount": 12, "bpm": 83.33, "key": "E minor",
            "badge": "本机转谱", "status": "ready", "createdAt": "2026-01-01T10:00:00+08:00",
            "sourceType": "upload", "link": "../dist/jobs/web_20261220_004228_d90e.html",
            "midi": "../dist/jobs/web_20261220_004228_d90e.mid",
        }
        status, body, _ = api.request("/api/scores", seed_payload)
        check(status == 201, "test generated score was saved to the account")
        page.reload(wait_until="load")
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=10000)
        page.wait_for_selector(".recent-score-card", timeout=10000)
        page.wait_for_timeout(500)
        clear_toasts(page)
        check(page.locator(".recent-grid > .recent-player").count() == 1 and
              page.locator(".recent-score-card").count() == 1,
              "recent strip pairs the sample player with the latest generated score")
        check(page.locator(".recent-score-card h3").inner_text() == seed_title,
              "right tile shows the previously generated score, not the sample")
        check(page.locator(".recent-grid .project-card").count() == 1,
              "the sample is no longer duplicated as a generic recent-score card")
        recent_player = box(page, ".recent-player")
        recent_score = box(page, ".recent-score-card")
        check(abs(recent_player["y"] - recent_score["y"]) <= 1 and
              abs(recent_player["height"] - recent_score["height"]) <= 1 and
              abs((recent_player["y"] + recent_player["height"]) - (recent_score["y"] + recent_score["height"])) <= 1,
              "recent player and generated score card are top/bottom aligned at equal height")
        page.screenshot(path=str(OUT / "37-workbench-with-generated.png"), full_page=True)

        # ---- real sample playback: time advances, button becomes pause, notes fly ----
        audio = page.locator("#recentAudio")
        check(audio.evaluate("a => a.paused") is True, "sample audio starts paused")
        sample_duration = audio.evaluate("a => a.duration")
        check(9 < sample_duration < 14, "sample audio metadata loads with real duration")
        page.locator("#recentPlayBtn").click()
        page.wait_for_function(
            "() => { const a = document.querySelector('#recentAudio'); return a && !a.paused && a.currentTime > 0.35; }",
            timeout=10000,
        )
        check(page.locator("#recentPlayer").evaluate("e => e.classList.contains('is-playing')"),
              "clicking the luminous play button starts playback")
        check(page.locator("#recentPlayBtn").get_attribute("aria-pressed") == "true" and
              "暂停" in page.locator("#recentPlayBtn").get_attribute("aria-label"),
              "play button exposes its pressed/pause state to assistive tech")
        check(page.locator(".flying-note").count() > 0, "a burst of note glyphs is emitted when playback starts")
        note_duration = page.locator(".flying-note").first.evaluate(
            "e => parseFloat(getComputedStyle(e).animationDuration)")
        check(note_duration >= 3.5, "flying notes drift slowly (animation lasts at least 3.5s)")
        before = audio.evaluate("a => a.currentTime")
        page.wait_for_timeout(650)
        after = audio.evaluate("a => a.currentTime")
        check(after > before + 0.2, "audio time keeps advancing while playing")
        check(float(page.locator("#recentProgressFill").evaluate("e => parseFloat(e.style.width) || 0")) > 0,
              "progress bar moves with the audio")
        check("正在演奏" in page.locator("#recentPlayCaption").inner_text(), "player caption reflects the playing state")
        page.screenshot(path=str(OUT / "38-workbench-player-playing.png"))
        page.locator("#recentPlayBtn").click()
        page.wait_for_timeout(250)
        check(audio.evaluate("a => a.paused") is True, "second click pauses the sample")
        check(page.locator("#recentPlayBtn").get_attribute("aria-pressed") == "false" and
              page.locator("#recentPlayer").evaluate("e => !e.classList.contains('is-playing')"),
              "pausing restores the play button and clears the playing state")
        check("从刚才停下的地方继续" in page.locator("#recentPlayCaption").inner_text(),
              "paused caption offers to resume where it stopped")

        # ---- audio stops and particles are removed when leaving the route ----
        page.locator("#recentPlayBtn").click()
        page.wait_for_function("() => !document.querySelector('#recentAudio').paused", timeout=5000)
        page.evaluate("() => { window.__wbAudio = document.querySelector('#recentAudio'); }")
        page.locator("a.nav-link[href='#/library']").click()
        page.wait_for_function("document.body.dataset.route === '/library'", timeout=5000)
        page.wait_for_timeout(200)
        check(page.evaluate("() => window.__wbAudio.paused"), "leaving the workbench pauses the sample audio")
        check(page.locator(".flying-note").count() == 0, "leaving the workbench clears the note fountain DOM")
        page.locator("a.nav-link[href='#/app']").click()
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
        page.wait_for_timeout(500)

        # ---- mode picker: piano default, guitar persists across reload ----
        check(page.locator("input[name='transcriptionModeInput']:checked").get_attribute("value") == "piano",
              "piano-only mode is the default transcription choice")
        check("纯钢琴" in page.locator(".mode-hint").inner_text(), "default mode explains when to use Transkun")
        page.locator(".mode-option").filter(has_text="转吉他谱").click()
        page.wait_for_function(
            "document.querySelector(\"input[name='transcriptionModeInput'][value='guitar']\").checked",
            timeout=5000,
        )
        chosen_mode = page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).transcriptionMode")
        check(chosen_mode == "guitar", "choosing guitar mode persists in local state")
        hint = page.locator(".mode-hint").inner_text()
        check("较纯净的吉他曲目" in hint and "SynthTab" in hint and
              "六弦品位" in hint and "现在怎么弹" in hint and "准确率会明显下降" in hint,
              "guitar mode asks for clean guitar, explains SynthTab and warns mixed accuracy is lower")

        # Connection state is normally obtained on the connect page (covered by
        # smoke_test.py).  This isolated acceptance test seeds the equivalent
        # connected state pointing at this temporary test server only.
        page.evaluate("""(api) => {
          const key = 'sonora.app.v1';
          const s = JSON.parse(localStorage.getItem(key));
          s.connection = { provider: 'local-bridge', baseUrl: api, model: 'transkun-2+beat-this', status: 'connected' };
          localStorage.setItem(key, JSON.stringify(s));
        }""", API)
        page.reload(wait_until="load")
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=10000)
        page.wait_for_timeout(700)
        clear_toasts(page)
        check("ONLINE" in page.locator(".sidebar-stack").inner_text(), "workbench reflects the connected local model")
        check(page.locator("input[name='transcriptionModeInput']:checked").get_attribute("value") == "guitar",
              "guitar mode remains selected after reload")

        # ---- real guitar-mode job through the UI, Chinese title included ----
        page.locator("#fileInput").set_input_files(str(CLIP))
        page.wait_for_selector(".file-view", timeout=25000)
        page.wait_for_selector("#jobTitleInput", timeout=10000)
        page.fill("#jobTitleInput", job_title)
        check(page.locator(".file-name strong").inner_text() == CLIP.name, "chosen clip appears in the upload panel")
        page.locator("[data-action='start-transcribe']").click()
        page.wait_for_selector("#jobView", timeout=15000)
        check("干净吉他优先 SynthTab · 混音先六轨隔离" in page.locator("#jobSteps").inner_text() and
              "Transkun 识别钢琴" not in page.locator("#jobSteps").inner_text(),
              "job progress uses the guitar-mode listening label")
        page.wait_for_function(
            "() => { const s = JSON.parse(localStorage.getItem('sonora.app.v1')); return !!(s.activeJob && s.activeJob.jobId); }",
            timeout=20000,
        )
        active = page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).activeJob")
        check(active.get("transcriptionMode") == "guitar", "the submitted active job records guitar mode")
        page.wait_for_function(
            "() => document.body.dataset.route === '/library' || !!document.querySelector('#jobView.is-error')",
            timeout=300000,
        )
        if page.locator("#jobView.is-error").count():
            print("WORKBENCH GUITAR JOB ERROR:", page.locator("#jobView").inner_text()[:1200])
            check(False, "real guitar-mode job with a Chinese title completes through the UI")
        else:
            check(True, "real guitar-mode job with a Chinese title completes through the UI")
            status, job, _ = api.request("/api/v1/jobs/" + active["jobId"])
            check(status == 200 and job.get("status") == "ready" and
                  job.get("transcriptionMode") == "guitar",
                  "server job is ready with transcriptionMode=guitar")
            result = (job or {}).get("result") or {}
            check(result.get("transcriptionMode") == "guitar" and result.get("noteCount", 0) > 0,
                  "guitar-mode result reports real notes and its mode")
            ginfo = result.get("guitar") or {}
            check(ginfo.get("isolationUsed") is False and
                  ginfo.get("guitarEnergyShare", 0) >= 0.97 and
                  "guitar" in (ginfo.get("sourceEnergyShare") or {}),
                  "result records HTDemucs_6s six-stem stats and keeps raw pure guitar")
            report = result.get("report") or {}
            report_audio = report.get("inputAudio") or {}
            check(report.get("schemaVersion") == 1 and report.get("mode") == "guitar" and
                  report.get("experimental") is False,
                  "guitar result includes a structured experimental report")
            check(report.get("engine") == "SynthTab TabCNNx4 clean-guitar direct six-string/fret model + Basic Pitch onset boundary helper" and
                  report.get("modeLabel") == "吉他六线谱",
                  "report names the actual guitar engine and mode label")
            synth_meta = ginfo.get("synthtab") or {}
            check(ginfo.get("transcriptionEngine") == "synthtab_clean_guitar" and
                  ginfo.get("tabModel") == "SynthTab-GuitarSet" and
                  synth_meta.get("runtimeWeightBytes") == 52567478 and
                  synth_meta.get("upstreamRepo") == "yongyizang/SynthTab" and
                  (synth_meta.get("onsetHelper") or {}).get("model") == "Basic Pitch ICASSP 2022 ONNX",
                  "result records the direct SynthTab clean-guitar engine, verified weight and onset-only helper")
            check(report.get("sourceFilename") == CLIP.name and report_audio.get("selected") ==
                  "00_audio.wav",
                  "report records source filename and which audio was selected")
            check(report_audio.get("guitarFocusUsed") == (result.get("guitar") or {}).get("guitarFocusUsed") and
                  report_audio.get("guitarEnergyShare") == (result.get("guitar") or {}).get("guitarEnergyShare") and
                  report_audio.get("isolationUsed") is False,
                  "report carries the real six-stem purity decision and guitar energy share")
            check(isinstance(report.get("runtimeSeconds"), (int, float)) and report.get("runtimeSeconds", 0) > 0 and
                  isinstance(report.get("stageSeconds"), dict) and report.get("stageSeconds"),
                  "report carries runtime and per-stage timing")
            check(report.get("noteCount") == result.get("noteCount") and report.get("measureCount") == result.get("measureCount"),
                  "report note and measure counts match the completed score")
            rhythm = report.get("rhythm") or {}
            check(rhythm.get("status") in ("regular", "irregular_fallback_4_4", "approximate_meter") and
                  isinstance(rhythm.get("warnings"), list) and isinstance(rhythm.get("timeSignatureSource"), str),
                  "report classifies rhythm state and keeps its raw source explanation")
            limitations = report.get("limitations") or []
            check(isinstance(limitations, list) and len(limitations) >= 2 and
                  any("较纯净的钢琴或吉他曲目" in item for item in limitations) and
                  any("混音仍有较高误差" in item for item in limitations) and
                  any("Basic Pitch 只补回" in item for item in limitations),
                  "guitar report asks for clean input, warns about mixed music and explains the onset-only helper")
            score_id = result.get("scoreId", "")
            check(bool(score_id) and (ROOT / "dist" / "jobs" / f"{score_id}.html").is_file() and
                  (ROOT / "dist" / "jobs" / f"{score_id}.mid").is_file(),
                  "guitar-mode job wrote its player page and downloadable MIDI")
            check((ROOT / "曲目" / score_id / "44_score_export.mid").is_file(),
                  "guitar-mode Chinese-title score cleared the MIDI export stage")
            page.wait_for_function(
                "(t) => [...document.querySelectorAll('.project-card h3')].some(h => h.textContent === t)",
                arg=job_title, timeout=12000,
            )
            check(page.locator(".project-card").filter(has_text=job_title).count() == 1,
                  "completed guitar-mode score appears in the library")
            check("吉他六线谱" in page.locator(".project-card").filter(has_text=job_title).locator(".project-cover-label").inner_text(),
                  "library card marks the score as 吉他六线谱")
            report_button = page.locator(".project-card").filter(has_text=job_title).locator("[data-action='open-report']")
            check(report_button.count() == 1, "completed guitar card exposes 查看转谱报告")
            report_button.click()
            page.wait_for_selector(".report-grid", timeout=5000)
            page.wait_for_timeout(150)
            check(page.locator(".modal").evaluate("e => e.scrollTop") == 0,
                  "report modal opens scrolled to its heading and warning, not to the actions at the bottom")
            check(page.locator(".report-head h2").inner_text() == "转谱报告" and
                  "吉他六线谱初稿：音高、节奏与弦/品均为本地模型推断，请对照原音频。" in page.locator(".report-banner").inner_text(),
                  "report modal shows the fixed guitar-mode and no-drum-score warning")
            check("SynthTab TabCNNx4 clean-guitar direct six-string/fret model + Basic Pitch onset boundary helper" in page.locator(".report-grid").inner_text() and
                  "总耗时" in page.locator(".report-grid").inner_text() and
                  page.locator(".report-grid .report-fact").count() == 10,
                  "report modal gathers mode, engine, audio, share, runtime and note facts")
            expected_status = rhythm.get("status")
            state_expected = "拍位规律" if expected_status == "regular" else (rhythm.get("warnings") or [{}])[0].get("title", "")
            check(page.locator(".report-rhythm-state").inner_text() == state_expected and
                  page.locator(".report-warning-detail").count() == len(rhythm.get("warnings") or []),
                  "report rhythm section reflects regular vs approximate/fallback warnings")
            check("HTDemucs_6s 六轨能量" in page.locator(".report-grid").inner_text() and
                  "独奏保护阈值 97%" in page.locator(".report-grid").inner_text() and
                  page.locator("[data-action='rerun-with-piano']").count() == 1,
                  "report shows six-stem energy, purity threshold and a rerun-with-piano entry")
            clear_toasts(page)
            page.wait_for_timeout(80)
            page.screenshot(path=str(OUT / "53-guitar-transcription-report.png"))
            page.keyboard.press("Escape")
            page.wait_for_timeout(200)
            page.locator("a.nav-link[href='#/app']").click()
            page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
            page.wait_for_timeout(500)
            check(page.locator(".recent-score-card h3").inner_text() == job_title,
                  "latest generated score becomes the right recent tile, newest first")
            check(page.locator(".recent-score-card .project-cover-label").inner_text() == "吉他六线谱",
                  "latest recent tile keeps the guitar-mode badge")
            page.screenshot(path=str(OUT / "39-workbench-guitar-complete.png"), full_page=True)
            # The recent completed card also exposes the report; rerun with the stored audio.
            check(page.locator(".recent-score-card [data-action='open-report']").count() == 1,
                  "latest completed score card also exposes the report")
            page.locator(".recent-score-card [data-action='open-report']").click()
            page.wait_for_selector(".report-grid", timeout=5000)
            rerun_button = page.locator("[data-action='rerun-with-piano']")
            check(rerun_button.is_visible(), "report offers 用钢琴模式再转一次")
            rerun_button.click()
            page.wait_for_function(
                "(old) => { const s=JSON.parse(localStorage.getItem('sonora.app.v1')); return s.activeJob && s.activeJob.jobId && s.activeJob.jobId !== old && s.activeJob.transcriptionMode === 'piano'; }",
                arg=active["jobId"], timeout=12000,
            )
            new_job_id = page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).activeJob.jobId")
            check(page.evaluate("document.body.dataset.route") == "/app",
                  "piano rerun returns to the workbench with a new active job")
            page.wait_for_selector("#jobView", timeout=5000)
            check("Transkun 识别钢琴" in page.locator("#jobSteps").inner_text(),
                  "rerun job shows the piano listening step")
            status, new_job, _ = api.request("/api/v1/jobs/" + new_job_id)
            check(status == 200 and new_job.get("transcriptionMode") == "piano" and
                  new_job.get("rerunOf") == active["jobId"],
                  "rerun API created a distinct piano job from the completed guitar job")
            check(new_job.get("reusedAudio") == "00_audio.wav" and new_job.get("sourceFilename") == CLIP.name,
                  "piano rerun reuses the server-side WAV and preserves the source filename")
            page.screenshot(path=str(OUT / "54-piano-rerun-from-report.png"), full_page=True)
            cancel_status, cancel_body, _ = api.request("/api/v1/jobs/" + new_job_id + "/cancel", {}, "POST")
            check(cancel_status == 200 and (cancel_body or {}).get("ok") is True,
                  "temporary piano rerun can be cancelled after verification")
            for _ in range(40):
                settled_status, settled_job, _ = api.request("/api/v1/jobs/" + new_job_id)
                if settled_job and settled_job.get("status") in ("cancelled", "ready", "error"):
                    break
                time.sleep(0.25)
            check(settled_status == 200 and (settled_job or {}).get("status") in ("cancelled", "ready", "error"),
                  "temporary piano rerun has settled before the rest of the suite")

        check(not page_errors, f"no uncaught JavaScript errors during desktop workbench flow ({len(page_errors)})")
        ctx.close()

        # ---- mobile: single-column stack, tap-friendly button, no overflow ----
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True,
                                   has_touch=True, bypass_csp=True)
        mpage = mctx.new_page()
        merrors: list[str] = []
        mpage.on("pageerror", lambda e: merrors.append(str(e)))
        mpage.goto(BASE + "#/login", wait_until="load")
        mpage.wait_for_selector("#authForm")
        mpage.fill("#authEmail", email)
        mpage.fill("#authPassword", password)
        mpage.locator("#authForm button[type=submit]").click()
        mpage.wait_for_function("document.body.dataset.route === '/app'", timeout=15000)
        mpage.wait_for_timeout(900)
        check(mpage.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),
              "workbench mobile layout has no horizontal overflow at 390px")
        play_btn = box(mpage, "#recentPlayBtn")
        check(play_btn["width"] >= 80 and play_btn["height"] >= 80, "mobile play button keeps a large tap target")
        check(abs(box(mpage, ".upload-panel")["width"] - box(mpage, ".sidebar-stack")["width"]) <= 1,
              "mobile top blocks share the same column width")
        check(mpage.locator(".recent-score-card h3").count() == 1, "mobile shows the latest generated score under the player")
        mpage.screenshot(path=str(OUT / "40-workbench-mobile.png"), full_page=True)
        mpage.evaluate("location.hash = '#/library'")
        mpage.wait_for_function("document.body.dataset.route === '/library'", timeout=6000)
        mpage.wait_for_selector(f".project-card [data-action='open-report']", timeout=10000)
        mpage.locator(".project-card").filter(has_text=job_title).locator("[data-action='open-report']").click()
        mpage.wait_for_selector(".report-grid", timeout=5000)
        fact_a = box(mpage, ".report-grid .report-fact:nth-child(1)")
        fact_b = box(mpage, ".report-grid .report-fact:nth-child(2)")
        check(fact_b["y"] > fact_a["y"] + fact_a["height"] - 2,
              "mobile transcription report stacks its fact grid in one column")
        check(mpage.evaluate("document.documentElement.scrollWidth <= window.innerWidth") and
              mpage.locator(".modal").evaluate("e => e.scrollWidth <= e.clientWidth + 1"),
              "mobile transcription report has no horizontal overflow")
        check(mpage.locator("[data-action='rerun-with-piano']").is_visible(),
              "mobile report keeps the piano rerun entry reachable")
        mpage.screenshot(path=str(OUT / "55-guitar-transcription-report-mobile.png"))
        mpage.keyboard.press("Escape")
        check(not merrors, f"no uncaught JavaScript errors on mobile ({len(merrors)})")
        mctx.close()

        # ---- reduced motion: audio still plays, but no flying notes are spawned ----
        rctx = browser.new_context(viewport={"width": 1440, "height": 1000},
                                   reduced_motion="reduce", bypass_csp=True)
        rpage = rctx.new_page()
        rpage.goto(BASE + "#/login", wait_until="load")
        rpage.wait_for_selector("#authForm")
        rpage.fill("#authEmail", email)
        rpage.fill("#authPassword", password)
        rpage.locator("#authForm button[type=submit]").click()
        rpage.wait_for_function("document.body.dataset.route === '/app'", timeout=30000)
        rpage.wait_for_selector("#recentAudio", state="attached")
        rpage.locator("#recentPlayBtn").click()
        rpage.wait_for_function(
            "() => { const a = document.querySelector('#recentAudio'); return a && !a.paused && a.currentTime > 0.25; }",
            timeout=10000,
        )
        rpage.wait_for_timeout(500)
        check(rpage.locator(".flying-note").count() == 0, "prefers-reduced-motion spawns no flying-note effects")
        check(rpage.locator("#recentPlayer").evaluate("e => e.classList.contains('is-playing')"),
              "reduced-motion mode still plays the sample audio")
        rctx.close()
        browser.close()

    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    if failed:
        print("FAILED:")
        for item in failed:
            print(" -", item)
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
