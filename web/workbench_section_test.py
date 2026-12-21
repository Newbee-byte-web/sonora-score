# -*- coding: utf-8 -*-
"""Browser acceptance for the 2026-12-21 workbench section refinement.

Covers: equal-height alignment of the three top blocks, the recent-score
strip (playable One night sample on the left + latest generated score on the
right), real audio playback/progress/notes, navigation cleanup, the new
transcription-mode picker, a real general-mode job on a 15s clip with a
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
CLIP = OUT / "Bridge E2E 15s.wav"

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
    page.wait_for_timeout(700)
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
    job_title = "中文歌名 · 通用转谱 " + nonce[-5:]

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
        check(page.locator(".recent-player h3").inner_text() == "One night", "player card names the One night sample")
        check(page.locator(".recent-score-empty").count() == 1, "right slot explains there is no generated score yet")
        check(page.locator(".recent-player #recentAudio").get_attribute("src") == "assets/one-night-preview.mp3",
              "player points at the local One night preview audio")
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
        check(audio.evaluate("a => a.duration") > 200, "sample audio metadata loads with real duration")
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

        # ---- mode picker: piano default, general persists across reload ----
        check(page.locator("input[name='transcriptionModeInput']:checked").get_attribute("value") == "piano",
              "piano-only mode is the default transcription choice")
        check("纯钢琴" in page.locator(".mode-hint").inner_text(), "default mode explains when to use Transkun")
        page.locator(".mode-option").filter(has_text="多乐器 / 混合音乐").click()
        page.wait_for_function(
            "document.querySelector(\"input[name='transcriptionModeInput'][value='general']\").checked",
            timeout=5000,
        )
        chosen_mode = page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).transcriptionMode")
        check(chosen_mode == "general", "choosing general mode persists in local state")
        check("鼓点" in page.locator(".mode-hint").inner_text(), "general mode explains the drum-separation pass")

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
        check(page.locator("input[name='transcriptionModeInput']:checked").get_attribute("value") == "general",
              "general mode remains selected after reload")

        # ---- real general-mode job through the UI, Chinese title included ----
        page.locator("#fileInput").set_input_files(str(CLIP))
        page.wait_for_selector(".file-view", timeout=25000)
        page.wait_for_selector("#jobTitleInput", timeout=10000)
        page.fill("#jobTitleInput", job_title)
        check(page.locator(".file-name strong").inner_text() == CLIP.name, "chosen clip appears in the upload panel")
        page.locator("[data-action='start-transcribe']").click()
        page.wait_for_selector("#jobView", timeout=15000)
        check("去鼓 + Basic Pitch" in page.locator("#jobSteps").inner_text() and
              "Transkun 识别钢琴" not in page.locator("#jobSteps").inner_text(),
              "job progress uses the general-mode listening label")
        page.wait_for_function(
            "() => { const s = JSON.parse(localStorage.getItem('sonora.app.v1')); return !!(s.activeJob && s.activeJob.jobId); }",
            timeout=20000,
        )
        active = page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).activeJob")
        check(active.get("transcriptionMode") == "general", "the submitted active job records general mode")
        page.wait_for_function(
            "() => document.body.dataset.route === '/library' || !!document.querySelector('#jobView.is-error')",
            timeout=300000,
        )
        if page.locator("#jobView.is-error").count():
            print("WORKBENCH GENERAL JOB ERROR:", page.locator("#jobView").inner_text()[:1200])
            check(False, "real general-mode job with a Chinese title completes through the UI")
        else:
            check(True, "real general-mode job with a Chinese title completes through the UI")
            status, job, _ = api.request("/api/v1/jobs/" + active["jobId"])
            check(status == 200 and job.get("status") == "ready" and
                  job.get("transcriptionMode") == "general",
                  "server job is ready with transcriptionMode=general")
            result = (job or {}).get("result") or {}
            check(result.get("transcriptionMode") == "general" and result.get("noteCount", 0) > 0,
                  "general-mode result reports real notes and its mode")
            check("drumEnergyShare" in (result.get("general") or {}),
                  "result records HDEMUCS source-separation stats")
            score_id = result.get("scoreId", "")
            check(bool(score_id) and (ROOT / "dist" / "jobs" / f"{score_id}.html").is_file() and
                  (ROOT / "dist" / "jobs" / f"{score_id}.mid").is_file(),
                  "general-mode job wrote its player page and downloadable MIDI")
            check((ROOT / "曲目" / score_id / "44_score_export.mid").is_file(),
                  "general-mode Chinese-title score cleared the MIDI export stage")
            page.wait_for_function(
                "(t) => [...document.querySelectorAll('.project-card h3')].some(h => h.textContent === t)",
                arg=job_title, timeout=12000,
            )
            check(page.locator(".project-card").filter(has_text=job_title).count() == 1,
                  "completed general-mode score appears in the library")
            check("通用转谱" in page.locator(".project-card").filter(has_text=job_title).locator(".project-cover-label").inner_text(),
                  "library card marks the score as 通用转谱")
            page.locator("a.nav-link[href='#/app']").click()
            page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
            page.wait_for_timeout(500)
            check(page.locator(".recent-score-card h3").inner_text() == job_title,
                  "latest generated score becomes the right recent tile, newest first")
            check(page.locator(".recent-score-card .project-cover-label").inner_text() == "通用转谱",
                  "latest recent tile keeps the general-mode badge")
            page.screenshot(path=str(OUT / "39-workbench-general-complete.png"), full_page=True)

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
        rpage.wait_for_function("document.body.dataset.route === '/app'", timeout=15000)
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
