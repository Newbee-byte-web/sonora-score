#!/usr/bin/env python3
"""Playwright smoke test for the P5 single-file HTML.

Uses the installed Chrome (no browser download needed):
    .venv\\Scripts\\python.exe tools\\browser_smoke.py

Covers as far as possible without listening to audio: offline file://,
?diag=1, no external requests, falling roll play/pause/seek/highlight,
attached keyboard, three views with staff/jianpu current-position markers,
piano sample decode, hand filter, and no page/console errors.
"""

from __future__ import annotations

import argparse
import bisect
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_HTML = ROOT / "dist" / "跟弹学习页_v2.html"
DEFAULT_SHOT = ROOT / "logs" / "p5" / "p5_preview_roll.png"


def parse_clock(s: str) -> float:
    m = re.search(r"(\d+):(\d+(?:\.\d+)?)", s)
    if not m:
        raise ValueError(f"no time in {s!r}")
    return int(m.group(1)) * 60 + float(m.group(2))


def event_onsets(score_doc: dict) -> list[tuple[int, int, int]]:
    """(onTick, pitch, durTicks) in code order."""
    out = []
    tick = 0
    for row in score_doc["code"]:
        tick += int(row[0])
        out.append((tick, int(row[1]), int(row[2])))
    return out


def score_tick_at_time(t: float, score_doc: dict) -> float:
    beats = score_doc["beatTimes"]
    end = score_doc["durationMs"] / 1000.0
    if t <= beats[0]:
        return 0.0
    if t >= end:
        return float(score_doc["totalTicks"])
    if t >= beats[-1]:
        tail = end - beats[-1]
        frac = (t - beats[-1]) / tail if tail > 0 else 1.0
        return min(float(score_doc["totalTicks"]),
                   (len(beats) - 1 + frac) * score_doc["div"])
    i = bisect.bisect_right(beats, t) - 1
    return (i + (t - beats[i]) / (beats[i + 1] - beats[i])) * score_doc["div"]


