# -*- coding: utf-8 -*-
"""Real end-to-end test: browser → local bridge → Transkun/Beat This! → new player.

Prerequisites (project root):
    .venv\\Scripts\\python.exe web\\bridge_server.py
    # unified server serves web UI + accounts + transcription API at 127.0.0.1:8765

The test uses ``logs/web/Bridge E2E 15s.wav`` (a short excerpt of the user's
own clean01 audio) and takes roughly 1-2 minutes because the real CPU model runs.
It uses a fresh browser context, so it never writes the user's real browser profile.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import urljoin

import soundfile as sf
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "logs" / "web"
CLIP = OUT / "Bridge E2E 15s.wav"
TITLE = "Bridge E2E 15s"
BASE = os.environ.get("SONORA_BASE", "http://127.0.0.1:8765/web/").rstrip("/") + "/"
BRIDGE = os.environ.get("SONORA_API", "http://127.0.0.1:8765").rstrip("/")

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


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if not CLIP.exists():
        data, sr = sf.read(ROOT / "曲目" / "clean01" / "00_audio.wav", dtype="float32",
                           always_2d=True, start=0, stop=15 * 44100)
        sf.write(CLIP, data, sr, subtype="PCM_16")
        print("created", CLIP)

    protected = [
        ROOT / "dist" / "跟弹学习页_v2.html",
        ROOT / "dist" / "跟弹学习页_v2.mid",
        ROOT / "docs" / "index.html",
        ROOT / "docs" / "跟弹学习页_v2.mid",
        ROOT / "曲目" / "clean01" / "60_roll.json",
        ROOT / "曲目" / "clean01" / "60_export_log.json",
        ROOT / "曲目" / "clean01" / "44_score_export.mid",
    ]
    before = {p: sha(p) for p in protected}

    with urllib.request.urlopen(BRIDGE + "/api/v1/health", timeout=10) as r:
        health = json.load(r)
    check(r.status == 200 and health.get("ok") is True, "bridge health returns ok=true")
    check(health.get("models", [{}])[0].get("id") == "transkun-2+beat-this", "bridge advertises the current pipeline model")
    check(health.get("limits", {}).get("maxAudioSeconds") == 600.0, "bridge reports its 10-minute audio limit")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=True)
        page = context.new_page()
        page_errors: list[str] = []
        page.on("pageerror", lambda e: page_errors.append(str(e)))

        page.goto(BASE + "#/login", wait_until="load")
        page.wait_for_selector("#authForm")
        page.locator("[data-action='fill-demo']").click()
        page.locator("#authForm button[type=submit]").click()
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=6000)
        page.locator(".workspace-choice[data-workspace='piano']").click()
        page.wait_for_function("document.body.dataset.route === '/app/piano'", timeout=5000)
        page.wait_for_selector("#dropzone")

        page.locator("a.nav-link[href='#/connect']").click()
        page.wait_for_selector("#connectForm")
        if page.locator("#connBase").input_value() != BRIDGE:
            page.fill("#connBase", BRIDGE)
        page.locator("#connectForm button[type=submit]").click()
        page.wait_for_function("document.querySelector('.connect-status')?.innerText.includes('已连接模型')",
                               timeout=10000)
        check(page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).connection.status") == "connected",
              "browser connects to the real bridge health endpoint")

        page.locator("a.nav-link[href='#/app']").click()
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=5000)
        page.locator(".workspace-choice[data-workspace='piano']").click()
        page.wait_for_function("document.body.dataset.route === '/app/piano'", timeout=5000)
        page.wait_for_selector("#dropzone")
        page.locator("#fileInput").set_input_files(str(CLIP))
        page.wait_for_selector(".file-view", timeout=20000)
        page.wait_for_function("document.querySelector('#audioPreview') && isFinite(document.querySelector('#audioPreview').duration)",
                               timeout=15000)
        check(abs(page.locator("#audioPreview").evaluate("a => a.duration") - 15.0) < 0.3,
              "browser decoded the 15 s WAV for upload")

        page.locator("[data-action='start-transcribe']").click()
        page.wait_for_selector("#jobView", timeout=5000)
        page.wait_for_function("() => { const j = JSON.parse(localStorage.getItem('sonora.app.v1')).activeJob; return j && j.jobId; }",
                               timeout=30000)
        first_job = page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).activeJob")
        job_id = first_job["jobId"]
        score_id = first_job["scoreId"]
        print("job:", job_id, "score:", score_id, flush=True)
        check(job_id.startswith("job_") and score_id.startswith("web_"), "browser received real jobId and scoreId")
        check(first_job.get("stage") in ("queued", "processing"), "job starts queued or processing")

        seen = []
        shot = False
        last_key = None
        t0 = time.time()
        while time.time() - t0 < 420:
            active = page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).activeJob")
            route = page.evaluate("document.body.dataset.route")
            if active:
                key = (active.get("status"), active.get("stage"), active.get("progress"))
                if key != last_key:
                    print(f"  {time.time() - t0:5.1f}s {key} · {active.get('stageLabel', '')}", flush=True)
                    last_key = key
                    seen.append(active.get("stage"))
                if active.get("stage") == "transkun" and not shot:
                    page.screenshot(path=str(OUT / "17-real-job-progress.png"), full_page=True)
                    shot = True
            if route == "/library":
                break
            page.wait_for_timeout(1000)
        check(shot, "real Transkun progress state reached the job panel")
        check("transkun" in seen and "beat" in seen and ("staff" in seen or "page" in seen),
              "observed real phases: Transkun, Beat This!, staff/page")
        page.wait_for_function("document.body.dataset.route === '/library'", timeout=10000)
        page.wait_for_timeout(500)
        card_link = page.locator(f".project-card a[href*='{score_id}']")
        check(card_link.count() >= 1, "real transcribed score appears in the library")
        state = page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1'))")
        check(state.get("activeJob") is None, "activeJob is cleared after real completion")
        project = next((x for x in state["projects"] if x.get("id") == score_id), None)
        check(project is not None and project.get("ownerEmail") == "demo@sonora.app", "real result is saved to its owner")
        check(project is not None and int(project.get("noteCount", 0)) > 0, "real result has recognised notes")
        check(project is not None and project.get("durationSec", 0) > 2, "real result records audio duration")
        remote_scores = page.evaluate("async () => { const r = await fetch('/api/scores', { credentials: 'include' }); return (await r.json()).scores || []; }")
        check(any(s.get("id") == score_id for s in remote_scores), "real score is synced to the account's server library")
        page.screenshot(path=str(OUT / "18-real-job-result.png"), full_page=True)

        cookie_header = "; ".join(f"{c['name']}={c['value']}" for c in context.cookies())
        job_request = urllib.request.Request(BRIDGE + "/api/v1/jobs/" + job_id,
                                             headers={"Cookie": cookie_header})
        with urllib.request.urlopen(job_request, timeout=30) as r:
            final = json.load(r)
        check(final.get("status") == "ready" and final.get("progress") == 100, "bridge job is ready at 100%")
        result = final.get("result") or {}
        check(result.get("scoreId") == score_id and result.get("buildId") == (project or {}).get("buildId"),
              "saved browser project matches the bridge result")
        out_html = ROOT / "dist" / "jobs" / f"{score_id}.html"
        out_midi = ROOT / "dist" / "jobs" / f"{score_id}.mid"
        check(out_html.is_file() and out_midi.is_file() and out_midi.stat().st_size > 100,
              "new player and MIDI files exist on disk")
        check(out_html.stat().st_size == result.get("htmlBytes"), "result records actual player size")
        check((ROOT / "曲目" / score_id / "job_result.json").is_file(), "job result manifest is saved with the song")
        check((ROOT / "曲目" / score_id / "60_roll.json").exists()
              and json.loads((ROOT / "曲目" / score_id / "60_roll.json").read_text(encoding="utf-8")).get("durationMode") == "raw+pedal",
              "new song roll uses the same C raw+pedal duration method")

        detail = context.new_page()
        detail.goto(urljoin(BASE, project["link"]), wait_until="load")
        detail.wait_for_timeout(800)
        check(TITLE in detail.title(), "new single-file player opens with transcribed title")
        song = detail.locator("#song-data").evaluate("e => JSON.parse(e.textContent)")
        check(song.get("id") == score_id and song.get("noteCount") == project.get("noteCount"),
              "player embeds exactly the saved score note count")
        check(detail.locator("#score-data").count() == 1 and detail.locator("#staff-pages").count() == 1,
              "player also embeds score code and staff pages")
        detail.screenshot(path=str(OUT / "19-real-player.png"), full_page=True)

        # The generated player may request a missing favicon.ico; that is unrelated
        # to the bridge result. Only count real JS exceptions.
        check(page_errors == [], f"no uncaught JS exceptions in the website ({len(page_errors)})")
        browser.close()

    after = {p: sha(p) for p in protected}
    check(all(before[p] == after[p] for p in protected), "official page, clean01 roll/export and docs copies were not modified")
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    if failed:
        print("FAILED:", "; ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
