#!/usr/bin/env python3
"""v1.9.2 acceptance: estimated piano hands, colored roll, filters and MIDI channels."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from urllib.parse import urlparse

import mido
import requests
import soundfile as sf
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get("SONORA_BASE", "http://127.0.0.1:8890/web/").rstrip("/") + "/"
BRIDGE = os.environ.get("SONORA_API", BASE.rsplit("/web/", 1)[0]).rstrip("/")
CLIP = Path(os.environ.get("SONORA_HAND_TEST_CLIP", str(ROOT / "logs/web/Bridge E2E 15s.wav")))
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
    check(health.get("version") == "0.12.4", "health is API 0.12.4 / v1.9.4")
    check("piano_hand_assignment" in health.get("features", []),
          "health advertises piano hand assignment")
    if not CLIP.exists():
        print("clip missing:", CLIP)
        return 2
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 1100}, bypass_csp=True)
        context.add_init_script("""
          (() => {
            const originalFill = CanvasRenderingContext2D.prototype.fill;
            const originalClear = CanvasRenderingContext2D.prototype.clearRect;
            window.__rollFills = [];
            window.__rollLastFrame = [];
            CanvasRenderingContext2D.prototype.clearRect = function (...args) {
              if (this.canvas && this.canvas.id === 'roll') window.__rollLastFrame = [];
              return originalClear.apply(this, args);
            };
            CanvasRenderingContext2D.prototype.fill = function (...args) {
              if (this.canvas && this.canvas.id === 'roll') {
                try {
                  const style = String(this.fillStyle);
                  window.__rollFills.push(style);
                  window.__rollLastFrame.push(style);
                } catch (e) {}
              }
              return originalFill.apply(this, args);
            };
          })();
        """)
        page = context.new_page()
        errors: list[str] = []
        failed_requests: list[str] = []
        hosts: set[str] = set()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("requestfailed", lambda r: failed_requests.append(r.url + " :: " + str(r.failure)))
        page.on("request", lambda r: hosts.add(urlparse(r.url).hostname or ""))

        # --- bundled sample: exact coverage, legend, real canvas colors, filters ---
        page.goto(BASE + "assets/sample-sonora.html", wait_until="load")
        page.wait_for_function("document.body.dataset.pianoState === 'ready'", timeout=20000)
        page.wait_for_timeout(500)
        attrs = page.evaluate("(() => { const d=document.body.dataset; return {data:d.handData,coverage:d.handCoverage,left:d.handLeft,right:d.handRight,method:d.handMethod,colors:d.handColors,filter:d.handFilter}; })()")
        check(attrs["data"] == "full" and attrs["coverage"] == "24" and attrs["method"] == "rule-dp-v192",
              "bundled piano sample has complete rule-DP hand data")
        check(attrs["left"] == "9" and attrs["right"] == "15" and attrs["colors"] == "teal-left,pink-right",
              "sample reports 9 left / 15 right with explicit teal/pink colors")
        check(page.locator("#handLegend").is_visible()
              and "左手" in page.locator("#handLegend").inner_text()
              and "右手" in page.locator("#handLegend").inner_text(),
              "roll legend is visible with left/right hand counts")
        check(not page.locator("[data-hand='L']").is_disabled() and not page.locator("[data-hand='R']").is_disabled(),
              "both one-hand practice buttons are enabled for a complete map")
        colours = page.evaluate("(() => ({left:getComputedStyle(document.querySelector('.hand-swatch-L')).backgroundColor, right:getComputedStyle(document.querySelector('.hand-swatch-R')).backgroundColor}))()")
        check(colours == {"left": "rgb(67, 224, 203)", "right": "rgb(255, 126, 170)"},
              f"legend swatches are teal/pink ({colours})")
        fill_styles = page.evaluate("window.__rollFills")
        left_prefixes = ("rgba(53,218,199,", "rgba(18,137,132,", "rgb(134,255,240)", "#86fff0")
        right_prefixes = ("rgba(255,126,170,", "rgba(180,63,108,", "rgb(255,192,212)", "#ffc0d4")
        def colour_seen(values, prefixes):
            return any(any(s.replace(" ", "").lower().startswith(p) for p in prefixes) for s in values)
        check(colour_seen(fill_styles, left_prefixes) and colour_seen(fill_styles, right_prefixes),
              "real roll canvas paints left-hand notes teal and right-hand notes pink")
        page.screenshot(path=str(OUT / "v192_sample_hands_roll.png"), full_page=True)
        page.locator("[data-hand='L']").click()
        page.wait_for_timeout(300)
        lf = page.evaluate("window.__rollLastFrame")
        check(page.locator("body").get_attribute("data-hand-filter") == "L"
              and colour_seen(lf, left_prefixes) and not colour_seen(lf, right_prefixes),
              "left-hand mode filters actual roll drawing to left notes only")
        page.locator("[data-hand='R']").click()
        page.wait_for_timeout(300)
        rf = page.evaluate("window.__rollLastFrame")
        check(page.locator("body").get_attribute("data-hand-filter") == "R"
              and colour_seen(rf, right_prefixes) and not colour_seen(rf, left_prefixes),
              "right-hand mode filters actual roll drawing to right notes only")
        page.locator("[data-hand='all']").click()

        # --- new real transcription: result fields, files, MIDI channels, generated page ---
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
        page.goto(BASE + "#/app/piano", wait_until="load")
        page.wait_for_function("document.body.dataset.route === '/app/piano'", timeout=5000)
        page.wait_for_selector("#dropzone")
        page.locator("#fileInput").set_input_files(str(CLIP))
        page.wait_for_selector(".file-view", timeout=20000)
        page.wait_for_selector("#clipSelect", timeout=10000)
        set_range(page, "#clipStart", 3.0)
        set_range(page, "#clipEnd", 8.0)
        page.locator("[data-action='start-transcribe']").click()
        page.wait_for_selector("#jobView", timeout=5000)
        page.wait_for_function("() => { const j = JSON.parse(localStorage.getItem('sonora.app.v1')).activeJob; return j && j.jobId; }", timeout=30000)
        first = page.evaluate("JSON.parse(localStorage.getItem('sonora.app.v1')).activeJob")
        job_id, score_id = first["jobId"], first["scoreId"]
        print("real hand job", job_id, "score", score_id, flush=True)
        t0 = time.time()
        while time.time() - t0 < 420:
            if page.evaluate("document.body.dataset.route") == "/library":
                break
            page.wait_for_timeout(1000)
        cookies = "; ".join(f"{c['name']}={c['value']}" for c in context.cookies())
        final = requests.get(BRIDGE + "/api/v1/jobs/" + job_id, headers={"Cookie": cookies}, timeout=20).json()
        result = final.get("result") or {}
        hand = result.get("handAssignment") or {}
        check(final.get("status") == "ready" and result.get("noteCount", 0) > 0,
              "real new transcription finished ready")
        check(hand.get("method") == "rule-dp-v192"
              and hand.get("noteCount") == result.get("noteCount")
              and hand.get("leftCount", 0) > 0 and hand.get("rightCount", 0) > 0
              and hand.get("leftCount", 0) + hand.get("rightCount", 0) == result.get("noteCount"),
              "result contains complete left/right assignment for every real piano note")
        check((result.get("report") or {}).get("handAssignment", {}).get("method") == "rule-dp-v192",
              "transcription report carries the same hand-assignment metadata")
        folder = ROOT / "曲目" / score_id
        score = json.loads((folder / "60_score_code.json").read_text(encoding="utf-8"))
        qsum = result.get("quantization") or {}
        qscore = score.get("quantization") or {}
        check(qsum.get("version") == "piano-adaptive-triplet-grace-v194"
              and qsum.get("tripletBeatCount") == qscore.get("tripletBeatCount")
              and qsum.get("tripletOnsetCount") == qscore.get("tripletOnsetCount")
              and qsum.get("graceCount") == qscore.get("graceCount")
              and (result.get("report") or {}).get("quantization", {}).get("version") == qsum.get("version"),
              "real job/report carry consistent triplet/grace quantization metadata")
        hands_code = [row[4] for row in score.get("code", [])]
        check(len(hands_code) == result.get("noteCount") and set(hands_code) == {"L", "R"},
              "60_score_code.json stores L/R on every piano code row")
        expected_l, expected_r = hands_code.count("L"), hands_code.count("R")
        check(expected_l == hand.get("leftCount") and expected_r == hand.get("rightCount"),
              "code hand counts agree with result metadata")
        def channel_counts(path: Path) -> dict[int, int]:
            midi = mido.MidiFile(str(path))
            return {ch: sum(1 for tr in midi.tracks for msg in tr if msg.type == "note_on" and msg.velocity > 0 and msg.channel == ch)
                    for ch in sorted({msg.channel for tr in midi.tracks for msg in tr if msg.type == "note_on" and msg.velocity > 0})}
        exported = channel_counts(folder / "44_score_export.mid")
        hands_midi = channel_counts(folder / "43_score_hands.mid")
        check(exported == {0: expected_r, 1: expected_l} and hands_midi == {0: expected_r, 1: expected_l},
              f"exported MIDI encodes right on channel1 and left on channel2 ({exported})")
        detail = context.new_page()
        detail.goto(BRIDGE + f"/dist/jobs/{score_id}.html", wait_until="load")
        detail.wait_for_function("document.body.dataset.pianoState === 'ready'", timeout=20000)
        detail.wait_for_timeout(400)
        hatch = detail.evaluate("(() => { const d=document.body.dataset; return {data:d.handData,coverage:d.handCoverage,left:d.handLeft,right:d.handRight,method:d.handMethod,colors:d.handColors}; })()")
        check(hatch["data"] == "full" and int(hatch["coverage"]) == result["noteCount"]
              and hatch["method"] == "rule-dp-v192" and hatch["colors"] == "teal-left,pink-right",
              "real generated practice page receives full rule-DP hand map")
        check(int(hatch["left"]) == expected_l and int(hatch["right"]) == expected_r
              and detail.locator("#handLegend").is_visible()
              and not detail.locator("[data-hand='L']").is_disabled()
              and not detail.locator("[data-hand='R']").is_disabled(),
              "real generated page shows matching legend counts and unlocks both hand modes")
        fills = detail.evaluate("window.__rollFills")
        check(colour_seen(fills, left_prefixes) and colour_seen(fills, right_prefixes),
              "real generated roll paints both left and right hands in distinct colors")
        detail.screenshot(path=str(OUT / "v192_real_job_hands.png"), full_page=True)
        detail.locator("[data-hand='L']").click()
        detail.wait_for_timeout(150)
        check(detail.locator("body").get_attribute("data-hand-filter") == "L"
              and detail.locator("[data-hand='L']").get_attribute("aria-pressed") == "true",
              "generated page left-hand practice mode is selectable")
        check(not errors, f"no uncaught browser errors ({len(errors)})")
        bad = [x for x in failed_requests if "ERR_ABORTED" not in x]
        check(not bad, f"no failed browser requests except navigation aborts ({len(bad)})")
        check(all(h in ("127.0.0.1", "localhost", "", None) for h in hosts),
              f"all browser requests stayed local: {sorted(hosts)}")
        browser.close()
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