def score_measure_index(tick: float, score_doc: dict) -> int:
    pickup = int(score_doc.get("pickupTicks") or 0)
    per = score_doc["timeSigNum"][0] * score_doc["div"]
    if pickup and tick < pickup:
        return 0
    idx = int((tick - pickup) // per) + (1 if pickup else 0)
    return max(0, min(score_doc["measureCount"] - 1, idx))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--html", type=Path, default=DEFAULT_HTML)
    parser.add_argument("--screenshot", type=Path, default=DEFAULT_SHOT)
    parser.add_argument("--id", default="clean01",
                        help="score folder under 曲目/ used for expected payload values")
    args = parser.parse_args()

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright is not installed; pip install playwright")
        return 2

    folder = args.html.parent.parent / "曲目" / args.id
    score_path = folder / "60_score_code.json"
    score_doc = json.loads(score_path.read_text(encoding="utf-8"))
    staff_doc = json.loads((folder / "60_staff_pages.json").read_text(encoding="utf-8"))
    roll_doc = json.loads((folder / "60_roll.json").read_text(encoding="utf-8"))
    export_log = json.loads((folder / "60_export_log.json").read_text(encoding="utf-8"))
    note_count = len(score_doc["code"])
    measure_count = int(score_doc["measureCount"])
    on_tick_list = event_onsets(score_doc)
    expected_groups = len({x[0] for x in on_tick_list})
    staff_pages = len(staff_doc["pages"])
    expected_pitches = sorted(int(row[1]) for row in score_doc["code"])
    expected_dur_labels = sorted(round(int(row[2]) / float(score_doc["div"]), 3)
                                for row in score_doc["code"])
    midi_export_path = folder / "44_score_export.mid"
    midi_expected = midi_export_path.read_bytes()
    midi_download_out = args.screenshot.with_name("p5_midi_smoke_download.mid")
    checks = []
    page_errors: list[str] = []
    console_errors: list[str] = []
    requests: list[str] = []

    args.screenshot.parent.mkdir(parents=True, exist_ok=True)

    def check(ok: bool, label: str) -> None:
        checks.append(ok)
        print(("[PASS] " if ok else "[FAIL] ") + label)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome", headless=True,
            args=["--autoplay-policy=no-user-gesture-required"],
        )
        context = browser.new_context(viewport={"width": 1280, "height": 1100})
        page = context.new_page()
        page.on("pageerror", lambda exc: page_errors.append(str(exc)))
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("request", lambda req: requests.append(req.url))

        print(f"INFO score notes={note_count} measures={measure_count} staffPages={staff_pages} "
              f"editRevision={score_doc.get('editRevision', 0)}")
        url = args.html.resolve().as_uri() + "?diag=1"
        page.goto(args.html.resolve().as_uri(), wait_until="load")
        page.wait_for_timeout(300)
        plain_text = page.locator("body").inner_text()
        check(page.locator("#diagPanel").is_hidden(), "diagnostic panel hidden without ?diag=1")
        check("P5" not in plain_text and "Transkun" not in plain_text and "Verovio" not in plain_text,
              "normal page text contains no internal stage names")
        page.goto(url, wait_until="load")
        page.wait_for_selector("#diag.show", timeout=15000)
        page.wait_for_function("document.body.dataset.audioSource === 'grand-piano'", timeout=20000)
        page.wait_for_timeout(500)

        check(page.locator("#midiBtn").is_visible(), "MIDI download button is visible")
        check("MIDI" in page.locator("#midiBtn").inner_text(), "button labels MIDI download")
        with page.expect_download() as midi_dl_info:
            page.locator("#midiBtn").click()
        midi_download = midi_dl_info.value
        midi_download.save_as(str(midi_download_out))
        check(midi_download.suggested_filename == "One-night_clean01_score.mid",
              f"MIDI download filename ({midi_download.suggested_filename})")
        check(midi_download_out.read_bytes() == midi_expected,
              "downloaded MIDI bytes equal 44_score_export.mid")
        check(page.locator("body").get_attribute("data-midi-downloaded") == "1" and
              page.locator("body").get_attribute("data-midi-bytes") == str(len(midi_expected)),
              "MIDI download handler reports the exported byte count")

        diag = json.loads(page.locator("#diag").inner_text())
        check(diag.get("曲目数") == 1, f"diag songs = 1 ({diag.get('曲目数')})")
        check(diag.get("音数") == note_count, f"diag note count = {note_count} ({diag.get('音数')})")
        check(diag.get("声明音数") == note_count, f"diag declared note count = {note_count}")
        check(diag.get("时长ms") == roll_doc["durationMs"], "diag roll duration matches 60_roll")
        check(diag.get("外链数") == 0, f"diag external links = 0 ({diag.get('外链数')})")
        check(diag.get("外部请求数") == 0, f"diag external requests = 0 ({diag.get('外部请求数')})")
        check(isinstance(diag.get("解码耗时ms"), (int, float)), f"diag has decodeMs ({diag.get('解码耗时ms')})")
        check(diag.get("页面") == "v2 三视图 · 下落卷帘", "diag page identity is the three-view falling-roll player")
        check(diag.get("编辑修订") == int(score_doc.get("editRevision", 0)), "diag editRevision matches score")
        check("校对音数" not in diag and "待导出改动数" not in diag, "diag has no proofreader fields")
        check(diag.get("量化音数") == note_count and diag.get("量化声明音数") == note_count,
              f"diag quantized note count = {note_count}")
        check(diag.get("简谱音数") == note_count, f"diag jianpu note count = {note_count}")
        check(diag.get("三视图音数一致") is True, "diag says all three views have equal note counts")
        check(diag.get("当前视图") == "roll", "initial view is roll")
        check(diag.get("五线谱页数") == staff_pages,
              f"diag staff page count = {staff_pages} ({diag.get('五线谱页数')})")
        check(diag.get("小节数") == measure_count, f"diag measure count = {measure_count}")
        check(diag.get("拍号") == score_doc["timeSig"], "diag time signature matches score")
        check(diag.get("速度bpm") == score_doc["bpm"], "diag bpm matches score")
        check(diag.get("调号") == score_doc["keySig"], "diag keySig matches score")
        check(diag.get("量化时长ms") == score_doc["durationMs"], "diag quantized duration matches score")

        check("One night" in page.locator("#songTitle").inner_text(), "title rendered: One night")
        check(page.locator("#seek").get_attribute("max") == str(roll_doc["durationMs"]),
              "seek max = roll duration")
        check(page.locator("body").get_attribute("data-audio-source") == "grand-piano",
              "playback uses the sampled grand piano instrument")
        check("大钢琴" in page.locator("#playBtn").inner_text(),
              "play button labels the grand piano instrument")
        check(page.locator("body").get_attribute("data-piano-sample-count") == "30",
              "all 30 grand piano samples decoded")
        if page.locator("#speedRange").count():
            check(page.locator("#handsGroup").is_visible() and
                  "手别未知" in page.locator("#handsNote").inner_text(),
                  "practice deck discloses unknown hand data instead of guessing")
        else:
            check(page.locator("#handsGroup").is_hidden(),
                  "hand filter group hidden without hand data")
        check(page.locator("[data-hand='L']").is_disabled(), "L hand button disabled without hand data")
        check(page.locator("[data-hand='R']").is_disabled(), "R hand button disabled without hand data")
        check(page.locator("#roll").evaluate("c => c.width > 0 && c.height > 0"), "roll canvas has pixels")
        check(page.locator("#keys").evaluate("c => c.width > 0 && c.height > 0"), "keys canvas has pixels")
        check(page.locator("#rollView #keysWrap").count() == 1,
              "keyboard is attached inside the falling roll view")
        check(page.locator("body").get_attribute("data-roll-direction") == "falling",
              "roll direction is falling")
        check(page.locator("#roll").get_attribute("data-piano-note-shape") == "rounded-arc",
              "piano roll draws rounded note blocks with arc corners")
        check(page.locator("#roll").get_attribute("data-piano-note-outline") == "rounded-glow",
              "piano roll keeps rounded outlines and an active-note glow")
        check(page.locator("#roll").get_attribute("data-piano-grid") == "half-second",
              "piano roll has a half-second subgrid for clearer timing")
        check(page.locator("#rollView").is_visible(), "roll view visible at load")
        check(not page.locator("#staffView").is_visible() and not page.locator("#jianpuView").is_visible(),
              "other views hidden at load")
        check(page.locator(".viewtab").count() == 3 and
              page.locator(".viewtab[data-view='verify']").count() == 0 and
              page.locator("#verifyView").count() == 0, "proofreader tab/view is absent")
        check(page.locator(".legend").count() == 0, "roll legend is removed")
        check(page.locator("#staffHost .staff-page").count() == staff_pages,
              f"{staff_pages} staff page wrappers preloaded")
        check(page.locator("#staffHost .staff-page svg").count() >= staff_pages, "staff SVG rendered")

        # Jianpu DOM is rendered from 60_score_code.
        check(page.locator("#jianpuHost .jp-note").count() == note_count,
              f"jianpu has {note_count} note digits")
        check(page.locator("#jianpuHost .jp-measure").count() == measure_count,
              f"jianpu has {measure_count} measures")
        pickup_ticks = int(score_doc.get("pickupTicks") or 0)
        if pickup_ticks:
            pickup_notes = sum(1 for on, _pitch, _dur in on_tick_list if on < pickup_ticks)
            check(page.locator("#jianpuHost .jp-measure[data-measure='1'] .jp-note").count()
                  == pickup_notes,
                  f"jianpu pickup measure has its {pickup_notes} opening notes")
            check("含弱起" in page.locator("#jianpuInfo").inner_text(),
                  "jianpu info labels the pickup measure")
        check(page.locator("#jianpuHost .jp-group").count() == expected_groups,
              f"jianpu has {expected_groups} onset chord groups")
        jp_count_attr = page.locator("#jianpuHost").get_attribute("data-note-count")
        check(jp_count_attr == str(note_count), f"jianpu data-note-count = {note_count}")
        jp_pitches = sorted(int(x) for x in page.eval_on_selector_all(
            "#jianpuHost .jp-note", "els => els.map(e => e.dataset.pitch)"))
        check(jp_pitches == expected_pitches, "jianpu pitch multiset equals score code")
        jp_labels = sorted(round(float(x), 3) for x in page.eval_on_selector_all(
            "#jianpuHost .jp-beats", "els => els.map(e => e.textContent.trim())"))
        check(jp_labels == expected_dur_labels, "jianpu duration labels equal score code durations")
        check("不代表左右手" in page.locator("#staffView").inner_text(),
              "staff view labels display split as not hand")
        check("MIDI≥60" in page.locator("#staffView").inner_text(), "staff view mentions display split")

        page.screenshot(path=str(args.screenshot), full_page=True)
        check(args.screenshot.exists() and args.screenshot.stat().st_size > 1000, "roll screenshot saved")

        time0 = parse_clock(page.locator("#time").inner_text())
        page.locator("#playBtn").click()
        if page.locator("#countdownToggle").count():
            page.wait_for_function(
                "document.getElementById('playBtn').textContent.includes('暂停') && "
                "Number(document.body.dataset.timeMs) > 350", timeout=6500)
        else:
            page.wait_for_timeout(800)
        time1 = parse_clock(page.locator("#time").inner_text())
        check(time1 > time0 + 0.2, f"play advances time ({time0:.2f} -> {time1:.2f})")
        check(page.locator("#playBtn").get_attribute("aria-pressed") == "true", "play button in playing state")
        check(int(page.locator("body").get_attribute("data-piano-scheduled") or 0) > 0,
              "playback scheduled decoded grand piano samples")
        check(page.locator("body").get_attribute("data-playback-duration-refinement")
              == "full-body-short-release-v181",
              "piano playback holds note body through note-off with only a short release tail")
        check(page.locator("body").get_attribute("data-playback-attack-release-lead-ms") == "12"
              and page.locator("body").get_attribute("data-playback-release-tail-ms") == "18",
              "playback envelope no longer begins its fade 60 ms before note-off")
        check(page.locator("body").get_attribute("data-synth-scheduled") == "0",
              "playback did not use the oscillator fallback")
        page.locator("#playBtn").click()
        page.wait_for_timeout(200)
        paused_text = page.locator("#time").inner_text()
        page.wait_for_timeout(400)
        check(page.locator("#time").inner_text() == paused_text, "pause stops time")
        check(page.locator("#playBtn").get_attribute("aria-pressed") == "false", "play button in paused state")

        page.locator("#seek").evaluate(
            "el => { el.value = '30000'; el.dispatchEvent(new Event('input', {bubbles:true})); "
            "el.dispatchEvent(new Event('change', {bubbles:true})); }"
        )
        page.wait_for_timeout(250)
        check(abs(parse_clock(page.locator("#time").inner_text()) - 30.0) < 0.2,
              "seek to 30000 ms shows ~30s")
        expected_active = page.evaluate(
            "() => JSON.parse(document.getElementById('song-data').textContent).notes"
            ".filter(n => n.onMs <= 30000 && 30000 < n.offMs).length"
        )
        data_time = page.locator("body").get_attribute("data-time-ms")
        data_active = page.locator("body").get_attribute("data-active-count")
        check(expected_active > 0, f"there are notes sounding at 30s ({expected_active})")
        check(data_time == "30000", f"highlight time equals seek time ({data_time})")
        check(data_active == str(expected_active),
              f"active highlight count matches roll at 30s ({data_active} vs {expected_active})")
        page.screenshot(path=str(args.screenshot.with_name("p5_preview_roll_30s.png")), full_page=True)
        saved_time_text = page.locator("#time").inner_text()

        # View switching must not reset time / playback state.
        page.locator(".viewtab[data-view='staff']").click()
        page.wait_for_timeout(400)
        check(page.locator("body").get_attribute("data-view") == "staff", "tab switches to staff")
        check(not page.locator("#rollView").is_visible() and page.locator("#staffView").is_visible(),
              "staff pane shown and roll pane hidden")
        check(page.locator("body").get_attribute("data-time-ms") == "30000" and
              page.locator("#time").inner_text() == saved_time_text, "staff switch keeps time")
        check(page.locator("#staffHost .staff-page").count() == staff_pages,
              f"staff view still has {staff_pages} pages after switch")
        tick_30 = score_tick_at_time(30.0, score_doc)
        measure_idx_30 = score_measure_index(tick_30, score_doc)
        measure_label_30 = ("弱起小节" if (pickup_ticks and measure_idx_30 == 0)
                            else f"第 {measure_idx_30 + 1} 小节")
        check(measure_label_30 in page.locator("#staffNow").inner_text(),
              f"staff now label at 30s = {measure_label_30}")
        check(page.locator("#staffHost g.measure.current-measure").count() == 1 and
              page.locator("#staffHost g.measure.current-measure").get_attribute("data-measure")
              == str(measure_idx_30 + 1),
              "staff current measure is outlined")
        check(page.locator("#staffCursor").is_visible() and
              page.locator("#staffCursor .staff-cursor-line").is_visible(),
              "staff current-position cursor is visible")
        check(page.locator("#staffHost").evaluate("h => h.scrollTop > 0"),
              "staff host auto-scrolled to the current measure")
        page.screenshot(path=str(args.screenshot.with_name("p5_preview_staff.png")))
        page.locator("#staffHost .staff-page").first.screenshot(
            path=str(args.screenshot.with_name("p5_staff_page1.png")))
        check(args.screenshot.with_name("p5_staff_page1.png").exists(), "staff page 1 screenshot saved")

        page.locator(".viewtab[data-view='jianpu']").click()
        page.wait_for_timeout(400)
        check(page.locator("body").get_attribute("data-view") == "jianpu", "tab switches to jianpu")
        check(page.locator("#jianpuView").is_visible() and not page.locator("#staffView").is_visible(),
              "jianpu pane shown")
        check(page.locator("body").get_attribute("data-time-ms") == "30000" and
              page.locator("#time").inner_text() == saved_time_text, "jianpu switch keeps time")
        check(measure_label_30 in page.locator("#jianpuNow").inner_text(),
              f"jianpu now label at 30s = {measure_label_30}")
        check(page.locator("#jianpuHost .jp-measure.current").count() == 1 and
              page.locator("#jianpuHost .jp-measure.current").get_attribute("data-measure")
              == str(measure_idx_30 + 1),
              "jianpu current measure is highlighted")
        check(page.locator("#jianpuHost .jp-group.current").count() == 1,
              "jianpu has one current note group")
        check(page.locator("#jianpuHost").evaluate("h => h.scrollTop > 0"),
              "jianpu host auto-scrolled to the current measure")
        page.screenshot(path=str(args.screenshot.with_name("p5_preview_jianpu.png")))

        page.locator(".viewtab[data-view='roll']").click()
        page.wait_for_timeout(300)
        check(page.locator("body").get_attribute("data-view") == "roll", "tab switches back to roll")
        check(page.locator("#rollView").is_visible(), "roll pane visible again")
        check(page.locator("body").get_attribute("data-time-ms") == "30000",
              "roll switch keeps time")
        check(page.locator("body").get_attribute("data-active-count") == str(expected_active),
              "roll highlight still consistent after switching back")
        check(page.locator("#staffNow").is_hidden() and page.locator("#jianpuNow").is_hidden(),
              "score cursors hidden after returning to roll")

        page.locator(".viewtab[data-view='roll']").click()
        page.wait_for_timeout(200)
        page.locator("#restartBtn").click()
        page.wait_for_timeout(200)
        check(parse_clock(page.locator("#time").inner_text()) < 0.1, "restart returns to 0")

        # Offline reload: file:// must still work with network disabled.
        context.set_offline(True)
        page.reload(wait_until="load")
        page.wait_for_selector("#diag.show", timeout=15000)
        page.wait_for_timeout(300)
        check("曲目数" in page.locator("#diag").inner_text(), "offline reload still shows diag")
        check(page.locator("#roll").evaluate("c => c.width > 0"), "offline reload still draws canvas")
        page.locator(".viewtab[data-view='staff']").click()
        page.wait_for_timeout(200)
        check(page.locator("#staffView").is_visible() and
              page.locator("#staffHost .staff-page").count() == staff_pages,
              "offline staff SVGs still available")

        # ?view=jianpu is valid; the removed ?view=verify falls back to roll.
        page.goto(url + "&view=jianpu", wait_until="load")
        page.wait_for_selector("#diag.show", timeout=15000)
        page.wait_for_timeout(200)
        check(page.locator("body").get_attribute("data-view") == "jianpu", "?view=jianpu deep link works")
        check(page.locator("#jianpuView").is_visible(), "deep link shows jianpu pane")
        page.goto(url + "&view=verify", wait_until="load")
        page.wait_for_selector("#diag.show", timeout=15000)
        page.wait_for_timeout(200)
        check(page.locator("body").get_attribute("data-view") == "roll", "?view=verify falls back to roll")
        check(page.locator("#rollView").is_visible() and page.locator("#verifyView").count() == 0,
              "removed proofreader does not open")

        # Synthetic hand data in a temporary copy: hand buttons/filters are no
        # longer dead when a P5 hand edit gives the roll actual L/R values.
        raw_html = args.html.read_text(encoding="utf-8")
        sm = re.search(r'<script id="song-data" type="application/json">(.*?)</script>', raw_html, re.S)
        if sm:
            song = json.loads(sm.group(1))
            if song["notes"]:
                # Tag every note so both the legacy any-hand gate and the new
                # complete-map gate see a consistent, fully labelled score.
                for note in song["notes"]:
                    note["hand"] = "L"
                compact = json.dumps(song, ensure_ascii=False, separators=(",", ":"))
                compact = compact.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
                temp_html = args.html.parent / "_p5_hand_filter_probe.html"
                temp_html.write_text(raw_html[:sm.start(1)] + compact + raw_html[sm.end(1):], encoding="utf-8")
                page2 = context.new_page()
                page2.on("pageerror", lambda exc: page_errors.append(str(exc)))
                page2.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
                page2.on("request", lambda req: requests.append(req.url))
                page2.goto(temp_html.resolve().as_uri() + "?diag=1", wait_until="load")
                page2.wait_for_selector("#diag.show", timeout=15000)
                page2.wait_for_timeout(250)
                check(not page2.locator("[data-hand='L']").is_disabled(),
                      "synthetic hand data enables L hand button")
                check(page2.locator("#handsGroup").is_visible(),
                      "synthetic hand data reveals the hand filter group")
                check(page2.locator("body").get_attribute("data-hand-filter") == "all",
                      "hand filter starts at all")
                page2.locator("[data-hand='L']").click()
                check(page2.locator("body").get_attribute("data-hand-filter") == "L",
                      "clicking L sets hand filter")
                page2.locator("#seek").evaluate(
                    "el => { el.value='30000'; el.dispatchEvent(new Event('input',{bubbles:true})); "
                    "el.dispatchEvent(new Event('change',{bubbles:true})); }")
                page2.wait_for_timeout(200)
                check(page2.locator("body").get_attribute("data-active-count") == str(expected_active),
                      "L filter keeps the active L note")
                page2.locator("[data-hand='R']").click()
                page2.wait_for_timeout(200)
                check(page2.locator("body").get_attribute("data-active-count") == "0",
                      "R filter hides the active L note")
                page2.locator("[data-hand='all']").click()
                page2.wait_for_timeout(150)
                check(page2.locator("body").get_attribute("data-active-count") == str(expected_active),
                      "all filter shows the hand-tagged note again")
                page2.close()
                temp_html.unlink(missing_ok=True)
            else:
                check(False, "synthetic hand filter setup: no active note at 30s")

        external_requests = [u for u in requests if re.match(r"^https?://", u)]
        check(not external_requests, f"no http(s) requests were made ({len(external_requests)})")
        check(not page_errors, f"no page errors ({len(page_errors)})")
        check(not console_errors, f"no console errors ({len(console_errors)})")
        if page_errors:
            print("  page errors:", page_errors[:5])
        if console_errors:
            print("  console errors:", console_errors[:5])

        browser.close()

    print("\nRESULT: " + ("PASS" if all(checks) else "FAIL") + f" — {sum(checks)}/{len(checks)} checks")
    print(f"screenshot: {args.screenshot}")
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
