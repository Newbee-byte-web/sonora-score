#!/usr/bin/env python3
"""Playwright acceptance test for iteration 4's practice deck.

The probe HTML is built from a copied generated score and the current template:

    .venv\\Scripts\\python.exe tools\\build_page.py --id practice_fixture_iter4 ^
        --out logs\\web\\practice_probe.html --midi-filename practice_fixture_score.mid
    .venv\\Scripts\\python.exe tools\\practice_page_test.py --html logs\\web\\practice_probe.html

The synthetic full/partial hand maps are test-only copies of the probe. They do
not change the real score or claim that automatic transcription knows hands.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_HTML = ROOT / "logs" / "web" / "practice_probe.html"
SHOT_DIR = ROOT / "logs" / "web"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--html", type=Path, default=DEFAULT_HTML)
    parser.add_argument("--no-screenshots", action="store_true")
    parser.add_argument("--no-variants", action="store_true")
    args = parser.parse_args()
    html_path = args.html.resolve()
    if not html_path.exists():
        print(f"probe HTML not found: {html_path}")
        return 2

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright is not installed")
        return 2

    raw_html = html_path.read_text(encoding="utf-8")
    song_match = re.search(
        r'<script id="song-data" type="application/json">(.*?)</script>', raw_html, re.S)
    score_match = re.search(
        r'<script id="score-data" type="application/json">(.*?)</script>', raw_html, re.S)
    if not song_match or not score_match:
        print("probe HTML is missing embedded song/score JSON")
        return 2
    song = json.loads(song_match.group(1))
    score = json.loads(score_match.group(1))
    notes = song["notes"]
    duration = song["durationMs"] / 1000.0
    beat_times = [float(x) for x in score.get("beatTimes", [])]
    beat_positions = score.get("beatPositions", [])

    checks: list[bool] = []
    page_errors: list[str] = []
    console_errors: list[str] = []
    requests: list[str] = []

    def check(ok: bool, label: str) -> None:
        checks.append(bool(ok))
        print(("[PASS] " if ok else "[FAIL] ") + label)

    def dataset(page, key: str) -> str:
        value = page.locator("body").get_attribute("data-" + re.sub(
            r"[A-Z]", lambda m: "-" + m.group(0).lower(), key))
        return "" if value is None else value

    def time_ms(page) -> int:
        return int(dataset(page, "timeMs") or 0)

    def speed_to(page, value: int) -> None:
        page.locator("#speedRange").evaluate(
            "(el, v) => { el.value = String(v); el.dispatchEvent(new Event('input', {bubbles:true})); }",
            value,
        )

    def report_errors(page, label: str = "") -> None:
        page.on("pageerror", lambda exc: page_errors.append(f"{label}: {exc}"))
        page.on("console", lambda msg: console_errors.append(f"{label}: {msg.text}")
                if msg.type == "error" else None)
        page.on("request", lambda req: requests.append(req.url))
        page.on("requestfailed", lambda req: console_errors.append(
            f"{label}: request failed {req.url}"))

    def wait_ready(page) -> None:
        page.wait_for_function(
            "document.body.dataset.pianoState === 'ready'", timeout=20000)
        page.wait_for_timeout(180)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome", headless=True,
            args=["--autoplay-policy=no-user-gesture-required"],
        )
        context = browser.new_context(viewport={"width": 1280, "height": 1000})
        page = context.new_page()
        report_errors(page, "main")
        page.goto(html_path.as_uri(), wait_until="load")
        wait_ready(page)

        # --- initial layout, defaults and honest hand-data gate ---
        check(page.locator("#practicePanel").is_visible(), "practice deck visible")
        check(page.locator("#speedRange").get_attribute("min") == "30", "speed slider min = 30%")
        check(page.locator("#speedRange").get_attribute("max") == "100", "speed slider max = 100%")
        check(page.locator("#speedRange").get_attribute("step") == "5", "speed slider moves in 5% steps")
        check(page.locator("#speedRange").input_value() == "100", "speed starts at 100%")
        check(page.locator("#speedValue").inner_text() == "100%", "speed output shows 100%")
        presets = page.locator("[data-speed-preset]")
        preset_values = [presets.nth(i).get_attribute("data-speed-preset") for i in range(presets.count())]
        check(preset_values == ["30", "50", "70", "85", "100"], f"five speed dots/presets: {preset_values}")
        check(presets.count() == 5 and all(presets.nth(i).is_visible() for i in range(5)),
              "all speed presets are visible")
        boxes = [presets.nth(i).bounding_box() for i in range(5)]
        box_range = page.locator("#speedRange").bounding_box()
        check(all(b and box_range and b["y"] + b["height"] <= box_range["y"] + 3 for b in boxes),
              "speed preset dots sit above the slider")
        check(dataset(page, "speed") == "100", "initial speed dataset is 100")
        check(page.locator("#countdownToggle").is_checked(), "3-2-1 countdown is enabled by default")
        check(dataset(page, "countdownEnabled") == "true", "countdown dataset is enabled")
        check(not page.locator("#metronomeToggle").is_checked(), "metronome is optional and starts off")
        check(dataset(page, "metronome") == "off", "metronome dataset is off")
        check(dataset(page, "loopActive") == "false" and dataset(page, "loopA") == "" and
              dataset(page, "loopB") == "", "A-B loop starts clear")
        check(dataset(page, "handData") == "missing" and dataset(page, "handCoverage") == "0",
              "real automatic score reports missing hand data, not guessed data")
        check(page.locator("#handsGroup").is_visible(), "practice-mode hand group is disclosed")
        check(page.locator("[data-hand='all']").get_attribute("aria-pressed") == "true" and
              page.locator("[data-hand='all']").inner_text() == "双手",
              "two-hand practice is the initial mode")
        check(page.locator("[data-hand='L']").is_disabled() and
              page.locator("[data-hand='R']").is_disabled(),
              "one-hand buttons stay locked without a complete trusted map")
        hands_note = page.locator("#handsNote").inner_text()
        check("手别未知" in hands_note and "不会按音高猜测" in hands_note,
              "missing-hand note explains the quality boundary")
        check("P5" not in page.locator("body").inner_text() and
              "Transkun" not in page.locator("body").inner_text(),
              "normal practice UI leaks no internal stage names")

        # --- default 3-2-1 countdown, then pause and resume near the current note ---
        page.locator("#playBtn").click()
        page.wait_for_function("document.body.dataset.countdownState === 'running'", timeout=2000)
        check(page.locator("#countdownOverlay").is_visible() and
              page.locator("#countdownNumber").inner_text() == "3",
              "pressing play begins with a visible 3")
        check(page.locator("#playBtn").inner_text() == "取消倒计时" and
              page.locator("#playBtn").get_attribute("aria-pressed") == "true",
              "play button shows the cancellable countdown state")
        start_mono = time.monotonic()
        page.wait_for_function("document.body.dataset.countdown === '2'", timeout=2200)
        check(page.locator("#countdownNumber").inner_text() == "2", "countdown advances 3 → 2")
        check(time_ms(page) == 0, "transport remains at zero during countdown")
        page.wait_for_function("document.body.dataset.countdown === '1'", timeout=1800)
        check(page.locator("#countdownNumber").inner_text() == "1", "countdown advances 2 → 1")
        page.wait_for_function("document.body.dataset.countdownState === 'run'", timeout=1800)
        elapsed = time.monotonic() - start_mono
        check(2.5 <= elapsed <= 4.1, f"countdown lasts about three seconds ({elapsed:.2f}s)")
        check(not page.locator("#countdownOverlay").is_visible(), "countdown overlay hides after one")
        page.wait_for_function("document.getElementById('playBtn').textContent.includes('暂停')", timeout=2000)
        page.wait_for_function(f"Number(document.body.dataset.timeMs) >= 900", timeout=2500)
        page.locator("#playBtn").click()
        page.wait_for_function("document.getElementById('playBtn').textContent.includes('播放')", timeout=1500)
        paused = time_ms(page)
        anchor = int(dataset(page, "resumeAnchorMs"))
        onsets = sorted({int(n["onMs"]) for n in notes})
        check(paused >= 900, f"playback advances after countdown ({paused} ms)")
        check(anchor in onsets, "resume anchor is an actual nearby note onset")
        check(abs(anchor - paused) <= 1250, f"resume anchor is close to paused time ({anchor} vs {paused} ms)")
        check("继续播放会从附近音符起点" in page.locator("#resumeHint").inner_text(),
              "resume hint names the nearby-note anchor")
        paused_text = page.locator("#time").inner_text()
        page.wait_for_timeout(260)
        check(page.locator("#time").inner_text() == paused_text, "paused transport time is stable")

        page.locator("#playBtn").click()
        page.wait_for_function("document.body.dataset.countdownState === 'running'", timeout=2000)
        page.wait_for_function("document.body.dataset.countdownState === 'run'", timeout=4500)
        page.wait_for_timeout(140)
        resumed_time = time_ms(page)
        check(anchor <= resumed_time <= anchor + 650,
              f"resume after countdown starts at the nearby note ({anchor} → {resumed_time} ms)")

        page.locator("#playBtn").click()
        page.wait_for_timeout(120)
        page.locator("#playBtn").click()
        page.wait_for_function("document.body.dataset.countdownState === 'running'", timeout=2000)
        countdown_time = time_ms(page)
        page.wait_for_timeout(180)
        page.locator("#playBtn").click()
        page.wait_for_function("document.body.dataset.countdownState === 'idle'", timeout=1500)
        check(not page.locator("#countdownOverlay").is_visible() and
              time_ms(page) == countdown_time and
              "播放" in page.locator("#playBtn").inner_text(),
              "pressing the countdown button again cancels without moving the clock")
        page.locator("#countdownToggle").uncheck()
        check(dataset(page, "countdownEnabled") == "false" and
              page.locator("#countdownToggle").is_checked() is False,
              "countdown can be switched off")

        # --- speed slider/presets affect the transport rate, without resetting ---
        page.locator("#restartBtn").click()
        page.wait_for_timeout(80)
        check(time_ms(page) == 0, "restart while paused returns to zero")
        page.locator("#playBtn").click()
        page.wait_for_function("Number(document.body.dataset.timeMs) >= 280", timeout=2500)
        m0, s0 = time.monotonic(), time_ms(page)
        page.wait_for_timeout(850)
        m1, s1 = time.monotonic(), time_ms(page)
        rate100 = (s1 - s0) / 1000.0 / (m1 - m0)
        check(0.72 <= rate100 <= 1.18, f"speed 100% advances at ~1.0x ({rate100:.2f}x)")
        before50 = time_ms(page)
        page.locator("[data-speed-preset='50']").click()
        page.wait_for_timeout(70)
        after50 = time_ms(page)
        check(page.locator("#speedValue").inner_text() == "50%" and
              page.locator("#speedRange").input_value() == "50" and
              dataset(page, "speed") == "50", "clicking the 50% dot updates the slider/output")
        check(page.locator("[data-speed-preset='50']").get_attribute("aria-pressed") == "true" and
              page.locator("[data-speed-preset='100']").get_attribute("aria-pressed") == "false",
              "selected speed dot is announced as pressed")
        check(before50 - 70 <= after50 <= before50 + 450,
              f"changing speed does not restart the song ({before50} → {after50} ms)")
        m2, s2 = time.monotonic(), time_ms(page)
        page.wait_for_timeout(900)
        m3, s3 = time.monotonic(), time_ms(page)
        rate50 = (s3 - s2) / 1000.0 / (m3 - m2)
        check(0.36 <= rate50 <= 0.64, f"50% speed advances at ~0.5x ({rate50:.2f}x)")
        speed_to(page, 35)
        page.wait_for_timeout(90)
        check(dataset(page, "speed") == "35" and
              page.locator("#speedValue").inner_text() == "35%" and
              all(page.locator("[data-speed-preset]").nth(i).get_attribute("aria-pressed") == "false"
                  for i in range(5)),
              "slider accepts an intermediate 35% speed")
        page.locator("[data-speed-preset='100']").click()
        page.wait_for_timeout(80)
        check(dataset(page, "speed") == "100" and
              page.locator("#speedValue").inner_text() == "100%",
              "100% dot restores original speed")
        page.locator("#playBtn").click()
        page.wait_for_timeout(140)

        # --- optional metronome: only schedules clicks while checked ---
        page.locator("#restartBtn").click()
        page.wait_for_timeout(80)
        check(time_ms(page) == 0 and not page.locator("#metronomeToggle").is_checked(),
              "restart leaves metronome optional/off")
        expected_beats = sum(1 for b in beat_times if -0.005 <= b < duration - 0.01)
        expected_accents = sum(1 for i, b in enumerate(beat_times)
                               if -0.005 <= b < duration - 0.01 and
                               i < len(beat_positions) and int(beat_positions[i]) == 1)
        page.locator("#metronomeToggle").check()
        check(dataset(page, "metronome") == "on", "checking metronome enables it")
        page.locator("#playBtn").click()
        page.wait_for_function("Number(document.body.dataset.timeMs) >= 200", timeout=2500)
        check(int(dataset(page, "metronomeScheduled")) == expected_beats,
              f"metronome schedules every beat of the piece ({dataset(page, 'metronomeScheduled')}/{expected_beats})")
        check(int(dataset(page, "metronomeAccents")) == expected_accents and expected_accents > 0,
              f"downbeat accents are scheduled ({dataset(page, 'metronomeAccents')}/{expected_accents})")
        page.locator("#metronomeToggle").uncheck()
        page.wait_for_timeout(80)
        check(dataset(page, "metronome") == "off" and dataset(page, "metronomeScheduled") == "0",
              "unchecking metronome removes all scheduled clicks")
        page.locator("#metronomeToggle").check()
        page.wait_for_timeout(90)
        check(int(dataset(page, "metronomeScheduled")) > 0, "re-enabling metronome reschedules clicks")
        page.locator("#metronomeToggle").uncheck()
        page.wait_for_timeout(70)
        page.locator("#playBtn").click()
        page.wait_for_timeout(110)

        # --- A-B loop: validations, repeat jumps, clear, no hidden countdown ---
        page.locator("#restartBtn").click()
        page.wait_for_timeout(80)
        page.locator("#setBBtn").click()
        check("请先设 A 点" in page.locator("#loopInfo").inner_text() and
              dataset(page, "loopB") == "", "setting B before A is rejected with readable guidance")
        page.locator("#setABtn").click()
        page.locator("#setBBtn").click()
        check("至少 0.2 秒" in page.locator("#loopInfo").inner_text(),
              "too-short A-B span is rejected")
        check(dataset(page, "loopActive") == "false" and dataset(page, "loopB") == "",
              "invalid B does not activate a loop")
        page.locator("#playBtn").click()
        page.wait_for_function("Number(document.body.dataset.timeMs) >= 330", timeout=2500)
        page.locator("#setABtn").click()
        loop_a = int(dataset(page, "loopA"))
        check(loop_a >= 300, f"A point recorded at current time ({loop_a} ms)")
        page.wait_for_function(
            f"Number(document.body.dataset.timeMs) >= {loop_a + 520}", timeout=3000)
        page.locator("#setBBtn").click()
        try:
            page.wait_for_function("Number(document.body.dataset.loopCount) >= 1", timeout=1800)
            loop_ok = True
        except Exception:
            loop_ok = False
        loop_b = int(dataset(page, "loopB") or 0)
        check(loop_ok, "the transport jumps back to A when B is reached")
        check(loop_b >= loop_a + 200 and dataset(page, "loopActive") == "true",
              f"valid loop range active ({loop_a} → {loop_b} ms)")
        page.wait_for_timeout(120)
        check(loop_a - 60 <= time_ms(page) <= loop_a + 550,
              f"after loop jump the clock is near A ({time_ms(page)} vs {loop_a} ms)")
        try:
            page.wait_for_function("Number(document.body.dataset.loopCount) >= 2", timeout=3500)
            loop_twice = True
        except Exception:
            loop_twice = False
        check(loop_twice, "A-B loop repeats more than once")
        check(page.locator("#countdownOverlay").is_hidden() and
              dataset(page, "countdownState") != "running" and
              "暂停" in page.locator("#playBtn").inner_text(),
              "loop repeats keep playing without a new countdown or pause")
        check("已循环" in page.locator("#loopInfo").inner_text(), "loop count is visible in the deck")
        if not args.no_screenshots:
            page.screenshot(path=str(SHOT_DIR / "69-practice-loop.png"), full_page=False)
        page.locator("#clearABBtn").click()
        page.wait_for_timeout(120)
        check(dataset(page, "loopActive") == "false" and dataset(page, "loopA") == "" and
              dataset(page, "loopB") == "" and dataset(page, "loopCount") == "0",
              "clear removes both loop points and resets count")
        page.wait_for_timeout(500)
        check(dataset(page, "loopCount") == "0" and
              "暂停" in page.locator("#playBtn").inner_text(),
              "after clearing, playback continues without jumping")
        page.locator("#playBtn").click()
        page.wait_for_timeout(120)

        # --- screenshots of the default deck at desktop and mobile ---
        if not args.no_screenshots:
            page.locator("#countdownToggle").check()
            page.locator("#restartBtn").click()
            page.locator("#playBtn").click()
            page.wait_for_function("document.body.dataset.countdownState === 'running'", timeout=2000)
            page.screenshot(path=str(SHOT_DIR / "68-practice-countdown.png"), full_page=False)
            page.locator("#playBtn").click()
            page.wait_for_timeout(120)
            page.screenshot(path=str(SHOT_DIR / "66-practice-desktop.png"), full_page=True)

        # --- responsive layout in clean contexts at four widths ---
        for width, height in [(1440, 1000), (820, 1000), (390, 844), (320, 700)]:
            rc = browser.new_context(viewport={"width": width, "height": height})
            rp = rc.new_page()
            report_errors(rp, f"responsive-{width}")
            rp.goto(html_path.as_uri(), wait_until="load")
            wait_ready(rp)
            overflow = rp.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
            controls_ok = rp.evaluate(
                "Array.from(document.querySelectorAll('#practicePanel button, #practicePanel input')).every(e => {"
                " const r=e.getBoundingClientRect(); return r.width > 0 && r.left >= -1 && r.right <= innerWidth + 1; })")
            check(not overflow and controls_ok,
                  f"practice deck fits viewport at {width}px (no horizontal overflow)")
            columns = rp.evaluate("getComputedStyle(document.querySelector('.practice-grid')).gridTemplateColumns")
            if width >= 1200:
                check(len(columns.split()) == 3, f"practice deck uses three columns at {width}px")
            elif width <= 390:
                check(len(columns.split()) == 1, f"practice deck collapses to one column at {width}px")
            if width == 390 and not args.no_screenshots:
                rp.screenshot(path=str(SHOT_DIR / "67-practice-mobile.png"), full_page=True)
            rc.close()

        # --- synthetic complete/partial hand maps exercise the future hand-mode plumbing ---
        if not args.no_variants:
            def make_hand_variant(kind: str) -> Path:
                variant_song = json.loads(song_match.group(1))
                variant_score = json.loads(score_match.group(1))
                for i, n in enumerate(variant_song["notes"]):
                    if kind == "full" or i < 50:
                        n["hand"] = "L" if int(n["pitch"]) < 60 else "R"
                    else:
                        n["hand"] = ""
                for row in variant_score["code"]:
                    if len(row) > 4:
                        if kind == "full":
                            row[4] = "L" if int(row[1]) < 60 else "R"
                        elif kind == "partial" and row is not None:
                            row[4] = ""
                compact_song = json.dumps(variant_song, ensure_ascii=False, separators=(",", ":"))
                compact_song = compact_song.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
                compact_score = json.dumps(variant_score, ensure_ascii=False, separators=(",", ":"))
                compact_score = compact_score.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
                out = raw_html[:song_match.start(1)] + compact_song + raw_html[song_match.end(1):]
                sm2 = re.search(
                    r'<script id="score-data" type="application/json">(.*?)</script>', out, re.S)
                out = out[:sm2.start(1)] + compact_score + out[sm2.end(1):]
                path = html_path.with_name(f"_practice_{kind}_hands_probe.html")
                path.write_text(out, encoding="utf-8")
                return path

            full_path = make_hand_variant("full")
            full = context.new_page()
            report_errors(full, "full-hands")
            full.goto(full_path.as_uri(), wait_until="load")
            wait_ready(full)
            check(dataset(full, "handData") == "full" and
                  int(dataset(full, "handCoverage")) == len(notes),
                  "complete trusted hand map unlocks hand practice (synthetic test copy)")
            check(not full.locator("[data-hand='L']").is_disabled() and
                  not full.locator("[data-hand='R']").is_disabled(),
                  "complete map enables left and right buttons")
            check("手别数据完整" in full.locator("#handsNote").inner_text(),
                  "complete-map note discloses the filtering scope")
            full.locator("#countdownToggle").uncheck()
            full.locator("[data-hand='L']").click()
            check(dataset(full, "handFilter") == "L" and
                  full.locator("[data-hand='L']").get_attribute("aria-pressed") == "true",
                  "left-hand practice mode is selected")
            left_notes = [n for n in notes if (int(n["pitch"]) < 60)]
            right_notes = [n for n in notes if (int(n["pitch"]) >= 60)]
            expected_left = sum(1 for n in left_notes
                                if min(int(n["offMs"]) / 1000, duration) > 0.02
                                and max(0, int(n["onMs"]) / 1000) < min(int(n["offMs"]) / 1000, duration))
            expected_right = sum(1 for n in right_notes
                                 if min(int(n["offMs"]) / 1000, duration) > 0.02
                                 and max(0, int(n["onMs"]) / 1000) < min(int(n["offMs"]) / 1000, duration))
            full.locator("#playBtn").click()
            full.wait_for_function("document.getElementById('playBtn').textContent.includes('暂停')", timeout=2000)
            check(int(dataset(full, "pianoScheduled")) == expected_left and expected_left > 0,
                  f"left-hand mode schedules only left-hand notes ({dataset(full, 'pianoScheduled')}/{expected_left})")
            full.locator("#playBtn").click()
            full.wait_for_timeout(120)

            # Active roll/keyboard counts must filter at a chosen instant.
            at_t = 2.5
            exp_l = sum(1 for n in left_notes if int(n["onMs"]) / 1000 <= at_t < int(n["offMs"]) / 1000)
            exp_r = sum(1 for n in right_notes if int(n["onMs"]) / 1000 <= at_t < int(n["offMs"]) / 1000)
            full.locator("#seek").evaluate(
                "(el, v) => { el.value=String(v); el.dispatchEvent(new Event('input',{bubbles:true})); "
                "el.dispatchEvent(new Event('change',{bubbles:true})); }", int(at_t * 1000))
            full.wait_for_timeout(180)
            check(int(dataset(full, "activeCount")) == exp_l,
                  f"left-hand active count matches left notes at 2.5s ({dataset(full, 'activeCount')}/{exp_l})")
            full.locator("[data-hand='R']").click()
            full.wait_for_timeout(160)
            check(int(dataset(full, "activeCount")) == exp_r,
                  f"right-hand active count matches right notes at 2.5s ({dataset(full, 'activeCount')}/{exp_r})")
            full.locator("[data-hand='all']").click()
            full.wait_for_timeout(160)
            check(int(dataset(full, "activeCount")) == exp_l + exp_r,
                  "two-hand mode restores all active notes")

            # Restart and schedule only the right hand.
            full.locator("#restartBtn").click()
            full.locator("[data-hand='R']").click()
            full.locator("#playBtn").click()
            full.wait_for_function("document.getElementById('playBtn').textContent.includes('暂停')", timeout=2000)
            check(int(dataset(full, "pianoScheduled")) == expected_right and expected_right > 0,
                  f"right-hand mode schedules only right-hand notes ({dataset(full, 'pianoScheduled')}/{expected_right})")
            full.locator("#playBtn").click()
            full.wait_for_timeout(100)

            # With the left hand selected, pausing at ~1.1 s must point at the next
            # left onset (2283 ms), not the nearest overall right-hand onset (~1226 ms).
            full.locator("#restartBtn").click()
            full.locator("[data-hand='L']").click()
            full.locator("#seek").evaluate(
                "el => { el.value='1000'; el.dispatchEvent(new Event('input',{bubbles:true})); "
                "el.dispatchEvent(new Event('change',{bubbles:true})); }")
            full.wait_for_timeout(100)
            full.locator("#playBtn").click()
            full.wait_for_function("Number(document.body.dataset.timeMs) >= 1120", timeout=2000)
            full.locator("#playBtn").click()
            full.wait_for_timeout(100)
            check(dataset(full, "resumeAnchorMs") == "2283",
                  f"left-hand resume anchor uses the left-hand onset only ({dataset(full, 'resumeAnchorMs')})")
            if not args.no_screenshots:
                full.screenshot(path=str(SHOT_DIR / "70-practice-hands-full.png"), full_page=False)
            full.close()

            partial_path = make_hand_variant("partial")
            partial = context.new_page()
            report_errors(partial, "partial-hands")
            partial.goto(partial_path.as_uri(), wait_until="load")
            wait_ready(partial)
            check(dataset(partial, "handData") == "partial" and
                  int(dataset(partial, "handCoverage")) == 50,
                  "partial hand labels are not treated as a trusted map")
            check(partial.locator("[data-hand='L']").is_disabled() and
                  partial.locator("[data-hand='R']").is_disabled() and
                  "手别未知" in partial.locator("#handsNote").inner_text(),
                  "partial hand labels keep one-hand buttons locked")
            partial.close()
            full_path.unlink(missing_ok=True)
            partial_path.unlink(missing_ok=True)

        external = [u for u in requests if re.match(r"^https?://", u)]
        check(not external, f"no external HTTP(S) requests during practice tests ({len(external)})")
        check(not page_errors, f"no browser page errors ({len(page_errors)})")
        check(not console_errors, f"no browser console errors or failed requests ({len(console_errors)})")
        if page_errors:
            print("  page errors:", page_errors[:5])
        if console_errors:
            print("  console errors:", console_errors[:5])
        context.close()
        browser.close()

    print("\nRESULT: " + ("PASS" if all(checks) else "FAIL") + f" — {sum(checks)}/{len(checks)} checks")
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
