# -*- coding: utf-8 -*-
"""Public-install UX acceptance: bundled sample works, links do not 404, missing weights get a repair button.

Run against the isolated repaired server:
    set SONORA_BASE=http://127.0.0.1:8891/web/
    .venv\\Scripts\\python.exe web\\public_portability_test.py

The repair GET/POST/health probes are route-mocked so the download size does not
slow the routine suite; a real empty-cache download is covered by live evidence.
"""
from __future__ import annotations

import json
import os
import copy
from pathlib import Path
from urllib.parse import urlparse

import requests
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get("SONORA_BASE", "http://127.0.0.1:8765/web/").rstrip("/") + "/"
API = BASE.rsplit("/web/", 1)[0]
OUT = ROOT / "logs" / "web"
passed = 0
failed: list[str] = []


def check(cond: bool, label: str) -> None:
    global passed
    if cond:
        passed += 1
        print(f"[PASS] {label}", flush=True)
    else:
        failed.append(label)
        print(f"[FAIL] {label}", flush=True)


def main() -> int:
    try:
        health = requests.get(API + "/api/v1/health", timeout=20).json()
    except Exception as exc:
        print("health request failed:", exc)
        return 2
    check(health.get("version") == "0.12.2" and health.get("ok") is True,
          "repaired service reports ok and version 0.12.2")
    check("engine_repair" in health.get("features", []) and
          "environment_checkup" in health.get("features", []),
          "health advertises engine_repair and environment_checkup")
    baseline_health = copy.deepcopy(health)

    unauth_get = requests.get(API + "/api/v1/engine/repair", timeout=10)
    check(unauth_get.status_code == 401, "repair status endpoint requires login")
    unauth_post = requests.post(API + "/api/v1/engine/repair",
                                headers={"Origin": API}, timeout=10)
    check(unauth_post.status_code == 401, "repair start endpoint requires login")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome", headless=True,
            args=["--autoplay-policy=no-user-gesture-required"],
        )
        context = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=True)
        page = context.new_page()
        page_errors: list[str] = []
        page.on("pageerror", lambda exc: page_errors.append(str(exc)))
        page.goto(BASE + "#/login", wait_until="load")
        page.fill("#authEmail", "demo@sonora.app")
        page.fill("#authPassword", "demo1234")
        page.locator("#authForm button[type=submit]").click()
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=30000)
        check(page.locator(".workspace-choice").count() == 3 and
              page.locator(".workspace-choice[data-workspace='piano']").count() == 1,
              "logged-in public build opens the three-board workspace hub")
        page.locator(".workspace-choice[data-workspace='piano']").click()
        page.wait_for_function("document.body.dataset.route === '/app/piano'", timeout=10000)
        page.wait_for_function("document.querySelector('#recentAudio').readyState >= 1", timeout=15000)
        page.wait_for_timeout(250)

        # ---- bundled original sample: playable, not the old missing One night file ----
        check(page.locator(".recent-player h3").inner_text() == "Sonora 示例练习",
              "dashboard sample card is the bundled original demo")
        check(page.locator("#recentAudio").get_attribute("src") == "assets/sonora-demo.wav",
              "sample audio is the bundled local WAV")
        duration = page.locator("#recentAudio").evaluate("a => a.duration")
        check(9 < duration < 14, f"sample audio metadata loads with a real duration ({duration:.2f}s)")
        check(not page.locator("#recentPlayBtn").is_disabled() and
              "示例音频未加载" not in page.locator("#recentPlayCaption").inner_text(),
              "sample play button is enabled with no missing-audio warning")
        page.locator("#recentPlayBtn").click()
        page.wait_for_function(
            "() => { const a=document.querySelector('#recentAudio'); return !a.paused && a.currentTime > 0.25; }",
            timeout=6000,
        )
        check(page.locator("#recentPlayBtn").get_attribute("aria-pressed") == "true" and
              "正在演奏" in page.locator("#recentPlayCaption").inner_text(),
              "clicking play actually advances sample audio and updates the caption")
        check(page.locator(".flying-note").count() > 0, "sample playback emits its note animation")
        page.locator("#recentPlayBtn").click()
        page.wait_for_timeout(160)
        check(page.locator("#recentAudio").evaluate("a => a.paused") and
              "刚才停下" in page.locator("#recentPlayCaption").inner_text(),
              "sample pause works and offers to continue")
        if (OUT / "79-public-fixed-dashboard.png").parent.is_dir():
            page.screenshot(path=str(OUT / "79-public-fixed-dashboard.png"), full_page=True)

        # ---- every sample link resolves; the old missing dist link is gone ----
        page.goto(BASE + "#/library", wait_until="load")
        page.wait_for_timeout(500)
        sample_card = page.locator(".project-card").filter(has_text="Sonora 示例练习").first
        check(sample_card.count() == 1, "library shows the bundled original sample")
        guitar_sample_card = page.locator(".project-card").filter(has_text="Sonora 吉他示例练习").first
        check(guitar_sample_card.count() == 1 and
              guitar_sample_card.locator("a", has_text="打开跟弹页").get_attribute("href") ==
              "assets/sample-sonora-guitar.html" and
              guitar_sample_card.locator("a", has_text="MIDI").get_attribute("href") ==
              "assets/sample-sonora-guitar.mid",
              "library also ships the original guitar demo audio page and MIDI")
        open_link = sample_card.locator("a", has_text="打开跟弹页")
        midi_link = sample_card.locator("a", has_text="MIDI")
        check(open_link.get_attribute("href") == "assets/sample-sonora.html",
              "library sample player link points to the bundled HTML")
        check(midi_link.get_attribute("href") == "assets/sample-sonora.mid",
              "library sample MIDI link points to the bundled MIDI")
        check(page.locator('a[href="../dist/跟弹学习页_v2.html"], a[href="../dist/跟弹学习页_v2.mid"]').count() == 0,
              "no live page links to the absent local-only One night files")
        sample_url = API + "/web/assets/sample-sonora.html"
        midi_url = API + "/web/assets/sample-sonora.mid"
        audio_url = API + "/web/assets/sonora-demo.wav"
        html_resp = requests.get(sample_url, timeout=20)
        midi_resp = requests.get(midi_url, timeout=20)
        audio_resp = requests.get(audio_url, timeout=20)
        check(html_resp.status_code == 200 and 'id="speedRange"' in html_resp.text,
              "bundled sample HTML returns 200 and contains the practice deck")
        check(midi_resp.status_code == 200 and midi_resp.content[:4] == b"MThd" and len(midi_resp.content) > 100,
              "bundled sample MIDI returns 200 with MIDI bytes")
        check(audio_resp.status_code == 200 and len(audio_resp.content) > 500000 and
              audio_resp.headers.get("Content-Type", "").startswith("audio/"),
              "bundled sample audio returns 200 as audio")
        guitar_audio = requests.get(API + "/web/assets/sonora-guitar-demo.wav", timeout=20)
        guitar_html = requests.get(API + "/web/assets/sample-sonora-guitar.html", timeout=20)
        guitar_midi = requests.get(API + "/web/assets/sample-sonora-guitar.mid", timeout=20)
        check(guitar_audio.status_code == 200 and
              guitar_audio.headers.get("Content-Type", "").startswith("audio/") and
              guitar_audio.content[:4] == b"RIFF" and len(guitar_audio.content) > 1000000,
              "bundled guitar demo WAV returns 200 as real audio")
        check(guitar_html.status_code == 200 and 'id="speedRange"' in guitar_html.text and
              "播放（原声吉他）" in guitar_html.text and "acoustic-guitar-samples" in guitar_html.text,
              "bundled guitar sample page includes its practice deck and acoustic guitar samples")
        check(guitar_midi.status_code == 200 and guitar_midi.content[:4] == b"MThd" and
              len(guitar_midi.content) > 100,
              "bundled guitar sample MIDI returns valid MIDI bytes")
        page.goto(sample_url, wait_until="load")
        page.wait_for_selector("#songTitle")
        page.wait_for_function("document.querySelector('#songTitle').textContent === 'Sonora 示例练习'", timeout=8000)
        check(page.locator("body").get_attribute("data-piano-state") in (None, "loading", "ready"),
              "bundled sample player route opens without 404")
        page.wait_for_function("document.body.dataset.pianoState === 'ready'", timeout=20000)
        check(page.locator("#speedRange").count() == 1 and page.locator("#countdownToggle").count() == 1,
              "bundled sample page has the iteration-4 practice deck")
        check(page.locator("#songTitle").inner_text() == "Sonora 示例练习", "bundled sample title is rendered")
        page.screenshot(path=str(OUT / "83-public-sample-player.png"), full_page=True)

        # ---- use a clean dashboard context to test the repair banner with mocked probes ----
        page.goto(BASE + "#/app", wait_until="load")
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=30000)
        page.wait_for_timeout(300)
        # fresh context below, because navigating to app in this page has stale connection state
        context.close()
        context = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=True)
        page = context.new_page()
        page.on("pageerror", lambda exc: page_errors.append(str(exc)))
        page.goto(BASE + "#/login", wait_until="load")
        page.fill("#authEmail", "demo@sonora.app")
        page.fill("#authPassword", "demo1234")
        page.locator("#authForm button[type=submit]").click()
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=30000)

        def fake_health(route):
            data = copy.deepcopy(baseline_health)
            data["engineReady"] = bool(repaired)
            for mode in data.get("transcriptionModes", []):
                for req in mode.get("requirements", []):
                    if req.get("id") in ("beat_this_weights", "demucs6s_weights", "synthtab_weights"):
                        req["ready"] = bool(repaired)
                        req["bytes"] = {"beat_this_weights": 81058141,
                                        "demucs6s_weights": 54885744,
                                        "synthtab_weights": 52567478}[req["id"]] if repaired else 0
                mode["ready"] = bool(repaired) or all(
                    r.get("ready") for r in mode.get("requirements", []))
                mode["missing"] = [] if mode["ready"] else (
                    ["Beat This! 节拍权重"] if mode.get("id") == "piano" else
                    ["HTDemucs_6s 吉他六轨分离权重", "SynthTab 吉他六弦/品位模型权重", "Beat This! 节拍权重"])
            for item in data.get("engineCache", {}).get("items", []):
                if item.get("id") in ("beat_this_weights", "demucs6s_weights", "synthtab_weights"):
                    item["present"] = bool(repaired)
                    item["bytes"] = {"beat_this_weights": 81058141,
                                     "demucs6s_weights": 54885744,
                                     "synthtab_weights": 52567478}[item["id"]] if repaired else 0
            items = data.get("engineCache", {}).get("items", [])
            data["engineCache"]["totalBytes"] = sum(int(i.get("bytes", 0)) for i in items if i.get("present"))
            route.fulfill(status=200, content_type="application/json",
                          body=json.dumps(data, ensure_ascii=False))

        target_list = [
            {"id": "beat_this_weights", "label": "Beat This! 节拍权重", "bytes": 81058141},
            {"id": "demucs6s_weights", "label": "HTDemucs_6s 吉他六轨分离权重", "bytes": 54885744},
            {"id": "synthtab_weights", "label": "SynthTab 吉他六弦/品位模型权重", "bytes": 52567478},
        ]
        total = sum(x["bytes"] for x in target_list)
        repair = {
            "status": "idle", "message": "模拟状态", "error": "", "phase": "", "currentId": "",
            "currentLabel": "", "targets": [], "completedBytes": 0, "totalBytes": 0,
            "startedAt": None, "finishedAt": None, "missingWeightIds": [], "manualRequired": [],
        }
        repairing = False
        repaired = False
        repair_polls = 0
        repair_posts = 0

        def fake_repair(route):
            nonlocal repairing, repaired, repair_polls, repair_posts
            if route.request.method == "POST":
                repair_posts += 1
                repairing = True
                repair_polls = 0
                repair.update(status="running", message="正在准备下载缺失的模型权重…", targets=target_list,
                              totalBytes=total, completedBytes=0, phase="preparing",
                              startedAt="2026-12-21T20:50:00", finishedAt=None, error="",
                              currentLabel="Beat This! 节拍权重")
                route.fulfill(status=202, content_type="application/json",
                              body=json.dumps({"ok": True, "repair": repair}, ensure_ascii=False))
                return
            if repairing and not repaired:
                repair_polls += 1
                if repair_polls == 1:
                    repair.update(status="running", completedBytes=50000000, phase="downloading",
                                  currentLabel="Beat This! 节拍权重")
                else:
                    repaired = True
                    repair.update(status="completed", completedBytes=total, phase="done",
                                  message="缺失权重已补全，可以重新检测。", currentId="",
                                  currentLabel="", finishedAt="2026-12-21T20:50:09")
                route.fulfill(status=200, content_type="application/json",
                              body=json.dumps({"ok": True, "repair": repair}, ensure_ascii=False))
                return
            route.fulfill(status=200, content_type="application/json",
                          body=json.dumps({"ok": True, "repair": repair}, ensure_ascii=False))

        page.route("**/api/v1/health", fake_health)
        page.route("**/api/v1/engine/repair", fake_repair)
        page.goto(BASE + "#/connect", wait_until="load")
        page.wait_for_selector("#connectForm")
        page.fill("#connBase", API)
        page.get_by_role("button", name="测试连接").click()
        page.wait_for_function("document.querySelector('#connResult').textContent.includes('0/2')", timeout=10000)
        page.wait_for_function("!document.querySelector('#engineRepair').hidden", timeout=8000)
        banner = page.locator("#engineRepair").inner_text()
        check("可一键补全" in banner and "一键补全 3 项权重" in banner,
              "missing weights show a prominent one-click repair action")
        check("Beat This! 节拍权重" in banner and "HTDemucs_6s 吉他六轨分离权重" in banner and
              "SynthTab 吉他六弦/品位模型权重" in banner and
              "77.3 MB" in banner and "52.3 MB" in banner and "50.1 MB" in banner,
              "repair banner names all three missing weights and their sizes")
        page.screenshot(path=str(OUT / "80-public-fixed-missing-weights.png"), full_page=True)
        page.locator('[data-action="engine-repair"]').click()
        page.wait_for_function("document.querySelector('#engineRepair').dataset.repairStatus === 'running'", timeout=5000)
        check(repair_posts == 1, "repair button sends one POST /api/v1/engine/repair request")
        check(page.locator("#engineRepair .engine-repair-progress").count() == 1 and
              page.locator("#engineRepair .engine-repair-actions button").first.is_disabled(),
              "running repair shows progress bar and disables the action")
        page.wait_for_function("document.querySelector('#engineRepair').innerText.includes('下载中')", timeout=5000)
        check("Beat This! 节拍权重 下载中" in page.locator("#engineRepair").inner_text(),
              "progress text names the active weight download")
        page.wait_for_function("document.querySelector('#engineRepair').dataset.repairStatus === 'completed'", timeout=7000)
        page.wait_for_function("document.querySelector('#connResult')?.innerText.includes('2/2 个模式已就绪')", timeout=10000)
        page.wait_for_timeout(400)
        check(page.locator(".engine-state").all_inner_texts() == ["已就绪", "已就绪"],
              "repair completion automatically retests and both engine cards become ready")
        check("模型权重已补全" in page.locator("#engineRepair").inner_text(),
              "completed repair banner confirms the outcome")
        check(repair_polls >= 2, "the frontend polls repair status until completion")
        page.screenshot(path=str(OUT / "82-public-repair-complete.png"), full_page=True)
        check(len(page_errors) == 0, f"no uncaught JS errors in public repair flow ({len(page_errors)})")

        context.close()
        browser.close()

    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    if failed:
        print("FAILED:", failed)
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
