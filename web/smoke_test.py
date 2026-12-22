# -*- coding: utf-8 -*-
"""Browser smoke test for the Sonora front-end prototype.

Run from the project root with the Sonora app server running (default http://127.0.0.1:8765):
    .venv\\Scripts\\python.exe web\\smoke_test.py

The test uses a fresh browser storage context each time and real account endpoints.
Set SONORA_BASE to use a separate test server, e.g. http://127.0.0.1:8877/web/.
It intercepts health and job endpoints so this fast UI test does not run the real CPU model.
See `bridge_smoke_test.py` for the real browser → bridge → Transkun end-to-end test.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "logs" / "web"
OUT.mkdir(parents=True, exist_ok=True)
BASE = os.environ.get("SONORA_BASE", "http://127.0.0.1:8765/web/").rstrip("/") + "/"
API_ORIGIN = BASE.rsplit("/web/", 1)[0]
AUDIO = ROOT / "曲目" / "clean01" / "00_source.mp3"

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


def route_to(page, path: str) -> None:
    page.evaluate("(p) => { location.hash = p; }", path)
    page.wait_for_function("(p) => document.body.dataset.route === p", arg=path, timeout=5000)
    page.wait_for_timeout(120)


def snap(page, name: str, full: bool = True) -> None:
    page.wait_for_timeout(580)
    page.evaluate("() => { const t = document.getElementById('toastRoot'); if (t) t.innerHTML = ''; }")
    page.evaluate("() => window.scrollTo(0, 0)")
    page.wait_for_timeout(60)
    page.screenshot(path=str(OUT / name), full_page=full)


def main() -> int:
    with sync_playwright() as p:
        suffix = str(int(time.time()))
        ui_job_id = f"job_ui_test_{suffix}"
        ui_score_id = f"web_ui_test_{suffix}"
        ui_title = f"UI Smoke Test {suffix}"
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=True)
        page = context.new_page()
        page_errors: list[str] = []
        console_errors: list[str] = []
        requests: list[str] = []
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("request", lambda r: requests.append(r.url))

        # 1. Landing + guest navigation
        page.goto(BASE, wait_until="load")
        page.wait_for_timeout(350)
        check("Sonora" in page.title() and "声谱" in page.title(), "landing title contains Sonora / 声谱")
        check("把每一段旋律" in page.locator("h1").inner_text(), "landing hero headline is present")
        check(page.locator(".site-nav .nav-link").count() == 5 and
              page.locator(".site-nav .nav-link[href='#/checkup']").count() == 1,
              "landing top nav has 5 links including 环境体检")
        check(page.locator(".site-nav .avatar-btn").count() == 1, "landing top nav has avatar control")
        check(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "landing has no horizontal overflow at 1440")
        snap(page, "01-landing.png")
        page.locator(".avatar-btn").click()
        page.wait_for_timeout(180)
        check(page.locator("#accountMenu").is_visible(), "guest avatar opens account menu")
        check(page.locator("#accountMenu a[href='#/login']").count() == 1, "guest menu exposes login")
        page.locator("#accountMenu a[href='#/login']").click()
        page.wait_for_function("document.body.dataset.route === '/login'", timeout=4000)
        check(page.locator("#navRoot").is_hidden(), "auth page hides the main navigation")
        check(page.locator("#authForm").count() == 1, "login form is present")
        snap(page, "02-login.png")

        # 2. Wrong password, then demo login
        page.fill("#authEmail", "demo@sonora.app")
        page.fill("#authPassword", "wrong-password")
        page.locator("#authForm button[type=submit]").click()
        page.wait_for_selector(".form-error.show", timeout=3000)
        check("不正确" in page.locator(".form-error").inner_text(), "wrong login shows a friendly error")
        page.locator("[data-action='fill-demo']").click()
        page.locator("#authForm button[type=submit]").click()
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
        page.wait_for_timeout(400)
        check("林夏" in page.locator(".app-header h1").inner_text(), "demo login lands on dashboard with account name")
        check(page.locator(".avatar-btn").count() == 1, "dashboard nav has avatar")
        cookies = context.cookies()
        session_cookie = next((c for c in cookies if c["name"] == "sonora_session"), None)
        check(session_cookie is not None and session_cookie.get("httpOnly") is True,
              "server login sets an HttpOnly sonora_session cookie")
        snap(page, "04-dashboard.png")

        # 3. Avatar menu → profile → close; menu → switch modal
        page.locator(".avatar-btn").click()
        page.wait_for_timeout(160)
        check(page.locator("#accountMenu").is_visible(), "logged-in avatar opens account menu")
        menu_text = page.locator("#accountMenu").inner_text()
        check(all(t in menu_text for t in ("个人信息", "切换账号", "退出登录")), "avatar menu has personal info / switch / logout")
        snap(page, "09-avatar-menu.png", full=False)
        page.locator("#accountMenu [data-action='open-profile']").click()
        page.wait_for_selector(".modal[role=dialog]", timeout=3000)
        check("demo@sonora.app" in page.locator(".profile-hero").inner_text(), "profile modal shows account email")
        check("SQLite" in page.locator(".profile-fields").inner_text(), "profile modal labels the SQLite server account")
        snap(page, "06-profile.png")
        page.keyboard.press("Escape")
        page.wait_for_timeout(160)
        check(page.locator("#modalRoot .modal").count() == 0, "Escape closes profile modal")

        # Enter the piano-only workspace from the three-board hub.
        page.locator(".workspace-choice[data-workspace='piano']").click()
        page.wait_for_function("document.body.dataset.route === '/app/piano'", timeout=5000)
        page.wait_for_selector("#dropzone", timeout=5000)

        # 4. Audio import: native file chooser input, WebAudio decode, waveform, draft
        page.locator("#fileInput").set_input_files(str(AUDIO))
        page.wait_for_selector(".file-view", timeout=20000)
        page.wait_for_function(
            "() => { const a = document.querySelector('#audioPreview'); return a && isFinite(a.duration) && a.duration > 100; }",
            timeout=15000,
        )
        check("00_source.mp3" == page.locator(".file-name strong").inner_text(), "imported audio filename is shown")
        check("04:11.6" in page.locator(".file-name small").inner_text(), "decoded duration is shown")
        audio_duration = page.locator("#audioPreview").evaluate("a => a.duration")
        check(abs(audio_duration - 251.565) < 0.5, "HTML audio preview exposes real duration")
        wave_info = page.locator("#waveCanvas").evaluate("c => [c.width, c.height]")
        check(wave_info[0] > 100 and wave_info[1] > 50, "waveform canvas has been drawn")
        check(page.locator("#audioPreview").get_attribute("src").startswith("blob:"), "audio preview uses a local blob URL (no upload yet)")
        check(page.locator("#jobTitleInput").input_value() == "00 source", "upload suggests an editable title from the filename")
        page.fill("#jobTitleInput", ui_title)
        check(page.locator("#jobTitleInput").input_value() == ui_title, "score title field accepts an edited title")
        snap(page, "05-upload.png")
        page.locator("[data-action='save-draft']").click()
        page.wait_for_function("JSON.parse(localStorage.getItem('sonora.app.v1')).drafts.length === 1", timeout=5000)
        page.wait_for_timeout(350)
        check(page.locator("[data-action='save-draft']").is_disabled(), "saved draft button becomes disabled")
        check("草稿已保存" in page.locator(".file-foot").inner_text(), "saved-draft tag appears on file card")

        # 5. Library, hard reload, IndexedDB draft resume
        page.locator("a.nav-link[href='#/library']").click()
        page.wait_for_function("document.body.dataset.route === '/library'", timeout=5000)
        page.wait_for_timeout(200)
        check(page.locator(".project-card").count() == 3, "library shows both built-in samples + saved piano draft")
        check(page.locator("[data-action='resume-draft']").count() == 1, "saved draft offers resume button")
        snap(page, "07-library.png")
        page.reload(wait_until="load")
        page.wait_for_timeout(400)
        check("林夏" in page.locator(".avatar-btn").inner_text(), "session survives a reload")
        check(page.locator("[data-action='resume-draft']").count() == 1, "draft metadata survives a reload")
        page.locator("[data-action='resume-draft']").click()
        page.wait_for_function("document.body.dataset.route === '/app/piano'", timeout=5000)
        page.wait_for_selector(".file-view", timeout=8000)
        page.wait_for_timeout(300)
        check("00_source.mp3" == page.locator(".file-name strong").inner_text(), "resumed draft restores audio file from IndexedDB")
        check(page.locator("#audioPreview").get_attribute("src").startswith("blob:"), "resumed audio has a playable blob URL")
        check(page.locator("#jobTitleInput").input_value() == ui_title, "resumed draft restores its edited title")

        # 6. Logout; protected route; login with pending next
        page.locator(".avatar-btn").click()
        page.locator("#accountMenu [data-action='logout']").click()
        page.wait_for_function("document.body.dataset.route === '/'", timeout=5000)
        check(page.locator(".avatar.guest").count() >= 1, "logout returns to landing with guest avatar")
        check(page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).sessionEmail") is None, "logout clears session")
        check(not any(c["name"] == "sonora_session" for c in context.cookies()), "server logout clears the session cookie")
        page.evaluate("location.hash = '#/library'")
        page.wait_for_function("document.body.dataset.route === '/login'", timeout=5000)
        check(page.url.endswith("#/login"), "protected route redirects to login")
        page.locator("[data-action='fill-demo']").click()
        page.locator("#authForm button[type=submit]").click()
        page.wait_for_function("document.body.dataset.route === '/library'", timeout=5000)
        check(page.url.endswith("#/library"), "login returns to protected destination")

        # 7. Register a new local demo account + validation
        page.locator(".avatar-btn").click()
        page.locator("#accountMenu [data-action='logout']").click()
        page.wait_for_function("document.body.dataset.route === '/'", timeout=5000)
        route_to(page, "/register")
        check(page.locator("#authForm input").count() == 5, "register form has name/email/password/confirm/checkbox")
        snap(page, "03-register.png")
        unique = f"smoke-{int(time.time())}@sonora.app"
        page.fill("#authName", "测试声纹")
        page.fill("#authEmail", unique)
        page.fill("#authPassword", "sonora1234")
        page.fill("#authConfirm", "different1234")
        page.locator("input[name=agree]").check()
        page.locator("#authForm button[type=submit]").click()
        page.wait_for_selector(".form-error.show", timeout=3000)
        check("不一致" in page.locator(".form-error").inner_text(), "register validation catches mismatched passwords")
        page.fill("#authConfirm", "sonora1234")
        page.locator("#authForm button[type=submit]").click()
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=6000)
        page.wait_for_timeout(300)
        check("测试声纹" in page.locator(".app-header h1").inner_text(), "new server account registers and logs in")
        server_email = page.evaluate("async () => { const r = await fetch('/api/auth/me', { credentials: 'include' }); const j = await r.json(); return j.user && j.user.email; }")
        check(server_email == unique, "new account has an active HttpOnly session on the server")

        # 8. Switch account modal (new account → demo account)
        page.locator(".avatar-btn").click()
        page.locator("#accountMenu [data-action='open-switch']").click()
        page.wait_for_selector(".account-choice", timeout=3000)
        check(page.locator(".account-choice").count() >= 3, "switch-account modal lists remembered accounts")
        check(page.locator(".account-choice.current").count() == 1, "switch modal marks the current account")
        snap(page, "10-switch-account.png")
        page.locator("[data-action='switch-account'][data-email='demo@sonora.app']").click()
        page.wait_for_function("document.body.dataset.route === '/login'", timeout=6000)
        page.wait_for_timeout(200)
        check(page.locator("#authEmail").input_value() == "demo@sonora.app", "switch account pre-fills target email")
        check(page.locator("#authPassword").input_value() == "", "switch account still requires the target password")
        page.fill("#authPassword", "demo1234")
        page.locator("#authForm button[type=submit]").click()
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=6000)
        page.wait_for_timeout(300)
        check("林夏" in page.locator(".app-header h1").inner_text(), "switch account changes the active account")
        # Switching accounts clears the in-memory draft (it stays in IndexedDB for its owner).
        page.locator("a.nav-link[href='#/library']").click()
        page.wait_for_function("document.body.dataset.route === '/library'", timeout=5000)
        check(page.locator("[data-action='resume-draft']").count() == 1, "draft stays in library for its original owner")
        page.locator("[data-action='resume-draft']").click()
        page.wait_for_function("document.body.dataset.route === '/app/piano'", timeout=5000)
        page.wait_for_selector(".file-view", timeout=8000)
        page.wait_for_timeout(300)
        check("00_source.mp3" == page.locator(".file-name strong").inner_text(), "switched-back owner can resume the draft")

        # 9. API connection page: guide, default config, real fetch mocked only for success path
        page.locator("a.nav-link[href='#/connect']").click()
        page.wait_for_function("document.body.dataset.route === '/connect'", timeout=5000)
        page.wait_for_timeout(200)
        check(page.locator("input[name=connProvider]").count() == 2, "connect page offers two provider choices")
        check(page.locator("#connBase").input_value() == "http://127.0.0.1:8765", "connect page pre-fills local bridge URL")
        check(page.locator("#connModel").input_value() == "transkun-2+beat-this", "connect page pre-fills current model")
        check("测试连接" in page.locator("#connectForm").inner_text(), "connect page has a test-connection action")
        check(page.locator(".guide-list li").count() == 3, "connect page shows 3-step guide")
        snap(page, "08-connect.png")

        # Use the real app-server health endpoint. If the test server is not on
        # 8765, point the connection field at its origin for this test run.
        if page.locator("#connBase").input_value() != API_ORIGIN:
            page.fill("#connBase", API_ORIGIN)
        page.locator("#connectForm button[type=submit]").click()
        page.wait_for_function("document.querySelector('.connect-status')?.innerText.includes('已连接模型')", timeout=5000)
        check(page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).connection.status") == "connected", "successful health test marks connection connected")
        page.wait_for_timeout(200)
        snap(page, "11-connect-connected.png")
        page.locator("a.nav-link[href='#/app']").click()
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
        page.locator(".workspace-choice[data-workspace='piano']").click()
        page.wait_for_function("document.body.dataset.route === '/app/piano'", timeout=5000)
        page.wait_for_timeout(300)
        check(page.locator(".sidebar-stack .status-orb").count() == 1, "dashboard sidebar reflects linked engine")
        check("已连接模型" in page.locator(".sidebar-stack").inner_text(), "dashboard reports connected model after test")
        check(page.locator(".file-view").count() == 1, "draft audio is still loaded before starting a job")

        job_state = {"post_seen": False, "polls": 0, "allow_ready": False}

        def jobs_api(route):
            req = route.request
            headers = {"Access-Control-Allow-Origin": "*"}
            if req.method == "POST" and req.url.endswith("/api/v1/jobs"):
                job_state["post_seen"] = True
                body = req.post_data_buffer or b""
                check(b'name="audio"' in body and b'name="model"' in body and b'transkun-2+beat-this' in body,
                      "start-transcribe posts real multipart audio + model to jobs API")
                check(b'name="title"' in body and ui_title.encode("utf-8") in body,
                      "start-transcribe posts the edited title in multipart form")
                route.fulfill(status=202, content_type="application/json", headers=headers,
                              body=json.dumps({"ok": True, "jobId": ui_job_id, "scoreId": ui_score_id,
                                               "status": "queued", "progress": 0, "stage": "queued",
                                               "stageLabel": "已排队，等待转谱槽位", "createdAt": "2026-12-19T20:00:00"}))
                return
            if req.method == "GET" and f"/api/v1/jobs/{ui_job_id}" in req.url:
                job_state["polls"] += 1
                if job_state["polls"] == 1 or not job_state["allow_ready"]:
                    payload = {"jobId": ui_job_id, "scoreId": ui_score_id, "status": "processing",
                               "progress": 42, "stage": "transkun", "stageLabel": "Transkun 正在识别钢琴音符"}
                else:
                    payload = {"jobId": ui_job_id, "scoreId": ui_score_id, "status": "ready", "progress": 100,
                               "stage": "done", "stageLabel": "转谱完成", "result": {
                                   "scoreId": ui_score_id, "title": ui_title, "artist": "", "durationSec": 30.0,
                                   "noteCount": 193, "measureCount": 12, "bpm": 83.33, "key": "G major",
                                   "buildId": "ui-smoke", "playerUrl": "../dist/跟弹学习页_v2.html",
                                   "midiUrl": "../dist/跟弹学习页_v2.mid", "createdAt": "2026-12-19T20:00:01"}}
                route.fulfill(status=200, content_type="application/json", headers=headers,
                              body=json.dumps(payload, ensure_ascii=False))
                return
            route.continue_()

        page.route(re.compile(re.escape(API_ORIGIN) + r"/api/v1/jobs(?:/" + re.escape(ui_job_id) + r")?$"), jobs_api)
        page.locator("[data-action='start-transcribe']").click()
        page.wait_for_selector("#jobView", timeout=5000)
        page.wait_for_function("document.querySelector('#jobStageLabel')?.innerText.includes('Transkun')", timeout=30000)
        check(job_state["post_seen"], "job API received a POST from the browser")
        check("42%" in page.locator("#jobPercent").inner_text(), "job progress UI paints returned progress")
        check("Transkun" in page.locator("#jobStageLabel").inner_text(), "job progress UI paints stage label")
        snap(page, "15-job-progress.png")
        page.reload(wait_until="load")
        page.wait_for_selector("#jobView", timeout=8000)
        check(page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).activeJob?.jobId") == ui_job_id,
              "jobId persists through a page reload")
        check("42%" in page.locator("#jobPercent").inner_text() and "Transkun" in page.locator("#jobStageLabel").inner_text(),
              "job progress panel restores after a mid-job reload")
        job_state["allow_ready"] = True
        page.wait_for_function("document.body.dataset.route === '/library'", timeout=10000)
        page.wait_for_timeout(300)
        check(job_state["polls"] >= 2, "frontend polls job status until ready")
        check(page.locator(".project-card").filter(has_text=ui_title).count() == 1, "ready job is saved into the account library")
        check(page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).activeJob === null"), "completed job clears activeJob")
        check(page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).drafts.length === 0"), "completed job removes its audio draft")
        remote_scores = page.evaluate("async () => { const r = await fetch('/api/scores', { credentials: 'include' }); return (await r.json()).scores || []; }")
        check(any(s.get("id") == ui_score_id and s.get("ownerEmail") == "demo@sonora.app" for s in remote_scores),
              "completed job is synced to the per-user server score library")
        snap(page, "16-job-result-library.png")
        page.locator(f".project-card [data-action='delete-project'][data-id='{ui_score_id}']").click()
        page.wait_for_selector(".modal[role=dialog]", timeout=3000)
        check(ui_title in page.locator(".modal").inner_text(), "delete-project confirmation names the score")
        page.locator(".modal [data-action='confirm-delete-project']").click()
        page.wait_for_timeout(500)
        check(page.locator(".project-card").filter(has_text=ui_title).count() == 0, "delete-project removes the card from the library")
        remaining_scores = page.evaluate("async () => { const r = await fetch('/api/scores', { credentials: 'include' }); return (await r.json()).scores || []; }")
        check(not any(s.get("id") == ui_score_id for s in remaining_scores), "delete-project removes the score from the server library")
        page.locator("a.nav-link[href='#/connect']").click()
        page.wait_for_function("document.body.dataset.route === '/connect'", timeout=4000)
        page.locator("[data-action='disconnect']").click()
        page.wait_for_timeout(300)
        check(page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).connection === null"), "disconnect clears model connection")

        # 10. Mobile layout
        mobile_ctx = browser.new_context(viewport={"width": 390, "height": 844}, bypass_csp=True)
        mobile = mobile_ctx.new_page()
        mobile.goto(BASE, wait_until="load")
        mobile.wait_for_timeout(400)
        check(mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "landing has no horizontal overflow at 390px")
        check(mobile.locator(".nav-toggle").is_visible(), "mobile nav toggle is visible")
        snap(mobile, "12-mobile-landing.png")
        mobile.locator(".nav-toggle").click()
        check(mobile.locator("#navShell").is_visible(), "mobile navigation opens")
        snap(mobile, "14-mobile-menu.png")
        check(mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "opened mobile navigation has no horizontal overflow")
        mobile.locator(".avatar-btn").click()
        mobile.locator("#accountMenu a[href='#/login']").click()
        mobile.wait_for_function("document.body.dataset.route === '/login'", timeout=4000)
        check(mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "login has no horizontal overflow at 390px")
        snap(mobile, "13-mobile-login.png")
        mobile.close()
        mobile_ctx.close()

        remote = sorted({u for u in requests if u.startswith(("http://", "https://")) and not u.startswith("http://127.0.0.1:")})
        check(not remote, f"no off-localhost network requests ({len(remote)})")
        unexpected_console = [text for text in console_errors if "Failed to load resource" not in text]
        check(page_errors == [], f"no uncaught JavaScript errors ({len(page_errors)})")
        check(unexpected_console == [], f"no unexpected console errors ({len(unexpected_console)})")
        browser.close()

    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    if failed:
        print("FAILED:", "; ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
