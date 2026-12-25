#!/usr/bin/env python3
"""v1.9.1 acceptance: selectable piano transcription interval + bundled public-domain scores."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from urllib.parse import urlparse

import requests
import soundfile as sf
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get("SONORA_BASE", "http://127.0.0.1:8890/web/").rstrip("/") + "/"
BRIDGE = os.environ.get("SONORA_API", BASE.rsplit("/web/", 1)[0]).rstrip("/")
CLIP = Path(os.environ.get("SONORA_INTERVAL_TEST_CLIP", str(ROOT / "logs/web/Bridge E2E 15s.wav")))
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


def set_range(page, selector: str, value: float) -> None:
    page.locator(selector).evaluate(
        "(e, v) => { e.value = String(v); e.dispatchEvent(new Event('input', { bubbles: true })); }", value)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    health = requests.get(BRIDGE + "/api/v1/health", timeout=10).json()
    check(health.get("version") == "0.12.4", "health is API 0.12.4 / v1.9.2")
    check({"piano_transcription_interval", "public_domain_score_library"}.issubset(health.get("features", [])),
          "health advertises interval transcription and public-domain library")
    if not CLIP.exists():
        print("clip missing:", CLIP)
        return 2
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 1100}, bypass_csp=True)
        page = context.new_page()
        errors: list[str] = []
        failed_requests: list[str] = []
        hosts: set[str] = set()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("requestfailed", lambda r: failed_requests.append(r.url + " :: " + str(r.failure)))
        page.on("request", lambda r: hosts.add(urlparse(r.url).hostname or ""))
        page.goto(BASE + "#/login", wait_until="load")
        page.wait_for_selector("#authForm")
        page.locator("[data-action='fill-demo']").click()
        page.locator("#authForm button[type=submit]").click()
        page.wait_for_function("document.body.dataset.route === '/app'", timeout=8000)
        page.goto(BASE + "#/connect", wait_until="load")
        page.wait_for_selector("#connectForm", timeout=8000)
        page.locator("#connBase").fill(BRIDGE)
        page.locator("#connectForm button[type=submit]").click()
        page.wait_for_function("document.querySelector('.connect-status')?.innerText.includes('已连接模型')", timeout=15000)
        page.goto(BASE + "#/library?mode=piano", wait_until="load")
        page.wait_for_function("document.body.dataset.route === '/library'", timeout=5000)
        page.wait_for_timeout(600)
        body = page.locator("#view").inner_text()
        check(body.count("公版曲谱 · Mutopia") == 3, "piano library contains exactly three public-domain Mutopia scores")
        for needle in ["小步舞曲 · 降B大调（BWV Anh. 118）", "小步舞曲 · A小调（BWV Anh. 120）", "小步舞曲 · C小调（BWV Anh. 121）"]:
            check(needle in body, "library shows " + needle)
        check(page.get_by_role("link", name="打开公版乐谱 PDF").count() == 3,
              "each curated score has a local public-domain PDF button")
        check(page.get_by_role("link", name="Mutopia Project · Public Domain").count() == 3,
              "each curated score links to its source/license page")
        pdf = requests.get(BASE + "assets/public-scores/bach-bwv-anh118.pdf", timeout=20)
        midi = requests.get(BASE + "assets/public-scores/bach-bwv-anh118.midi", timeout=20)
        check(pdf.status_code == 200 and pdf.content.startswith(b"%PDF-") and midi.status_code == 200 and midi.content.startswith(b"MThd"),
              "bundled public-domain PDF and original MIDI are served locally")
        page.screenshot(path=str(OUT / "v191_public_scores_library.png"), full_page=True)
        page.reload(wait_until="load")
        page.wait_for_timeout(900)
        reloaded = page.locator("#view").inner_text()
        check(reloaded.count("公版曲谱 · Mutopia") == 3, "curated scores survive refresh without duplicates")
        page.goto(BASE + "#/app/piano", wait_until="load")
        page.wait_for_function("document.body.dataset.route === '/app/piano'", timeout=5000)
        page.wait_for_selector("#dropzone")
        page.locator("#fileInput").set_input_files(str(CLIP))
        page.wait_for_selector(".file-view", timeout=20000)
        page.wait_for_selector("#clipSelect", timeout=10000)
        check(page.locator("#clipStart").count() == 1 and page.locator("#clipEnd").count() == 1,
              "piano import shows start/end interval sliders")
        check(abs(float(page.locator("#clipEnd").input_value()) - 15.0) < 0.25
              and float(page.locator("#clipStart").input_value()) == 0,
              "short audio defaults to the whole clip")
        check("可转谱" in page.locator("#clipDuration").inner_text() or "已选" in page.locator("#clipDuration").inner_text(),
              "default interval is valid and shows its duration")
        set_range(page, "#clipStart", 3.0)
        set_range(page, "#clipEnd", 8.0)
        check("00:03.0" in page.locator("#clipStartText").inner_text()
              and "00:08.0" in page.locator("#clipEndText").inner_text(),
              "moving sliders updates the selected start/end times")
        check("5.0 秒" in page.locator("#clipDuration").inner_text()
              and "超过 10 分钟" not in page.locator("#clipHint").inner_text(),
              "ui reports a valid five-second selection")
        page.screenshot(path=str(OUT / "v191_interval_selected.png"), full_page=True)
        page.locator("[data-action='start-transcribe']").click()
        page.wait_for_selector("#jobView", timeout=5000)
        page.wait_for_function("() => { const j = JSON.parse(localStorage.getItem('sonora.app.v1')).activeJob; return j && j.jobId; }",
                               timeout=30000)
        first = page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).activeJob")
        job_id, score_id = first["jobId"], first["scoreId"]
        check(abs(first.get("clipStartSec", -1) - 3.0) < 0.01 and abs(first.get("clipEndSec", -1) - 8.0) < 0.01,
              "submitted job remembers its 3–8 second interval")
        t0 = time.time()
        while time.time() - t0 < 420:
            if page.evaluate("document.body.dataset.route") == "/library":
                break
            page.wait_for_timeout(1000)
        cookies = "; ".join(f"{c['name']}={c['value']}" for c in context.cookies())
        final = requests.get(BRIDGE + "/api/v1/jobs/" + job_id, headers={"Cookie": cookies}, timeout=20).json()
        result = final.get("result") or {}
        clip = result.get("clip") or {}
        check(final.get("status") == "ready" and result.get("noteCount", 0) > 0,
              "real transcription of selected interval finished ready with notes")
        check(abs(float(result.get("durationSec", 0)) - 5.0) < 0.15
              and abs(float(clip.get("startSec", -1)) - 3.0) < 0.01
              and abs(float(clip.get("endSec", -1)) - 8.0) < 0.01
              and abs(float(clip.get("sourceDurationSec", 0)) - 15.0) < 0.25,
              "result duration is the 5s selection, with original 15s source recorded")
        folder = ROOT / "曲目" / score_id
        meta = json.loads((folder / "00_meta.json").read_text(encoding="utf-8"))
        excerpt = meta.get("excerpt") or {}
        audio_duration = sf.info(str(folder / "00_audio.wav")).duration
        check(abs(float(excerpt.get("start_s", -1)) - 3.0) < 0.01 and abs(float(excerpt.get("end_s", -1)) - 8.0) < 0.01
              and abs(audio_duration - 5.0) < 0.1,
              "preprocessed 00_audio.wav contains only the selected 3–8s excerpt")
        page.wait_for_function("document.body.dataset.route === '/library'", timeout=15000)
        page.wait_for_timeout(500)
        new_card = page.locator(f".project-card a[href*='{score_id}']").first.locator("xpath=ancestor::article")
        card_text = new_card.inner_text()
        check("片段 00:03–00:08" in card_text and "00:05.0" in card_text,
              "new library card shows selected excerpt + duration")
        check(page.locator("#view").inner_text().count("公版曲谱 · Mutopia") == 3,
              "curated public-domain scores remain alongside the new transcription")
        check(not errors, f"no uncaught browser errors ({len(errors)})")
        unexpected_failures = [item for item in failed_requests if "ERR_ABORTED" not in item]
        check(not unexpected_failures, f"no failed browser requests except navigation aborts ({len(unexpected_failures)})")
        check(all(h in ("127.0.0.1", "localhost", "", None) for h in hosts),
              f"all browser requests stayed local: {sorted(hosts)}")
        browser.close()
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
