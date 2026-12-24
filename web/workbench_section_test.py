# -*- coding: utf-8 -*-
"""Browser acceptance for v1.8.0: three-board hub and separated workbenches.

Covers the logged-in workbench hub (钢琴转谱 / 吉他转谱 / 敬请期待), fixed-mode
piano and guitar workspaces with no mode radios, piano vs original acoustic
guitar samples, separate drafts/jobs/library filters, no cross-mode report
buttons, real guitar job continuing while visiting piano, mobile and reduced
motion.  The real guitar job uses a local QA-only GuitarSet clip; no QA audio
is shipped in the release.

Run against an isolated server:
    $env:SONORA_BASE='http://127.0.0.1:8883/web/'
    .venv\\Scripts\\python.exe web\\workbench_section_test.py
"""
from __future__ import annotations

import os
import shutil
import sys
import time
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "logs" / "web"
OUT.mkdir(parents=True, exist_ok=True)
BASE = os.environ.get("SONORA_BASE", "http://127.0.0.1:8765/web/").rstrip("/") + "/"
API = BASE.rsplit("/web/", 1)[0]
CLIP = OUT / "GuitarSet_05_Jazz1_solo_probe.wav"
GUITAR_PROBE = OUT / "v180_split_guitar_probe.wav"
PIANO_PROBE = OUT / "v180_split_piano_probe.wav"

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
    page.mouse.move(2, 2)
    page.wait_for_function(
        "Array.from(document.getAnimations()).filter(a => a.animationName === 'routeIn')"
        ".every(a => a.playState === 'finished')", timeout=10000)
    page.wait_for_timeout(250)
    clear_toasts(page)


def enter_from_hub(page, mode: str) -> None:
    page.locator(f".workspace-choice[data-workspace='{mode}']").click()
    page.wait_for_function(f"document.body.dataset.route === '/app/{mode}'", timeout=7000)
    page.wait_for_timeout(350)


def box(page, selector: str) -> dict:
    value = page.locator(selector).bounding_box()
    if not value:
        raise AssertionError(f"no bounding box for {selector}")
    return value


def state(page) -> dict:
    return page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1'))")


