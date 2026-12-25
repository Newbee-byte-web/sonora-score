# -*- coding: utf-8 -*-
"""Engine-room browser + API test.

Requires a running Sonora server (default http://127.0.0.1:8765, or SONORA_BASE,
e.g. http://127.0.0.1:8877/web/).  Uses the seeded demo account and never starts
an actual model job.  Also checks the cheap filesystem readiness helper with an
empty temporary Torch Hub directory.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import struct
import sys
import time
import tempfile
import wave

import requests
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "logs" / "web"
OUT.mkdir(parents=True, exist_ok=True)
BASE = os.environ.get("SONORA_BASE", "http://127.0.0.1:8765/web/").rstrip("/") + "/"
API = BASE.rsplit("/web/", 1)[0]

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


def snap(page, name: str) -> None:
    page.wait_for_timeout(320)
    page.evaluate("() => { const t = document.getElementById('toastRoot'); if (t) t.replaceChildren(); document.documentElement.style.scrollBehavior = 'auto'; window.scrollTo(0,0); }")
    page.wait_for_timeout(130)
    page.screenshot(path=str(OUT / name), full_page=True)


def main() -> int:
    health = requests.get(API + "/api/v1/health", timeout=8).json()
    modes = health.get("transcriptionModes") or []
    mode_by_id = {m.get("id"): m for m in modes}
    cache = health.get("engineCache") or {}
    check(health.get("ok") is True and health.get("version") == "0.12.3", "health is ok and reports server 0.12.3")
    check([m.get("id") for m in modes] == ["piano", "guitar"], "health reports piano and guitar in stable order")
    check(all(m.get("ready") is True and m.get("missing") == [] for m in modes),
          "both local engines report real readiness in the full test environment")
    check(mode_by_id["piano"].get("engine") == "Transkun 2 + Beat This!" and
          mode_by_id["guitar"].get("engine") == "干净吉他：SynthTab TabCNNx4 直接六弦/品位模型；混音回退：HTDemucs_6s + Basic Pitch + TabSampler",
          "engine names are explicit for both modes")
    check(len(mode_by_id["piano"].get("requirements", [])) == 7 and
          len(mode_by_id["guitar"].get("requirements", [])) == 15,
          "health lists engine-specific requirement checks")
    items = cache.get("items") or []
    check(len(items) == 5 and all(i.get("present") is True for i in items),
          "engine cache reports five present model weights")
    check(cache.get("totalBytes") == sum(i.get("bytes", 0) for i in items) and cache.get("totalBytes", 0) > 0,
          "engine cache total equals its item sizes")
    check("C:\\" not in json.dumps(cache) and "/Users/" not in json.dumps(cache),
          "health does not expose absolute local cache paths")
    check(requests.get(API + "/api/v1/engine/log", timeout=10).status_code == 401,
          "engine log endpoint requires a signed-in session")

    # Direct helper check: an empty hub makes the two modes incomplete without
    # importing torch or touching the real cache.
    import engine_status
    with tempfile.TemporaryDirectory(prefix="sonora-empty-hub-") as td:
        empty = engine_status.collect_engine_status(torch_hub_dir=td)
        empty_modes = {m["id"]: m for m in empty["modes"]}
        check(empty_modes["piano"]["ready"] is False and "Beat This! 节拍权重" in empty_modes["piano"]["missing"],
              "empty cache makes piano missing the Beat This! weight")
        check(empty_modes["guitar"]["ready"] is False and "HTDemucs_6s 吉他六轨分离权重" in empty_modes["guitar"]["missing"],
              "empty cache makes guitar missing the HTDemucs_6s weight")
        check("SynthTab 吉他六弦/品位模型权重" in empty_modes["guitar"]["missing"],
              "empty cache also names the new SynthTab weight")
        check(empty["cache"]["totalBytes"] < cache["totalBytes"],
              "empty-hub probe reports a smaller real cache footprint")

    # A fresh account has no jobs/logs, making the 404 path deterministic.
    suffix = str(int(time.time() * 1000))
    guard_wav = Path(tempfile.gettempdir()) / f"sonora-engine-guard-{suffix}.wav"
    with wave.open(str(guard_wav), "wb") as wav_out:
        wav_out.setnchannels(1); wav_out.setsampwidth(2); wav_out.setframerate(16000)
        wav_out.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(i * 0.18))) for i in range(8000)))
    fresh = requests.Session()
    email = f"engine-section-{suffix}@sonora.app"
    rr = fresh.post(API + "/api/auth/register", json={"name": "引擎测试", "email": email, "password": "engine-pass-123"}, timeout=10)
    check(rr.status_code == 201, "fresh account for engine log isolation can register")
    no_log = fresh.get(API + "/api/v1/engine/log", timeout=10)
    check(no_log.status_code == 404 and "还没有可查看的转谱日志" in no_log.text,
          "engine log endpoint explains the no-log state for a fresh account")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 1100}, bypass_csp=True)
        page = context.new_page()
        errors: list[str] = []
        failed_requests: list[str] = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on("requestfailed", lambda req: failed_requests.append(f"{req.url} :: {req.failure}"))

        page.goto(BASE + "#/login", wait_until="load")
        page.wait_for_selector("#authForm", timeout=8000)
        page.locator("[data-action=fill-demo]").click()
        page.locator("#authForm button[type=submit]").click()
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=12000)
        page.wait_for_timeout(250)
        page.locator("a.nav-link[href='#/connect']").click()
        page.wait_for_function("document.body.dataset.route === '/connect'", timeout=5000)
        page.wait_for_timeout(400)

        check(page.title() == "转谱引擎 · Sonora 声谱", "route is titled as the engine room")
        check("两位引擎" in page.locator(".app-header h1").inner_text() and
              "各擅其长" in page.locator(".app-header h1").inner_text(), "engine page uses the new two-engine headline")
        check(page.locator(".engine-card").count() == 2, "both engine cards render before any connection test")
        check(page.locator(".engine-state").all_inner_texts() == ["待检测", "待检测"],
              "cards start in a not-yet-probed state instead of faking online readiness")
        check(page.locator(".engine-current").all_inner_texts() == ["独立工作区", "独立工作区"] and
              "双引擎就绪状态" in page.locator(".header-note").inner_text(),
              "engine room is neutral infrastructure, with neither workspace selected")
        check(page.locator("#connModel").input_value() == "transkun-2+beat-this", "connection id is still the shared bridge model id")
        check("服务模型 ID" in page.locator("label[for=connModel]").inner_text() and
              "不是转谱类型" in page.locator(".connect-form-panel .hint").inner_text(),
              "connection id is clearly distinguished from a workspace type")
        check("不是转谱类型" in page.locator(".connect-form-panel .hint").inner_text() and
              "独立提交" in page.locator(".connect-form-panel .hint").inner_text(),
              "helper text distinguishes connection id from the two independent workspaces")
        check(page.locator(".engine-inventory-empty").count() == 1 and
              "测试连接后" in page.locator(".engine-inventory-empty").inner_text(),
              "cache/diagnostics panel has an honest pre-probe empty state")
        check(page.locator("#connectForm button[type=submit]").inner_text().strip() == "测试连接",
              "connected=false submit action is labelled 测试连接")
        check(not page.evaluate("document.documentElement.scrollWidth > innerWidth"), "desktop engine page has no horizontal overflow")
        snap(page, "49-engine-section-before-test.png")

        if page.locator("#connBase").input_value() != API:
            page.fill("#connBase", API)
        page.locator("#connectForm button[type=submit]").click()
        page.wait_for_function("JSON.parse(localStorage.getItem('sonora.app.v1')).connection?.status === 'connected'", timeout=9000)
        page.wait_for_function("document.querySelector('#connResult')?.innerText.includes('2/2 个模式已就绪')", timeout=5000)
        page.wait_for_timeout(300)
        saved = page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).connection")
        check([m.get("id") for m in saved.get("modes", [])] == ["piano", "guitar"] and
              all(m.get("ready") is True for m in saved["modes"]), "successful test stores per-mode readiness")
        check(saved.get("version") == "0.12.3" and saved.get("engineCache", {}).get("items", []).__len__() == 5,
              "successful test stores engine version and cache footprint")
        check(page.locator(".engine-state").all_inner_texts() == ["已就绪", "已就绪"],
              "both cards switch to 已就绪 after the real health probe")
        check("2/2 个模式已就绪" in page.locator("#connResult").inner_text(),
              "test result explicitly states both modes are usable")
        check(page.locator("#connectForm button[type=submit]").inner_text().strip() == "重新检测" and
              "233.8 MB" in page.locator(".engine-cache-total").inner_text() and
              "5/5" in page.locator(".engine-cache-total").inner_text(),
              "recheck action and real 233.8 MB / 5-of-5 cache summary appear after test")

        for i in range(page.locator(".engine-checks").count()):
            page.locator(".engine-checks").nth(i).locator("summary").click()
            page.wait_for_timeout(80)
        piano_checks = page.locator(".engine-card.engine-piano .engine-checks li")
        guitar_checks = page.locator(".engine-card.engine-guitar .engine-checks li")
        piano_ok = page.locator(".engine-card.engine-piano .engine-checks li.ok")
        guitar_ok = page.locator(".engine-card.engine-guitar .engine-checks li.ok")
        check(piano_checks.count() == 7 and piano_ok.count() == 7,
              "piano card lists seven passing checks after expansion")
        check(guitar_checks.count() == 15 and guitar_ok.count() == 15,
              "guitar card lists fifteen passing checks after expansion")
        check("Transkun 2 权重" in piano_checks.all_inner_texts().__str__() and
              "HTDemucs_6s 吉他六轨分离权重" in guitar_checks.all_inner_texts().__str__() and
              "SynthTab 吉他六弦/品位模型权重" in guitar_checks.all_inner_texts().__str__(),
              "expanded checks name the actual model weights")
        # Collapse again for a clean showcase screenshot.
        while page.locator(".engine-checks[open]").count():
            page.locator(".engine-checks[open]").first.locator("summary").click()
            page.wait_for_timeout(80)
        snap(page, "50-engine-section-ready.png")

        # Enter the guitar workspace, then return: the engine page stays neutral.
        page.locator("a.nav-link[href='#/app']").click()
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
        page.locator(".workspace-choice[data-workspace='guitar']").click()
        page.wait_for_function("document.body.dataset.route === '/app/guitar'", timeout=5000)
        page.wait_for_timeout(350)
        page.locator("a.nav-link[href='#/connect']").click()
        page.wait_for_function("document.body.dataset.route === '/connect'", timeout=5000)
        page.wait_for_timeout(350)
        check(page.locator(".engine-current").count() == 2 and
              "当前工作台" not in page.locator(".header-note").inner_text() and
              page.locator(".engine-card.is-current").count() == 0,
              "leaving a separate workspace does not mark an engine as a shared selected mode")

        # Recheck uses the existing saved form config and produces a fresh timestamp.
        before = page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).connection.lastTestedAt")
        page.wait_for_timeout(1100)
        page.locator("#connectForm button[type=submit]").click()
        page.wait_for_function("(old) => { const c=JSON.parse(localStorage.getItem('sonora.app.v1')).connection; return c?.status === 'connected' && c.lastTestedAt !== old; }", arg=before, timeout=9000)
        check(page.locator(".engine-state").all_inner_texts() == ["已就绪", "已就绪"],
              "重新检测 keeps both engine-ready cards correct")

        # Real logs endpoint for demo should have one if prior smoke jobs exist.
        log_res = page.evaluate("async () => { const r=await fetch('/api/v1/engine/log'); const j=await r.json().catch(()=>null); return {status:r.status, body:j}; }")
        if log_res["status"] == 200:
            body = log_res["body"]
            check(bool(body.get("tail")) and body.get("jobId") and "logFile" in body,
                  "real engine log endpoint returns current user's latest log tail")
            page.locator("[data-action='view-engine-log']").click()
            page.wait_for_selector(".engine-log-pre", timeout=5000)
            check(page.locator(".modal h2").inner_text() == "最近转谱日志" and
                  len(page.locator(".engine-log-pre").inner_text()) > 0,
                  "view recent log opens an escaped in-page log viewer")
            check("仅显示当前账号的最近一条" in page.locator(".engine-log-note").inner_text(),
                  "log viewer explains its account scope and truncation")
            page.keyboard.press("Escape")
            page.wait_for_timeout(150)
        else:
            check(log_res["status"] == 404, "demo has no logs only if endpoint reports a clear 404")
            print("[INFO] demo account has no job logs in this test database; modal success path not exercised")

        # Portable page at 390px: cards stack, cache list stacks, no horizontal scroll.
        page.set_viewport_size({"width": 390, "height": 844})
        page.reload(wait_until="load")
        page.wait_for_function("document.body.dataset.route === '/connect'", timeout=6000)
        page.wait_for_timeout(700)
        check(not page.evaluate("document.documentElement.scrollWidth > innerWidth"), "mobile engine page has no horizontal overflow")
        pb = page.locator(".engine-card.engine-piano").bounding_box()
        gb = page.locator(".engine-card.engine-guitar").bounding_box()
        check(pb and gb and gb["y"] > pb["y"] + pb["height"] - 2, "engine cards stack in one column on mobile")
        cache_boxes = [page.locator(".engine-cache-list li").nth(i).bounding_box() for i in range(4)]
        check(all(b and abs(b["x"] - cache_boxes[0]["x"]) < 2 for b in cache_boxes), "model cache rows stack on mobile")
        check(page.locator(".engine-state").all_inner_texts() == ["已就绪", "已就绪"],
              "stored readiness survives mobile reload")
        snap(page, "51-engine-section-mobile.png")

        # Missing-component state and the preflight guard (no model job should be posted).
        page.set_viewport_size({"width": 1440, "height": 1000})
        page.evaluate("""() => {
          const s = JSON.parse(localStorage.getItem('sonora.app.v1'));
          const m = s.connection.modes.find(x => x.id === 'guitar');
          m.ready = false; m.missing = ['HTDemucs_6s 吉他六轨分离权重'];
          m.requirements = m.requirements.map(r => r.id === 'demucs6s_weights' ? {...r, ready: false} : r);
          localStorage.setItem('sonora.app.v1', JSON.stringify(s));
        }""")
        page.reload(wait_until="load")
        page.wait_for_function("document.body.dataset.route === '/connect'", timeout=6000)
        page.wait_for_timeout(600)
        check(page.locator(".engine-card.engine-piano .engine-state").inner_text() == "已就绪" and
              page.locator(".engine-card.engine-guitar .engine-state").inner_text() == "缺少组件",
              "missing-component state is shown per mode without hiding the healthy mode")
        check("HTDemucs_6s 吉他六轨分离权重" in page.locator(".engine-card.engine-guitar .engine-missing").inner_text(),
              "the missing engine names the exact weight it needs")
        check("1/2 个模式已就绪" in page.locator(".header-note").inner_text() or
              "1/2 个模式已就绪" in page.locator(".connect-status").inner_text(),
              "connection summaries reflect partial readiness")
        posted_jobs: list[str] = []
        page.on("request", lambda req: posted_jobs.append(req.url) if req.method == "POST" and req.url.endswith("/api/v1/jobs") else None)
        page.locator("a.nav-link[href='#/app']").click()
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
        page.locator(".workspace-choice[data-workspace='guitar']").click()
        page.wait_for_function("document.body.dataset.route === '/app/guitar'", timeout=5000)
        page.locator("#fileInput").set_input_files(str(guard_wav))
        page.wait_for_selector(".file-view", timeout=15000)
        page.wait_for_timeout(300)
        page.locator("[data-action='start-transcribe']").click()
        page.wait_for_function("document.body.dataset.route === '/connect'", timeout=5000)
        page.wait_for_timeout(250)
        toasts = page.locator("#toastRoot").inner_text()
        check("当前模式缺少组件" in toasts and "HTDemucs_6s 吉他六轨分离权重" in toasts,
              "starting an unready mode explains which component is missing")
        check(not posted_jobs, "unready mode is blocked before POST /api/v1/jobs")

        check(not errors, "no uncaught JavaScript errors during engine-room test")
        print("[INFO] failed browser requests:", failed_requests[:6])
        check(not [u for u in failed_requests if "ERR_ABORTED" not in u], "no failed browser requests during engine-room test")
        browser.close()
    guard_wav.unlink(missing_ok=True)

    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    if failed:
        print("FAILED:", failed)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
