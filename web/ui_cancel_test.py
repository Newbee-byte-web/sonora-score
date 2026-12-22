# -*- coding: utf-8 -*-
"""Browser-level cancellation test against a real running app server.

Run from project root while the server is running (default http://127.0.0.1:8765):
    .venv\\Scripts\\python.exe web\\ui_cancel_test.py
Or against an isolated server on 8877: --base http://127.0.0.1:8877

Logs in as demo, starts a real 15-second Transkun job, clicks the UI cancel
button, confirms, waits for the cancelled state, and checks that the draft
survived. Takes ~15-60 seconds on CPU.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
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
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8765")
    args = parser.parse_args()
    api = args.base.rstrip("/")
    base = api + "/web/"
    clip = ROOT / "logs" / "web" / "Bridge E2E 15s.wav"
    out = ROOT / "logs" / "web"
    if not clip.is_file():
        print("Missing test clip:", clip); return 1

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=True)
        page = ctx.new_page()
        page_errors: list[str] = []
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.goto(base + "#/login", wait_until="load")
        page.wait_for_selector("#authForm")
        page.locator("[data-action='fill-demo']").click()
        page.locator("#authForm button[type=submit]").click()
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=6000)
        page.locator(".workspace-choice[data-workspace='piano']").click()
        page.wait_for_function("document.body.dataset.route === '/app/piano'", timeout=5000)
        page.wait_for_selector("#dropzone")

        page.locator("a.nav-link[href='#/connect']").click()
        page.wait_for_selector("#connectForm")
        page.fill("#connBase", api)
        page.locator("#connectForm button[type=submit]").click()
        page.wait_for_function("document.querySelector('.connect-status')?.innerText.includes('已连接模型')", timeout=10000)
        page.locator("a.nav-link[href='#/app']").click()
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
        page.locator(".workspace-choice[data-workspace='piano']").click()
        page.wait_for_function("document.body.dataset.route === '/app/piano'", timeout=5000)
        page.wait_for_selector("#dropzone")

        page.locator("#fileInput").set_input_files(str(clip))
        page.wait_for_selector(".file-view", timeout=20000)
        page.wait_for_function("document.querySelector('#audioPreview') && isFinite(document.querySelector('#audioPreview').duration)", timeout=15000)
        page.fill("#jobTitleInput", "UI Cancel E2E " + str(int(time.time())))
        page.locator("[data-action='start-transcribe']").click()
        page.wait_for_selector("#jobView", timeout=6000)
        page.wait_for_function("document.querySelector('#jobStageCode')?.innerText === 'transkun'", timeout=150000)
        state = page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1'))")
        job_id = state["activeJob"]["jobId"]
        check(bool(job_id), "real job reached processing in the browser")
        page.wait_for_selector("[data-action='cancel-job']", timeout=3000)
        page.locator("[data-action='cancel-job']").click()
        page.wait_for_selector(".modal[role=dialog]", timeout=3000)
        check("取消这次转谱" in page.locator(".modal").inner_text(), "cancel confirmation modal is shown")
        page.locator(".modal [data-action='confirm-cancel-job']").click()
        page.wait_for_function("document.querySelector('#jobView')?.dataset.status === 'cancelled'", timeout=20000)
        page.wait_for_timeout(400)
        state = page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1'))")
        check(state["activeJob"]["status"] == "cancelled", "UI receives the cancelled job state")
        check(state["activeJob"].get("result") is None, "cancelled UI job has no result")
        check(len(state["drafts"]) == 1, "cancellation keeps the audio draft")
        check("已取消" in page.locator("#jobView").inner_text(), "cancelled job panel is rendered")
        remote = page.evaluate("async id => { const r = await fetch('/api/v1/jobs/' + encodeURIComponent(id), { credentials: 'include' }); return await r.json(); }", job_id)
        check(remote.get("status") == "cancelled", "server job record says cancelled")
        check(page_errors == [], f"no uncaught JS errors during UI cancel ({len(page_errors)})")
        page.screenshot(path=str(out / "20-ui-job-cancelled.png"), full_page=True)
        browser.close()

    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    if failed:
        print("FAILED:", "; ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
