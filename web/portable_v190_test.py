#!/usr/bin/env python3
"""Black-box offline piano portable acceptance (browser + localhost-only API)."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import requests
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get("SONORA_BASE", "http://127.0.0.1:8890/web/").rstrip("/") + "/"
BRIDGE = os.environ.get("SONORA_API", BASE.rsplit("/web/", 1)[0]).rstrip("/")
CLIP = Path(os.environ.get("SONORA_PORTABLE_TEST_CLIP", str(ROOT / "logs/web/portable_qa_clip.wav")))
OUT = ROOT / "logs/web/portable"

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
    OUT.mkdir(parents=True, exist_ok=True)
    health = requests.get(BRIDGE + "/api/v1/health", timeout=10).json()
    check(health.get("version") == "0.12.0", "portable health is API0.12.0 / v1.9.0")
    check({"offline_piano_portable", "no_setup_or_weight_download"}.issubset(health.get("features", [])),
          "portable profile is explicit")
    modes = health.get("transcriptionModes", [])
    check([m.get("id") for m in modes] == ["piano"] and modes[0].get("ready") is True
          and modes[0].get("missing") == [],
          "portable exposes only ready piano engine with no missing component list")
    cache = health.get("engineCache", {})
    check([i.get("id") for i in cache.get("items", [])] == ["transkun_weights", "beat_this_weights"]
          and all(i.get("present") for i in cache["items"]) and cache.get("totalBytes") == 137467119,
          "all required piano weights are bundled and detected ready")
    check(health.get("limits", {}).get("maxAudioSeconds") == 600.0, "10-minute piano limit retained")
    if not CLIP.exists():
        print("clip missing:", CLIP)
        return 2

    request_hosts: set[str] = set()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=True)
        page = context.new_page()
        errors: list[str] = []
        failed_requests: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: request_hosts.add(urlparse(r.url).hostname or ""))
        page.on("requestfailed", lambda r: failed_requests.append(r.url))

        page.goto(BASE + "#/login", wait_until="load")
        page.wait_for_selector("#authForm")
        page.locator("[data-action='fill-demo']").click()
        page.locator("#authForm button[type=submit]").click()
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=8000)
        hub = page.locator(".workspace-hub").inner_text()
        check("离线钢琴便携版" in hub and "开箱即用" in hub, "hub clearly identifies offline piano portable edition")
        check("再次下载" in hub and "不需要补下载" in hub, "hub tells novice no second download/setup is needed")
        check(page.locator("a.workspace-choice[data-workspace='guitar']").count() == 0
              and page.locator("div.workspace-choice[data-portable-unavailable='true']").count() == 1,
              "guitar is honestly disabled instead of showing missing/download prompts")
        check("未安装吉他引擎" in hub and "不提供" in hub, "portable hub explains piano-only scope")
        check("缺失" not in hub and "待补全" not in hub, "hub does not show any missing component warning")
        page.screenshot(path=str(OUT / "v190_portable_hub.png"), full_page=True)

        page.goto(BASE + "#/connect", wait_until="load")
        page.wait_for_function("document.body.dataset.route === '/connect'", timeout=5000)
        check(page.locator("#connectForm").count() == 0 and "无需运行安装器" in page.locator("#view").inner_text(),
              "engine setup page is replaced by clear no-setup-needed guidance")
        page.goto(BASE + "#/app/guitar", wait_until="load")
        page.wait_for_function("document.body.dataset.route === '/app/guitar'", timeout=5000)
        check("不含吉他转谱" in page.locator("#view").inner_text()
              and page.locator("#dropzone").count() == 0,
              "direct guitar URL cannot reach an uploader in piano-only package")

        page.goto(BASE + "#/app/piano", wait_until="load")
        page.wait_for_function("document.body.dataset.route === '/app/piano'", timeout=5000)
        page.wait_for_selector("#dropzone")
        page.locator("#fileInput").set_input_files(str(CLIP))
        page.wait_for_selector(".file-view", timeout=20000)
        page.wait_for_function("document.querySelector('#audioPreview') && isFinite(document.querySelector('#audioPreview').duration)",
                               timeout=15000)
        check(abs(page.locator("#audioPreview").evaluate("a => a.duration") - 15.0) < 0.4,
              "piano workflow accepts local audio without any setup")
        page.locator("[data-action='start-transcribe']").click()
        page.wait_for_selector("#jobView", timeout=5000)
        page.wait_for_function("() => { const j = JSON.parse(localStorage.getItem('sonora.app.v1')).activeJob; return j && j.jobId; }",
                               timeout=30000)
        first = page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).activeJob")
        job_id, score_id = first["jobId"], first["scoreId"]
        print("job", job_id, "score", score_id, flush=True)
        check(job_id.startswith("job_") and score_id.startswith("web_"), "portable UI created a real local job")

        seen: set[str] = set()
        t0 = time.time()
        while time.time() - t0 < 420:
            active = page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).activeJob")
            if active:
                seen.add(active.get("stage") or "")
                state = active.get("stageLabel") or ""
                if int(time.time() - t0) % 8 == 0:
                    print(" ", active.get("status"), active.get("stage"), state, flush=True)
            if page.evaluate("document.body.dataset.route") == "/library":
                break
            page.wait_for_timeout(1000)
        check("transkun" in seen and "beat" in seen and ("staff" in seen or "page" in seen),
              "real bundled Transkun + Beat This! phases run offline from portable runtime")
        page.wait_for_function("document.body.dataset.route === '/library'", timeout=10000)
        check(page.locator(f".project-card a[href*='{score_id}']").count() >= 1,
              "real transcribed score appears in piano library")

        cookies = "; ".join(f"{c['name']}={c['value']}" for c in context.cookies())
        final = requests.get(BRIDGE + "/api/v1/jobs/" + job_id, headers={"Cookie": cookies}, timeout=20).json()
        check(final.get("status") == "ready" and final.get("result", {}).get("noteCount", 0) > 0,
              "portable server job finished ready with recognised notes")
        result = final.get("result") or {}
        check((ROOT / "dist/jobs" / f"{score_id}.html").is_file()
              and (ROOT / "dist/jobs" / f"{score_id}.mid").is_file(),
              "portable job wrote player and MIDI under its own folder")
        detail = context.new_page()
        detail.goto(BRIDGE + f"/dist/jobs/{score_id}.html", wait_until="load")
        detail.wait_for_timeout(800)
        check("跟弹学习页" in detail.title()
              and detail.locator("#song-data").evaluate("e => JSON.parse(e.textContent).noteCount") == result.get("noteCount"),
              "real generated practice page opens from portable job")
        page.screenshot(path=str(OUT / "v190_portable_dashboard.png"), full_page=True)
        check(errors == [], f"no uncaught browser errors ({len(errors)})")
        check(all(h in ("127.0.0.1", "localhost", "", None) for h in request_hosts),
              f"all browser requests stayed local: {sorted(request_hosts)}")
        browser.close()

    check(not any(x.endswith((".onnx", ".ckpt", ".safetensors")) for x in request_hosts),
          "no model download request occurred")
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
