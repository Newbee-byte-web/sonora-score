# -*- coding: utf-8 -*-
"""Iteration 3 acceptance: one-click installer and the Chinese 环境体检 page.

Requires a running iteration-3 server at SONORA_BASE (default 8765; use 8877
in isolation).  Never installs packages itself: installer checks use the
read-only -CheckOnly path on the already-prepared project environment.
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlparse

import requests
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "logs" / "web"
OUT.mkdir(parents=True, exist_ok=True)
BASE = os.environ.get("SONORA_BASE", "http://127.0.0.1:8765/web/").rstrip("/") + "/"
API = BASE.rsplit("/web/", 1)[0]
PORT = urlparse(API).port
sys.path.insert(0, str(ROOT / "web"))
import engine_status  # noqa: E402
import environment_check  # noqa: E402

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


def make_missing_snapshot(kind: str) -> tuple[dict, dict]:
    """Build a deterministic broken snapshot from the real engine inventory."""
    snap = copy.deepcopy(engine_status.collect_engine_status())
    if kind == "blocked":
        targets = {"onnxruntime", "demucs6s_weights"}
    else:
        targets = {"demucs6s_weights"}
    for mode in snap["modes"]:
        for req in mode["requirements"]:
            if req.get("id") in targets:
                req["ready"] = False
                if req.get("kind") == "weight":
                    req["bytes"] = 0
        mode["ready"] = all(req.get("ready") for req in mode["requirements"])
    for item in snap["cache"]["items"]:
        if item.get("id") == "demucs6s_weights":
            item["present"] = False
            item["bytes"] = 0
    snap["cache"]["totalBytes"] = sum(int(item.get("bytes") or 0) for item in snap["cache"]["items"])
    env = environment_check.collect_environment(ROOT)
    return snap, environment_check.build_environment_checkup(engine_snapshot=snap, environment=env, port=PORT)


def main() -> int:
    env = environment_check.collect_environment(ROOT)
    env_blob = json.dumps(env, ensure_ascii=False)
    check(env.get("pythonVersion", "").startswith("3.12") and env.get("pythonCompatible") is True,
          "environment snapshot reports real Python 3.12 compatibility")
    check(env.get("projectVenv") is True and env.get("venvActive") is True,
          "service is running from the project .venv")
    check(str(ROOT) not in env_blob and "C:\\Users" not in env_blob,
          "environment snapshot exposes no absolute filesystem path")
    check(env.get("installerFiles", {}).get("cmd") is True and
          env.get("installerFiles", {}).get("powershell") is True,
          "installer files are present beside the project")

    # ---- real checkup API ----
    response = requests.get(API + "/api/v1/checkup", timeout=20)
    live = response.json()
    check(response.status_code == 200 and live.get("ok") is True and live.get("version") == "0.11.1",
          "GET /api/v1/checkup returns 200 with service version 0.11.1")
    check(live.get("summary", {}).get("status") == "ready" and
          live.get("summary", {}).get("readyModes") == 2 and live.get("summary", {}).get("blocking") == 0,
          "real environment is ready in both modes")
    check(live.get("summary", {}).get("title") == "环境就绪，可以开始转谱" and
          len(live.get("checks", [])) >= 4,
          "checkup summary and base checks are in Chinese")
    checks = {item.get("id"): item for item in live.get("checks", [])}
    check(checks.get("python", {}).get("status") == "ok" and
          checks.get("venv", {}).get("status") == "ok" and
          checks.get("disk", {}).get("status") == "ok",
          "Python, .venv and disk checks are present and passing")
    check(checks.get("server", {}).get("summary") == f"127.0.0.1:{PORT} 正在响应",
          "server check reports the currently serving local port")
    check(live.get("cache", {}).get("cachedCount") == 5 and
          live.get("cache", {}).get("totalBytes") == 245150785,
          "model cache is read-only detected (5 files, 233.8 MB)")
    check(any(mode.get("id") == "guitar" and len(mode.get("requirements", [])) == 15 for mode in live.get("modes", [])),
          "both mode requirement inventories are returned")
    live_blob = json.dumps(live, ensure_ascii=False)
    check(str(ROOT) not in live_blob and "C:\\Users" not in live_blob and "E:\\" not in live_blob,
          "checkup API does not leak absolute paths")
    health = requests.get(API + "/api/v1/health", timeout=20).json()
    check(health.get("version") == "0.11.1" and "environment_checkup" in health.get("features", []) and
          "engine_repair" in health.get("features", []),
          "health advertises version 0.11.1 plus environment_checkup and engine_repair")

    # ---- pure built-in cases: blocked, warning-only, and text output ----
    _, missing = make_missing_snapshot("blocked")
    check(missing["summary"]["status"] == "blocked" and missing["summary"]["blocking"] == 1,
          "missing ONNX package is classified as a blocking problem once")
    gen = next(mode for mode in missing["modes"] if mode["id"] == "guitar")
    missing_reqs = {req["id"]: req for req in gen["requirements"] if not req["ready"]}
    check(gen["ready"] is False and "onnxruntime" in missing_reqs and "demucs6s_weights" in missing_reqs,
          "the affected guitar mode lists missing package and weight requirements")
    check("安装Sonora.cmd" in missing_reqs["onnxruntime"].get("fix", "") and
          "自动下载" in missing_reqs["demucs6s_weights"].get("fix", "") and
          "52.3 MB" in missing_reqs["demucs6s_weights"].get("fix", ""),
          "missing package and auto-downloadable weight get distinct Chinese fixes")
    check(len(missing["recommendations"]) == 2 and
          any("安装Sonora.cmd" in item for item in missing["recommendations"]) and
          any("HTDemucs_6s" in item for item in missing["recommendations"]),
          "recommendations aggregate the two next steps without duplicate package text")
    check(missing["cache"]["cachedCount"] == 4 and "HTDemucs_6s 吉他六轨分离权重" in
          next(item["label"] for item in missing["cache"]["items"] if not item["present"]),
          "cache list reflects the missing HTDemucs_6s weight")
    text = environment_check.format_checkup_text(missing)
    check("Sonora 环境体检" in text and "[缺少]" in text and "怎么办" in text and
          "模型缓存：4/5" in text,
          "installer/CLI text output includes status, missing item, fix and cache count")

    _, attention = make_missing_snapshot("caution")
    check(attention["summary"]["status"] == "attention" and attention["summary"]["blocking"] == 0 and
          attention["summary"]["warnings"] == 1,
          "missing auto-download weight alone is an attention reminder, not a blocker")
    check("一键补全" in attention["recommendations"][0] and
          "HTDemucs_6s" in attention["recommendations"][0],
          "attention recommendation explains the one-click HTDemucs_6s weight download")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)

        # ---- real API -> ready page ----
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=True)
        page = ctx.new_page()
        page_errors: list[str] = []
        checkup_requests: list[int] = []
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("response", lambda r: checkup_requests.append(r.status) if r.url.endswith("/api/v1/checkup") else None)
        page.goto(BASE + "#/checkup", wait_until="load")
        page.wait_for_selector(".checkup-result", timeout=10000)
        page.wait_for_timeout(250)
        check(page.evaluate("document.body.dataset.route") == "/checkup" and "环境体检" in page.title(),
              "环境体检 hash route renders its own title")
        check(page.locator(".site-nav .nav-link[href='#/checkup']").get_attribute("aria-current") == "page" and
              page.locator(".site-nav .nav-link").count() == 5,
              "环境体检 is the active fifth top-nav link")
        check(page.locator(".checkup-result").get_attribute("data-checkup-status") == "ready" and
              page.locator(".checkup-summary h2").inner_text() == "环境就绪，可以开始转谱",
              "ready page shows the Chinese health report summary")
        check(page.locator(".checkup-check").count() == len(live["checks"]) and
              page.locator(".checkup-check.is-ok").count() == len(live["checks"]),
              "base environment cards render all real checks as passing")
        check(page.locator(".checkup-mode").count() == 2 and page.locator(".checkup-mode.is-ok").count() == 2 and
              page.locator(".checkup-mode-state").all_inner_texts() == ["已就绪", "已就绪"],
              "both engine modes render as ready")
        check(page.locator(".checkup-cache .engine-cache-list li").count() == 5 and
          "233.8 MB" in page.locator(".checkup-cache").inner_text(),
          "model cache section shows five detected weights and 233.8 MB")
        check("安装Sonora.cmd" in page.locator(".checkup-footnote").inner_text() and
              page.locator(".checkup-head-actions [data-action='refresh-checkup']").count() == 1 and
              page.locator(".checkup-actions [data-action='refresh-checkup']").count() == 1,
              "checkup page exposes installer guidance and refresh buttons")
        check(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),
              "desktop checkup page has no horizontal overflow")
        before = len(checkup_requests)
        with page.expect_response(lambda r: r.url.endswith("/api/v1/checkup"), timeout=10000) as info:
            page.locator(".checkup-actions [data-action='refresh-checkup']").click()
        page.wait_for_timeout(200)
        check(info.value.status == 200 and len(checkup_requests) > before and
              page.locator(".checkup-summary").count() == 1,
              "重新体检 sends a fresh checkup request and re-renders the report")
        check(not page_errors, "no uncaught JavaScript errors on desktop checkup page")
        page.screenshot(path=str(OUT / "60-environment-checkup-desktop.png"))
        ctx.close()

        # ---- mobile ready page ----
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True,
                                   has_touch=True, bypass_csp=True)
        mpage = mctx.new_page()
        m_errors: list[str] = []
        mpage.on("pageerror", lambda e: m_errors.append(str(e)))
        mpage.goto(BASE + "#/checkup", wait_until="load")
        mpage.wait_for_selector(".checkup-result", timeout=10000)
        mpage.wait_for_timeout(200)
        check(mpage.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),
              "mobile checkup page has no horizontal overflow at 390px")
        check(mpage.locator(".checkup-check-grid").evaluate("e => getComputedStyle(e).gridTemplateColumns.split(' ').length") == 1 and
              mpage.locator(".checkup-mode-grid").evaluate("e => getComputedStyle(e).gridTemplateColumns.split(' ').length") == 1,
              "mobile checkup uses one-column base checks and mode cards")
        check(mpage.locator(".checkup-actions .btn").first.bounding_box()["width"] > 300,
              "mobile checkup action buttons fill the column for easy tapping")
        check(not m_errors, "no uncaught JavaScript errors on mobile checkup page")
        mpage.screenshot(path=str(OUT / "62-environment-checkup-mobile.png"), full_page=True)
        mctx.close()

        # ---- simulated real missing dependencies -> blocked UI with fixes ----
        blocked_snap, blocked = make_missing_snapshot("blocked")
        bctx = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=True)
        bpage = bctx.new_page()
        b_errors: list[str] = []
        bpage.on("pageerror", lambda e: b_errors.append(str(e)))
        bpage.route("**/api/v1/checkup",
                    lambda route: route.fulfill(status=200, content_type="application/json; charset=utf-8",
                                                body=json.dumps(blocked, ensure_ascii=False)))
        bpage.goto(BASE + "#/checkup", wait_until="load")
        bpage.wait_for_selector('.checkup-result[data-checkup-status="blocked"]', timeout=10000)
        bpage.wait_for_timeout(200)
        check(bpage.locator(".checkup-summary h2").inner_text() == "还缺运行组件，先按提示修复" and
              bpage.locator(".checkup-mode[data-checkup-mode='guitar'].is-missing").count() == 1 and
              bpage.locator(".checkup-mode[data-checkup-mode='piano'].is-ok").count() == 1,
              "blocked state names the affected mode while keeping the ready mode")
        guitar_details = bpage.locator(".checkup-mode[data-checkup-mode='guitar'] .checkup-requirements")
        check(guitar_details.get_attribute("open") is not None and
              guitar_details.locator("li.is-missing").count() == 2 and
              "ONNX Runtime" in guitar_details.inner_text() and
              "安装Sonora.cmd" in guitar_details.inner_text(),
              "blocked guitar requirements auto-open and show the package fix")
        check("HTDemucs_6s 吉他六轨分离权重" in guitar_details.inner_text() and
              "52.3 MB" in guitar_details.inner_text() and
              "一键补全" in guitar_details.inner_text(),
              "missing weight row explains the auto-download path and size")
        check(bpage.locator(".checkup-next-list li").count() == 2 and
              any("安装Sonora.cmd" in t for t in bpage.locator(".checkup-next-list li").all_inner_texts()) and
              any("HTDemucs_6s" in t for t in bpage.locator(".checkup-next-list li").all_inner_texts()),
              "blocked page gives the same two concrete next steps")
        check("4/5" in bpage.locator(".checkup-summary").inner_text() and
              bpage.locator(".checkup-cache li.missing").count() == 1,
              "blocked page reports the partially cached weight set")
        check(not b_errors, "no uncaught JavaScript errors in simulated missing environment")
        bpage.screenshot(path=str(OUT / "61-environment-checkup-missing.png"), full_page=True)
        bctx.close()

        # ---- old/broken endpoint -> readable error, not a blank page ----
        ectx = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=True)
        epage = ectx.new_page()
        epage.route("**/api/v1/checkup",
                    lambda route: route.fulfill(status=503, content_type="application/json; charset=utf-8",
                                                body=json.dumps({"ok": False, "error": "体检接口正在维护"}, ensure_ascii=False)))
        epage.goto(BASE + "#/checkup", wait_until="load")
        epage.wait_for_selector(".checkup-error", timeout=10000)
        check("体检接口正在维护" in epage.locator(".checkup-error").inner_text() and
              epage.locator(".checkup-head-actions [data-action='refresh-checkup']").count() == 1,
              "checkup API failure shows a readable error and keeps 重新体检")
        ectx.close()
        browser.close()

    # ---- Windows installer wrapper and read-only installer checks ----
    ps1 = ROOT / "InstallSonora.ps1"
    cmd = ROOT / "安装Sonora.cmd"
    check(ps1.is_file() and cmd.is_file() and ps1.read_bytes().startswith(b"\xef\xbb\xbf"),
          "安装Sonora.cmd and UTF-8-BOM PowerShell installer are present")
    lock_text = (ROOT / "requirements.lock.txt").read_text(encoding="utf-8")
    check("\ufeff" not in lock_text and "demucs==4.1.0" in lock_text and
          lock_text.rstrip().endswith("truststore==0.10.5"),
          "requirements.lock has no stray mid-file BOM that would break pip")
    ps_text = ps1.read_text(encoding="utf-8-sig")
    check(all(token in ps_text for token in ("Python 3.12", ".venv", "torch==2.4.1+cpu",
                                             "requirements.lock.txt", "--open", "模型缓存")),
          "installer includes Python check, venv, CPU deps, cache check and auto-open")
    run = subprocess.run(
        ["powershell.exe", "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-File", str(ps1), "-CheckOnly", "-NoPause", "-NoOpen", "-Port", str(PORT)],
        cwd=ROOT, capture_output=True, timeout=90,
    )
    ps_out = run.stdout.decode("utf-8", "replace")
    check(run.returncode == 0 and "Sonora 环境体检" in ps_out and "Python 3.12" in ps_out and
          "本地服务端口" in ps_out and "模型缓存" in ps_out,
          "InstallSonora.ps1 -CheckOnly runs on Windows PowerShell and prints the Chinese checkup")
    wrapper = subprocess.run(
        ["cmd.exe", "/d", "/c", str(cmd), "-CheckOnly", "-NoPause", "-NoOpen", "-Port", str(PORT)],
        cwd=ROOT, capture_output=True, timeout=90,
    )
    wrap_out = wrapper.stdout.decode("utf-8", "replace")
    check(wrapper.returncode == 0 and "Sonora 环境体检" in wrap_out and "Python 3.12" in wrap_out,
          "the user-facing 安装Sonora.cmd wrapper invokes the installer check mode")
    already = subprocess.run(
        ["powershell.exe", "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-File", str(ps1), "-Port", str(PORT), "-NoOpen", "-NoPause"],
        cwd=ROOT, capture_output=True, timeout=90,
    )
    already_out = already.stdout.decode("utf-8", "replace")
    check(already.returncode == 0 and "已经在运行" in already_out,
          "running the installer while Sonora is already running is idempotent and only opens it")

    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    if failed:
        print("FAILED:", failed)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