def main() -> int:
    if not CLIP.is_file():
        print("Missing QA clip:", CLIP)
        return 1
    shutil.copyfile(CLIP, GUITAR_PROBE)
    shutil.copyfile(CLIP, PIANO_PROBE)
    nonce = str(time.time_ns())
    email = f"workbench-split-{nonce}@sonora.app"
    password = "WorkbenchSplit123"
    piano_seed_id = f"web_split_piano_{nonce}"
    guitar_seed_id = f"web_split_guitar_{nonce}"
    piano_seed_title = "钢琴独立种子谱 " + nonce[-5:]
    guitar_seed_title = "吉他独立种子谱 " + nonce[-5:]
    job_title = "独立吉他工作台 · 六线谱 " + nonce[-5:]

    api = Client(API)
    health = requests.get(API + "/api/v1/health", timeout=20).json()
    check(health.get("version") == "0.12.1" and
          {"split_workbench", "separate_piano_guitar_workspaces", "guitar_demo_audio"}.issubset(set(health.get("features", []))),
          "API 0.11 advertises split workbench, separate workspaces and guitar demo audio")
    status, body, _ = api.request("/api/auth/register", {
        "name": "拆分工作台测试", "email": email, "password": password,
    })
    if status != 201:
        print("Could not register workbench test account:", status, body)
        return 1

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=True)
            page = ctx.new_page()
            page_errors: list[str] = []
            page.on("pageerror", lambda e: page_errors.append(str(e)))

            # ---------- A. three-board hub after clicking Workbench / login ----------
            login(page, email, password)
            check("拆分工作台测试" in page.locator(".app-header h1").inner_text(),
                  "login lands on the workbench hub greeting the account")
            check(page.locator(".workspace-choice").count() == 3 and
                  page.locator(".workspace-choice h2").all_inner_texts() == ["钢琴转谱", "吉他转谱", "敬请期待"],
                  "workbench shows exactly three boards: 钢琴转谱 / 吉他转谱 / 敬请期待")
            check(page.locator(".workspace-choice").evaluate_all("els => els.map(e => e.dataset.workspace)") ==
                  ["piano", "guitar", "upcoming"], "the three boards identify piano, guitar and upcoming")
            check(page.locator("#dropzone, #fileInput, #recentAudio").count() == 0,
                  "hub has no shared uploader or audio player before choosing a workspace")
            check(state(page).get("transcriptionMode") is None and
                  page.locator("input[name='transcriptionModeInput']").count() == 0,
                  "no global selected transcription mode or mode radios survive the split")
            boxes = [box(page, f".workspace-choice[data-workspace='{m}']") for m in ("piano", "guitar", "upcoming")]
            check(abs(boxes[0]["y"] - boxes[1]["y"]) <= 1 and abs(boxes[1]["y"] - boxes[2]["y"]) <= 1 and
                  abs(boxes[0]["height"] - boxes[1]["height"]) <= 1 and abs(boxes[1]["height"] - boxes[2]["height"]) <= 1,
                  "three hub boards align on one row with equal height at 1440px")
            check(page.evaluate("document.documentElement.scrollWidth <= innerWidth"),
                  "hub has no horizontal overflow at 1440px")
            page.screenshot(path=str(OUT / "v180_hub_desktop.png"), full_page=True)

            page.locator(".workspace-choice[data-workspace='upcoming']").click()
            page.wait_for_function("document.body.dataset.route === '/app/upcoming'", timeout=5000)
            upcoming_text = page.locator(".app-main").inner_text()
            check("敬请期待" in upcoming_text and "更多音乐模式" in upcoming_text and
                  page.locator("#dropzone, #fileInput, #recentAudio").count() == 0,
                  "coming-soon board opens an honest placeholder with no uploader or player")
            check(page.locator(".workspace-upcoming-actions a[href='#/app/piano']").count() == 1 and
                  page.locator(".workspace-upcoming-actions a[href='#/app/guitar']").count() == 1,
                  "coming-soon page only links to the two independent existing workspaces")
            page.locator("a.nav-link[href='#/app']").click()
            page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)

            # ---------- B. piano workspace is fixed to piano with piano demo ----------
            enter_from_hub(page, "piano")
            check(page.title() == "钢琴转谱 · Sonora 声谱" and
                  page.locator("body").get_attribute("data-workspace") == "piano",
                  "piano card enters a dedicated titled piano workspace")
            check(page.locator(".workspace-mode-lock").get_attribute("data-fixed-mode") == "piano" and
                  "钢琴转谱" in page.locator(".workspace-mode-lock").inner_text() and
                  page.locator(".mode-option, input[name='transcriptionModeInput']").count() == 0,
                  "piano workspace is locked to piano and contains no mode switch")
            check(page.locator(".recent-player").get_attribute("data-sample-mode") == "piano" and
                  page.locator(".recent-player h3").inner_text() == "Sonora 示例练习" and
                  page.locator("#recentAudio").get_attribute("src") == "assets/sonora-demo.wav",
                  "piano workspace has its own built-in piano sample")
            piano_text = page.locator(".app-main").inner_text()
            check("Sonora 吉他示例练习" not in piano_text and "sonora-guitar-demo.wav" not in piano_text and
                  "SynthTab" not in piano_text,
                  "piano workspace does not display guitar sample, audio or guitar engine copy")
            check(page.locator(".recent-player-example-link").get_attribute("href") == "assets/sample-sonora.html",
                  "piano sample links to the bundled piano practice page")
            check(page.locator(".side-stat-row .mini-stat b").all_inner_texts()[0] == "1",
                  "piano workspace stats count the piano sample only, not guitar content")
            page.wait_for_function("document.querySelector('#recentAudio').readyState >= 1", timeout=15000)
            page.locator("#recentPlayBtn").click()
            page.wait_for_function("() => { const a=document.querySelector('#recentAudio'); return !a.paused && a.currentTime > 0.25; }", timeout=10000)
            check(page.locator("#recentPlayer").evaluate("e => e.classList.contains('is-playing')"),
                  "piano sample plays from the piano workspace player")
            page.evaluate("window.__pianoProbeAudio = document.querySelector('#recentAudio')")
            page.locator("a.nav-link[href='#/app']").click()
            page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
            page.wait_for_timeout(150)
            check(page.evaluate("window.__pianoProbeAudio.paused") and page.locator("#recentAudio").count() == 0,
                  "leaving the piano workspace pauses its sample and removes the player from the hub")

            # ---------- C. guitar workspace uses the new original guitar demo ----------
            enter_from_hub(page, "guitar")
            check(page.title() == "吉他转谱 · Sonora 声谱" and
                  page.locator("body").get_attribute("data-workspace") == "guitar",
                  "guitar card enters a dedicated titled guitar workspace")
            check(page.locator(".workspace-mode-lock").get_attribute("data-fixed-mode") == "guitar" and
                  "吉他转谱" in page.locator(".workspace-mode-lock").inner_text() and
                  page.locator(".mode-option, input[name='transcriptionModeInput']").count() == 0,
                  "guitar workspace is locked to guitar and contains no mode switch")
            check(page.locator(".recent-player").get_attribute("data-sample-mode") == "guitar" and
                  page.locator(".recent-player h3").inner_text() == "Sonora 吉他示例练习" and
                  page.locator("#recentAudio").get_attribute("src") == "assets/sonora-guitar-demo.wav",
                  "guitar workspace has its own original guitar demo audio, not the piano one")
            guitar_text = page.locator(".app-main").inner_text()
            check("Sonora 示例练习" not in guitar_text.replace("Sonora 吉他示例练习", "") and
                  "sonora-demo.wav" not in guitar_text and "Transkun 识别钢琴" not in guitar_text,
                  "guitar workspace does not show the piano sample or piano engine steps")
            check("原声吉他" in page.locator(".recent-player").inner_text() and
                  "内置吉他示例" in page.locator(".recent-player").inner_text(),
                  "guitar demo is clearly labelled as an original acoustic-guitar example")
            check(page.locator(".recent-player-example-link").get_attribute("href") == "assets/sample-sonora-guitar.html",
                  "guitar sample links to its bundled guitar practice page")
            page.wait_for_function("document.querySelector('#recentAudio').readyState >= 1", timeout=15000)
            guitar_duration = page.locator("#recentAudio").evaluate("a => a.duration")
            check(13.5 < guitar_duration < 15, "guitar demo metadata loads as a real ~14 second audio")
            page.locator("#recentPlayBtn").click()
            page.wait_for_function("() => { const a=document.querySelector('#recentAudio'); return !a.paused && a.currentTime > 0.3; }", timeout=10000)
            check(page.locator("#recentPlayer").evaluate("e => e.classList.contains('is-playing')"),
                  "clicking play advances the original guitar demo audio")
            page.locator("#recentPlayBtn").click()
            page.wait_for_timeout(180)
            check(page.locator("#recentAudio").evaluate("a => a.paused"),
                  "pausing the guitar demo works")
            sample_html = requests.get(BASE + "assets/sample-sonora-guitar.html", timeout=30)
            sample_midi = requests.get(BASE + "assets/sample-sonora-guitar.mid", timeout=30)
            check(sample_html.status_code == 200 and "Sonora 吉他示例练习" in sample_html.text and
                  "播放（原声吉他）" in sample_html.text and "acoustic-guitar-samples" in sample_html.text,
                  "bundled guitar demo page was generated by the real guitar pipeline and uses acoustic guitar samples")
            check(sample_midi.status_code == 200 and sample_midi.content[:4] == b"MThd" and len(sample_midi.content) > 100,
                  "bundled guitar demo MIDI exists and is valid")
            check(isinstance(state(page).get("activeJobs"), dict) and
                  set(state(page)["activeJobs"].keys()) == {"piano", "guitar"},
                  "local state has two independent active-job slots")
            page.screenshot(path=str(OUT / "v180_guitar_workspace.png"), full_page=True)

            # ---------- D. seeded generated scores appear only in their own workspace ----------
            stamp = "2026-01-01T10:00:00+08:00"
            piano_seed = {
                "id": piano_seed_id, "title": piano_seed_title, "artist": "我的钢琴录音", "durationSec": 12.0,
                "noteCount": 31, "measureCount": 4, "bpm": 66.0, "key": "C major", "badge": "钢琴转谱",
                "status": "ready", "createdAt": stamp, "sourceType": "upload", "ownerEmail": email,
                "link": "../dist/jobs/clean01.html", "midi": "../dist/jobs/clean01.mid",
                "transcriptionMode": "piano", "report": {"mode": "piano", "modeLabel": "钢琴独奏", "engine": "Transkun 2", "schemaVersion": 1,
                                                           "inputAudio": {}, "rhythm": {"warnings": []}, "limitations": ["钢琴初稿"]},
            }
            guitar_seed = {
                "id": guitar_seed_id, "title": guitar_seed_title, "artist": "我的吉他录音", "durationSec": 13.0,
                "noteCount": 37, "measureCount": 4, "bpm": 72.0, "key": "G major", "badge": "吉他六线谱",
                "status": "ready", "createdAt": "2026-01-02T10:00:00+08:00", "sourceType": "upload", "ownerEmail": email,
                "link": "../dist/jobs/test_guitar_demo_002.html", "midi": "../dist/jobs/test_guitar_demo_002.mid",
                "transcriptionMode": "guitar", "report": {"mode": "guitar", "modeLabel": "吉他六线谱", "engine": "SynthTab", "schemaVersion": 1,
                                                            "inputAudio": {}, "rhythm": {"warnings": []}, "limitations": ["吉他初稿"]},
            }
            for payload in (piano_seed, guitar_seed):
                status, body, _ = api.request("/api/scores", payload)
                check(status == 201, f"seeded {payload['transcriptionMode']} score saved to the account")
            page.reload(wait_until="load")
            page.wait_for_function("document.body.dataset.route === '/app/guitar'", timeout=10000)
            page.wait_for_selector(".recent-score-card", timeout=10000)
            page.wait_for_timeout(500)
            clear_toasts(page)
            check(page.locator(".recent-score-card h3").inner_text() == guitar_seed_title and
                  page.locator(".recent-score-card .project-cover-label").inner_text() == "吉他六线谱",
                  "guitar workspace recent card shows the latest guitar score only")
            check(page.locator(".side-stat-row .mini-stat b").all_inner_texts()[0] == "2",
                  "guitar workspace counts its sample + guitar score, excluding the piano score")
            check(page.locator(".recent-grid .project-card").count() == 1 and
                  page.locator(".recent-grid > .recent-player").count() == 1,
                  "guitar workspace recent strip pairs its guitar demo with one guitar score")
            page.locator(".workspace-header-links a[href='#/library?mode=guitar']").click()
            page.wait_for_function("document.body.dataset.route === '/library'", timeout=5000)
            page.wait_for_timeout(350)
            g_titles = page.locator(".project-card h3").all_inner_texts()
            check("吉他谱库" in page.locator(".app-header").inner_text() and
                  guitar_seed_title in g_titles and "Sonora 吉他示例练习" in g_titles and
                  piano_seed_title not in g_titles and "Sonora 示例练习" not in g_titles,
                  "guitar library filter shows only guitar scores/sample and no piano entries")
            check(page.locator(".library-mode-tabs a.active").get_attribute("href") == "#/library?mode=guitar",
                  "guitar library tab is active when entered from guitar workspace")
            page.locator(".library-mode-tabs a[href='#/library?mode=piano']").click()
            page.wait_for_function("document.querySelector('.library-mode-tabs a.active')?.getAttribute('href') === '#/library?mode=piano'", timeout=5000)
            page.wait_for_timeout(250)
            p_titles = page.locator(".project-card h3").all_inner_texts()
            check("钢琴谱库" in page.locator(".app-header").inner_text() and
                  piano_seed_title in p_titles and "Sonora 示例练习" in p_titles and
                  guitar_seed_title not in p_titles and "Sonora 吉他示例练习" not in p_titles,
                  "piano library filter shows only piano scores/sample and no guitar entries")
            page.locator("a.nav-link[href='#/app']").click()
            page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
            enter_from_hub(page, "piano")
            check(page.locator(".recent-score-card h3").inner_text() == piano_seed_title and
                  page.locator(".side-stat-row .mini-stat b").all_inner_texts()[0] == "2",
                  "piano workspace shows its own latest score/count with guitar seeded score absent")
            page.locator("a.nav-link[href='#/app']").click()
            page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
            enter_from_hub(page, "guitar")

            # ---------- E. separate drafts + real guitar job; work in piano while it runs ----------
            page.evaluate("""(api) => {
              const k = 'sonora.app.v1'; const s = JSON.parse(localStorage.getItem(k));
              s.connection = {provider:'local-bridge', baseUrl:api, model:'transkun-2+beat-this', status:'connected'};
              localStorage.setItem(k, JSON.stringify(s));
            }""", API)
            page.reload(wait_until="load")
            page.wait_for_function("document.body.dataset.route === '/app/guitar'", timeout=10000)
            page.wait_for_timeout(500)
            check("ONLINE" in page.locator(".sidebar-stack").inner_text(), "guitar workspace reflects the connected engine after reload")
            page.locator("#fileInput").set_input_files(str(GUITAR_PROBE))
            page.wait_for_selector(".file-view", timeout=25000)
            check(page.locator(".file-name strong").inner_text() == GUITAR_PROBE.name,
                  "guitar workspace imports its own audio draft")
            page.locator("a.nav-link[href='#/app']").click()
            page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
            enter_from_hub(page, "piano")
            check(page.locator(".file-view, #audioPreview").count() == 0,
                  "piano workspace does not display the unsaved guitar draft")
            page.locator("a.nav-link[href='#/app']").click()
            page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
            enter_from_hub(page, "guitar")
            check(page.locator(".file-view").count() == 1 and
                  page.locator(".file-name strong").inner_text() == GUITAR_PROBE.name,
                  "returning to guitar restores its own in-memory draft, separate from piano")
            page.locator("[data-action='save-draft']").click()
            page.wait_for_function("JSON.parse(localStorage.getItem('sonora.app.v1')).drafts.some(d => d.mode === 'guitar')", timeout=5000)
            g_draft_id = next(d["id"] for d in state(page)["drafts"] if d.get("mode") == "guitar")
            check(len(state(page)["drafts"]) == 1 and
                  next(d for d in state(page)["drafts"] if d["id"] == g_draft_id)["mode"] == "guitar",
                  "saved guitar draft is tagged mode=guitar")
            page.locator("a.nav-link[href='#/app']").click()
            page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
            enter_from_hub(page, "piano")
            page.locator("#fileInput").set_input_files(str(PIANO_PROBE))
            page.wait_for_selector(".file-view", timeout=25000)
            page.fill("#jobTitleInput", "钢琴独立草稿")
            page.locator("[data-action='save-draft']").click()
            page.wait_for_function("JSON.parse(localStorage.getItem('sonora.app.v1')).drafts.length === 2", timeout=5000)
            p_draft_id = next(d["id"] for d in state(page)["drafts"] if d.get("mode") == "piano")
            check({d.get("mode") for d in state(page)["drafts"]} == {"piano", "guitar"},
                  "piano and guitar drafts coexist as two independently tagged records")
            page.locator(".workspace-header-links a[href='#/library?mode=piano']").click()
            page.wait_for_function("document.body.dataset.route === '/library'", timeout=5000)
            page.wait_for_timeout(300)
            p_card = page.locator(".project-card").filter(has_text=PIANO_PROBE.name)
            g_card = page.locator(".project-card").filter(has_text=GUITAR_PROBE.name)
            check(p_card.count() == 1 and g_card.count() == 0 and
                  "钢琴待转谱草稿" in p_card.locator(".project-cover-label").inner_text(),
                  "piano library filter shows its piano-tagged draft and hides the guitar draft")
            page.locator(".library-mode-tabs a[href='#/library?mode=guitar']").click()
            page.wait_for_function("document.querySelector('.library-mode-tabs a.active')?.getAttribute('href') === '#/library?mode=guitar'", timeout=5000)
            page.wait_for_timeout(250)
            g_card = page.locator(".project-card").filter(has_text=GUITAR_PROBE.name)
            p_card = page.locator(".project-card").filter(has_text=PIANO_PROBE.name)
            check(g_card.count() == 1 and p_card.count() == 0 and
                  "吉他待转谱草稿" in g_card.locator(".project-cover-label").inner_text(),
                  "guitar library filter shows its guitar-tagged draft and hides the piano draft")
            g_card.locator("[data-action='resume-draft']").click()
            page.wait_for_function("document.body.dataset.route === '/app/guitar'", timeout=7000)
            page.wait_for_selector(".file-view", timeout=10000)
            check(page.locator(".file-name strong").inner_text() == GUITAR_PROBE.name,
                  "resuming a guitar draft always lands in guitar workspace")
            page.fill("#jobTitleInput", job_title)
            page.locator("[data-action='start-transcribe']").click()
            page.wait_for_selector("#jobView", timeout=15000)
            steps_text = page.locator("#jobSteps").inner_text()
            check("干净吉他优先 SynthTab · 混音先六轨隔离" in steps_text and "Transkun 识别钢琴" not in steps_text,
                  "guitar job progress uses only the fixed guitar-mode steps")
            page.wait_for_function("() => { const j=JSON.parse(localStorage.getItem('sonora.app.v1')).activeJobs?.guitar; return !!(j && j.jobId); }", timeout=20000)
            s = state(page)
            active_job_id = s["activeJobs"]["guitar"]["jobId"]
            check(s["activeJobs"]["guitar"].get("transcriptionMode") == "guitar" and
                  s["activeJobs"]["piano"] is None and s["activeJob"].get("jobId") == active_job_id,
                  "active job is recorded only in the guitar slot and only guitar is current")
            page.locator("a.nav-link[href='#/app']").click()
            page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
            enter_from_hub(page, "piano")
            check(page.locator("#jobView").count() == 0 and page.locator(".file-view").count() == 1 and
                  page.locator(".file-name strong").inner_text() == PIANO_PROBE.name,
                  "while guitar is processing, piano shows its own draft and no guitar job panel")
            s = state(page)
            check(s["activeJob"] is None and s["activeJobs"]["piano"] is None and
                  s["activeJobs"]["guitar"].get("jobId") == active_job_id and
                  s["activeJobs"]["guitar"].get("status") in ("queued", "processing"),
                  "piano has no active job; guitar job continues in its isolated slot")
            page.locator("a.nav-link[href='#/app']").click()
            page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
            enter_from_hub(page, "guitar")
            page.wait_for_selector("#jobView", timeout=8000)
            job_foot = page.locator("#jobView .job-foot")
            check(page.locator("#jobView").get_attribute("data-status") in ("queued", "processing", "error") and
                  job_foot.locator(".file-pill").all_inner_texts()[-2:] == ["吉他六线谱", "transkun-2+beat-this"] and
                  "去谱库等待" in job_foot.inner_text(),
                  "returning to guitar restores only its in-progress job")
            page.wait_for_function("() => document.body.dataset.route.startsWith('/library') || !!document.querySelector('#jobView.is-error')", timeout=300000)
            if page.locator("#jobView.is-error").count():
                print("SPLIT GUITAR JOB ERROR:", page.locator("#jobView").inner_text()[:1200], flush=True)
                check(False, "real isolated guitar job completes through the UI")
            else:
                check(True, "real isolated guitar job completes through the UI")
                check(page.evaluate("document.body.dataset.route") == "/library",
                      "guitar completion routes to the library, not the hub with a shared mode")
                status, job, _ = api.request("/api/v1/jobs/" + active_job_id)
                check(status == 200 and job.get("status") == "ready" and job.get("transcriptionMode") == "guitar" and
                      job.get("result", {}).get("noteCount", 0) > 0,
                      "server job is ready in guitar mode with real transcribed notes")
                result = job.get("result") or {}
                check(result.get("report", {}).get("mode") == "guitar" and
                      "SynthTab" in result.get("report", {}).get("engine", "") and
                      any("较纯净的钢琴或吉他曲目" in x for x in result.get("report", {}).get("limitations", [])),
                      "guitar report keeps real SynthTab engine, clean-input advice and guitar-only context")
                s = state(page)
                check(s.get("activeJob") is None and s.get("activeJobs") == {"piano": None, "guitar": None},
                      "completion clears only the finished guitar job slot; both slots end empty")
                check("吉他谱库" in page.locator(".app-header").inner_text(), "finished guitar job opens the guitar library filter")
                g_titles = page.locator(".project-card h3").all_inner_texts()
                check(job_title in g_titles and piano_seed_title not in g_titles and
                      GUITAR_PROBE.name not in g_titles and PIANO_PROBE.name not in g_titles,
                      "completed guitar job appears in guitar library; piano entries and consumed guitar draft do not")
                job_card = page.locator(".project-card").filter(has_text=job_title).first
                check(job_card.locator(".project-cover-label").inner_text() == "吉他六线谱" and
                      job_card.locator("[data-action='open-report']").count() == 1,
                      "completed job card is labelled guitar and exposes its report")
                page.wait_for_timeout(350)
                job_card.locator("[data-action='open-report']").click()
                page.wait_for_selector(".report-grid", timeout=5000)
                modal_text = page.locator(".modal").inner_text()
                check("SynthTab" in modal_text and "HTDemucs_6s 六轨能量" in modal_text and
                      "请尽量找较纯净的钢琴或吉他曲目" in modal_text,
                      "guitar report names SynthTab, six-stem energy and clean-input limits")
                check(page.locator("[data-action='rerun-with-piano'], [data-action='retry-with-piano']").count() == 0 and
                      "用钢琴模式再转一次" not in modal_text and "钢琴复跑" not in modal_text,
                      "guitar report has no piano cross-mode rerun entry or copy")
                report_actions = page.locator(".report-actions .btn").all_inner_texts()
                check(not any("钢琴" in x for x in report_actions) and any("打开跟弹页" in x for x in report_actions),
                      "report actions stay within guitar: open page or close, never a piano action")
                page.keyboard.press("Escape")
                page.wait_for_timeout(200)

                # Piano workspace never picked up the guitar job; its own draft remained.
                page.locator("a.nav-link[href='#/app']").click()
                page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
                enter_from_hub(page, "piano")
                check(page.locator(".recent-score-card h3").inner_text() == piano_seed_title and
                      page.locator(".recent-score-card").filter(has_text=job_title).count() == 0,
                      "after guitar finishes, piano recent card still shows only its piano score")
                check(page.locator(".file-view").count() == 1 and page.locator(".file-name strong").inner_text() == PIANO_PROBE.name and
                      page.locator("#jobTitleInput").input_value() == "钢琴独立草稿",
                      "piano workspace retained its own saved draft and title throughout the guitar job")
                page.locator("a.nav-link[href='#/app']").click()
                page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
                page.wait_for_timeout(250)
                hub_text = page.locator(".workspace-hub-grid").inner_text()
                check("2 张个人谱 · 0 份草稿" in page.locator(".workspace-choice[data-workspace='guitar']").inner_text() and
                      "1 张个人谱 · 1 份草稿" in page.locator(".workspace-choice[data-workspace='piano']").inner_text() and
                      "0 张个人谱" not in page.locator(".workspace-hub-grid").inner_text(),
                      "hub counts each workspace's own generated scores and drafts independently")

            check(not page_errors, f"no uncaught JavaScript errors during desktop split flow ({len(page_errors)})")
            ctx.close()

            # ---------- F. mobile hub / fixed guitar workspace / filtered report ----------
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True,
                                       has_touch=True, bypass_csp=True)
            mpage = mctx.new_page()
            merrors: list[str] = []
            mpage.on("pageerror", lambda e: merrors.append(str(e)))
            login(mpage, email, password)
            check(mpage.locator(".workspace-choice").count() == 3 and
                  mpage.evaluate("document.documentElement.scrollWidth <= innerWidth"),
                  "mobile hub keeps three boards with no horizontal overflow at 390px")
            mboxes = [box(mpage, f".workspace-choice[data-workspace='{m}']") for m in ("piano", "guitar", "upcoming")]
            check(mboxes[1]["y"] > mboxes[0]["y"] + mboxes[0]["height"] - 2 and
                  mboxes[2]["y"] > mboxes[1]["y"] + mboxes[1]["height"] - 2,
                  "mobile hub stacks the three boards in one column")
            mpage.screenshot(path=str(OUT / "v180_hub_mobile.png"), full_page=True)
            enter_from_hub(mpage, "guitar")
            check(mpage.evaluate("document.documentElement.scrollWidth <= innerWidth") and
                  mpage.locator(".recent-player h3").inner_text() == "Sonora 吉他示例练习",
                  "mobile guitar workspace shows its own sample without overflow")
            play_btn = box(mpage, "#recentPlayBtn")
            check(play_btn["width"] >= 80 and play_btn["height"] >= 80,
                  "mobile guitar sample keeps a large tap target")
            check(mpage.locator(".workspace-mode-lock").get_attribute("data-fixed-mode") == "guitar" and
                  mpage.locator("input[name='transcriptionModeInput']").count() == 0,
                  "mobile guitar workspace stays fixed to guitar")
            mpage.screenshot(path=str(OUT / "v180_guitar_mobile.png"), full_page=True)
            mpage.evaluate("location.hash = '#/library?mode=guitar'")
            mpage.wait_for_function("document.body.dataset.route === '/library'", timeout=5000)
            mpage.wait_for_function("(t) => [...document.querySelectorAll('.project-card h3')].some(h => h.textContent === t)", arg=job_title, timeout=10000)
            check(piano_seed_title not in mpage.locator(".project-card h3").all_inner_texts(),
                  "mobile guitar library filter still excludes piano scores")
            mpage.locator(".project-card").filter(has_text=job_title).locator("[data-action='open-report']").click()
            mpage.wait_for_selector(".report-grid", timeout=5000)
            fact_a = box(mpage, ".report-grid .report-fact:nth-child(1)")
            fact_b = box(mpage, ".report-grid .report-fact:nth-child(2)")
            check(fact_b["y"] > fact_a["y"] + fact_a["height"] - 2,
                  "mobile guitar report stacks facts in one column")
            check(mpage.evaluate("document.documentElement.scrollWidth <= innerWidth") and
                  mpage.locator(".modal").evaluate("e => e.scrollWidth <= e.clientWidth + 1") and
                  mpage.locator("[data-action='rerun-with-piano']").count() == 0,
                  "mobile guitar report has no overflow and no cross-mode rerun")
            mpage.screenshot(path=str(OUT / "v180_report_mobile.png"))
            mpage.keyboard.press("Escape")
            check(not merrors, f"no uncaught JavaScript errors on mobile ({len(merrors)})")
            mctx.close()

            # ---------- G. reduced motion still plays the guitar demo, with no flying notes ----------
            rctx = browser.new_context(viewport={"width": 1440, "height": 1000},
                                       reduced_motion="reduce", bypass_csp=True)
            rpage = rctx.new_page()
            login(rpage, email, password)
            enter_from_hub(rpage, "guitar")
            rpage.wait_for_selector("#recentAudio", state="attached")
            rpage.locator("#recentPlayBtn").click()
            rpage.wait_for_function("() => { const a=document.querySelector('#recentAudio'); return a && !a.paused && a.currentTime > 0.25; }", timeout=10000)
            rpage.wait_for_timeout(450)
            check(rpage.locator(".flying-note").count() == 0 and
                  rpage.locator("#recentPlayer").evaluate("e => e.classList.contains('is-playing')"),
                  "prefers-reduced-motion plays the guitar demo without flying-note effects")
            rctx.close()
            browser.close()
    finally:
        GUITAR_PROBE.unlink(missing_ok=True)
        PIANO_PROBE.unlink(missing_ok=True)

    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    if failed:
        print("FAILED:")
        for item in failed:
            print(" -", item)
    return 0 if not failed else 1
if __name__ == "__main__":
    raise SystemExit(main())
