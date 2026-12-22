#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Playwright acceptance for a generated guitar six-string fretboard page.

Requires a real guitar job folder (e.g. one produced with guitar mode) and its
built HTML.  Validates the guitar-specific DOM/ARIA/data contract, all three
guitar views, staff string/fret labels, jianpu positions, no desktop/mobile
overflow, and offline-safe rendering.

    .venv\\Scripts\\python.exe tools\\guitar_page_test.py --id <score_id> ^
        --html dist\\jobs\\<score_id>.html
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LABELS = ("E", "A", "D", "G", "B", "e")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    ap.add_argument("--html", type=Path, required=True)
    ap.add_argument("--screenshots", type=Path,
                    default=ROOT / "logs" / "web" / "guitar_ui_validation")
    args = ap.parse_args()
    html = args.html if args.html.is_absolute() else ROOT / args.html
    folder = ROOT / "曲目" / args.id
    score = json.loads((folder / "60_score_code.json").read_text(encoding="utf-8"))
    roll = json.loads((folder / "60_roll.json").read_text(encoding="utf-8"))
    staff = json.loads((folder / "60_staff_pages.json").read_text(encoding="utf-8"))
    guitar = score.get("guitar") or {}
    positions = {p["eventId"]: p for p in guitar.get("positions", [])}
    checks: list[tuple[bool, str]] = []
    page_errors: list[str] = []
    console_errors: list[str] = []

    def check(ok: bool, label: str) -> None:
        checks.append((bool(ok), label))
        print(("[PASS] " if ok else "[FAIL] ") + label, flush=True)

    check(score.get("transcriptionMode") == "guitar" and roll.get("transcriptionMode") == "guitar",
          "score and raw roll are both guitar payloads")
    check(guitar.get("tuning") == [40, 45, 50, 55, 59, 64] and guitar.get("maxFret") == 22,
          "standard low-E..high-e tuning with 22 max fret recorded")
    check(len(positions) == len(score.get("code", [])) == len(roll.get("notes", [])) and
          len(score.get("code", [])) > 0, "one string/fret position per score and roll note")
    for note in roll.get("notes", []):
        pos = positions.get(note.get("eventId"))
        ok = bool(pos) and note.get("string") == pos["string"] and note.get("fret") == pos["fret"]
        ok = ok and 0 <= pos["string"] < 6 and 0 <= pos["fret"] <= 22
        ok = ok and note.get("pitch") == guitar["tuning"][pos["string"]] + pos["fret"]
        if not ok:
            check(False, "guitar note pitch equals tuning[string] + fret")
            break
    else:
        check(True, "every roll string/fret agrees with the score and sounds its pitch")
    check(staff.get("transcriptionMode") == "guitar" and staff.get("clef") == "Treble8vb" and
          staff.get("writtenPitchOffsetSemitones") == 12 and staff.get("notesOnBottom") == 0 and
          staff.get("staffKind") == "guitar_octave_transposing_treble",
          "staff is one written-pitch +12 Treble8vb guitar staff, not a piano split")
    svg = "\n".join(staff.get("pages", []))
    check(svg.count("verse") >= len(score["code"]) and "Gtr" in svg and "Guitar" in svg,
          "guitar-clef SVG carries a string/fret lyric for every score note")
    playable = sorted(
        [n for n in roll.get("notes", [])
         if isinstance(n.get("string"), int) and isinstance(n.get("fret"), int)],
        key=lambda n: (n.get("onMs", 0), n.get("pitch", 0)),
    )
    first_note = playable[0]
    open_note = next((n for n in playable if n.get("fret") == 0), None)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright is not installed")
        return 2
    args.screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True,
                                     args=["--autoplay-policy=no-user-gesture-required"])
        page = browser.new_page(viewport={"width": 1440, "height": 1200})
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.goto(html.resolve().as_uri(), wait_until="load")
        page.wait_for_timeout(800)
        check(len(page_errors) == 0 and len(console_errors) == 0,
              "guitar page loads without JS/page errors")
        check(page.locator("body").get_attribute("data-instrument") == "guitar",
              "body declares guitar instrument")
        check(page.locator(".viewtab").all_inner_texts() == ["六线谱", "吉他五线谱", "吉他简谱"],
              "view tabs are 六线谱 / 吉他五线谱 / 吉他简谱")
        check(page.locator("#handsGroup").is_hidden(),
              "piano left/right-hand controls are hidden in guitar mode")
        page.wait_for_function("document.body.dataset.audioSource === 'acoustic-guitar-samples'", timeout=25000)
        check(page.locator("body").get_attribute("data-playback-instrument") == "guitar" and
              page.locator("body").get_attribute("data-playback-sample-count") == "26",
              "guitar page decodes its 26-root acoustic guitar sample bank")
        check("原声吉他" in page.locator("#playBtn").inner_text() and
              "大钢琴" not in page.locator("#playBtn").inner_text(),
              "play button says 原声吉他, not 大钢琴")
        credit = page.locator("#audioCredit").inner_text()
        check("原声吉他音色" in credit and "Tone.js guitar-acoustic" in credit and
              "FluidR3_GM" in credit and "CC BY 3.0" in credit and "不是原曲录音" in credit and
              "大钢琴" not in credit,
              "guitar playback credits the real-guitar samples and says it is not the original recording")
        page.locator("#playBtn").click()
        page.wait_for_function(
            "document.getElementById('playBtn').textContent.includes('暂停') && "
            "Number(document.body.dataset.timeMs) > 350", timeout=7000)
        check(int(page.locator("body").get_attribute("data-piano-scheduled") or 0) > 0 and
              page.locator("body").get_attribute("data-synth-scheduled") == "0",
              "playback schedules decoded acoustic guitar samples, without oscillator fallback")
        page.locator("#playBtn").click()
        page.wait_for_timeout(180)
        check(page.locator("#playBtn").get_attribute("aria-pressed") == "false",
              "guitar sample playback pauses cleanly")
        page.wait_for_timeout(250)
        check(page.locator("#roll").get_attribute("data-layout") == "guitar-six-string-lanes",
              "roll canvas uses six guitar-string lanes")
        check(page.locator("#keys").get_attribute("data-layout") == "guitar-fretboard-6x23",
              "bottom canvas is the six-string 0..22 fretboard")
        check(page.locator("#windowInfo").inner_text().startswith("六弦标准调弦"),
              "guitar roll header explains strings/frets")
        check(page.locator("#guitarCue").is_visible() and
              "左手按哪里" in page.locator("#guitarCue").inner_text() and
              "右手拨哪根" in page.locator("#guitarCue").inner_text(),
              "guitar roll has a prominent 现在怎么弹 left-hand/right-hand cue")
        page.evaluate("() => { const s=document.getElementById('seek'); s.value='0'; s.dispatchEvent(new Event('input',{bubbles:true})); }")
        page.wait_for_timeout(120)
        first_string = 6 - first_note["string"]
        first_text = f"{first_string}弦 · " + ("空弦（0）" if first_note["fret"] == 0 else f"{first_note['fret']}品")
        cue = page.locator("#guitarCue")
        if first_note.get("onMs", 0) > 0:
            check(cue.get_attribute("data-mode") == "next" and
                  "下一个：" in page.locator("#guitarCueMain").inner_text() and
                  first_text in page.locator("#guitarCueMain").inner_text(),
                  "before the first attack the cue clearly previews its string and fret")
        page.evaluate("(v) => { const s=document.getElementById('seek'); s.value=String(v); s.dispatchEvent(new Event('input',{bubbles:true})); }",
                      first_note["onMs"] + 25)
        page.wait_for_timeout(160)
        check(cue.get_attribute("data-mode") == "current" and
              first_text in page.locator("#guitarCueMain").inner_text() and
              f"{first_string}:{first_note['fret']}" in (cue.get_attribute("data-positions") or "") and
              "左手" in page.locator("#guitarCueHelp").inner_text() and
              "右手" in page.locator("#guitarCueHelp").inner_text() and
              "然后：" in page.locator("#guitarCueNext").inner_text(),
              "during a note the cue gives exact fret, hand action and what comes next")
        if open_note is not None:
            page.evaluate("(v) => { const s=document.getElementById('seek'); s.value=String(v); s.dispatchEvent(new Event('input',{bubbles:true})); }",
                          open_note["onMs"] + 20)
            page.wait_for_timeout(160)
            open_string = 6 - open_note["string"]
            open_main = page.locator("#guitarCueMain").inner_text()
            open_help = page.locator("#guitarCueHelp").inner_text()
            # A chord group may contain other fretted strings at the same
            # onset, so the help can say "…是空弦，不用按左手" rather than
            # the solo-note wording "左手不用按".  Both explicitly free the
            # left hand for this open string and still give a right-hand pluck.
            check(f"{open_string}弦 · 空弦（0）" in open_main and
                  "不用按左手" in open_help and "右手" in open_help and "拨响" in open_help,
                  "an open-string note is explicitly explained as no left-hand press, including inside a chord group")
            page.evaluate("(v) => { const s=document.getElementById('seek'); s.value=String(v); s.dispatchEvent(new Event('input',{bubbles:true})); }",
                          first_note["onMs"] + 25)
            page.wait_for_timeout(120)
        page.screenshot(path=str(args.screenshots / "guitar_roll_1440.png"), full_page=True)

        page.locator('.viewtab[data-view="staff"]').click()
        page.wait_for_timeout(300)
        check(page.locator("#staffView").is_visible() and
              page.locator("#staffHost .staff-page").count() == staff["pageCount"] and
              page.locator("#staffHost .staff-page svg").count() >= staff["pageCount"],
              "staff tab shows the guitar staff page")
        check("Treble8vb" in page.locator("#staffInfo").inner_text() and
              "弦名+品" in page.locator("#staffNote").inner_text(),
              "guitar staff explains its octave-transposing clef and string/fret labels")
        check(page.locator("#staffHost .staff-page svg").count() >= 1 and
              "Gtr" in page.locator("#staffHost").inner_html(),
              "guitar staff is rendered with Gtr instrument and single treble system")
        page.screenshot(path=str(args.screenshots / "guitar_staff_1440.png"), full_page=True)

        page.locator('.viewtab[data-view="jianpu"]').click()
        page.wait_for_timeout(300)
        check(page.locator("#jianpuView").is_visible(), "guitar jianpu tab is visible")
        check(page.locator("#jianpuHost .jp-pos").count() == len(score["code"]),
              "jianpu shows a string/fret chip on every note")
        dom_positions = page.evaluate("""() => [...document.querySelectorAll('#jianpuHost .jp-note')].map(
            e => [e.dataset.eventId, Number(e.dataset.string), Number(e.dataset.fret), e.querySelector('.jp-pos')?.textContent])""")
        ok = len(dom_positions) == len(score["code"])
        for eid, string, fret, label in dom_positions:
            pos = positions.get(eid)
            if not pos or pos["string"] != string or pos["fret"] != fret or label != LABELS[string] + str(fret):
                ok = False
                break
        check(ok, "jianpu string/fret chips agree with the same score positions")
        check("吉他简谱" in page.locator("#jianpuHead").inner_text() and
              "数字＝实际发声音级" in page.locator("#jianpuHead").inner_text(),
              "jianpu header names guitar sounding pitch and string/fret chips")
        page.screenshot(path=str(args.screenshots / "guitar_jianpu_1440.png"), full_page=True)

        for width in (1440, 390, 320):
            page.set_viewport_size({"width": width, "height": 900})
            page.wait_for_timeout(250)
            check(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"),
                  f"guitar page has no horizontal overflow at {width}px ({page.locator('#jianpuView').is_visible() and 'jianpu' or 'view'})")
        page.locator('.viewtab[data-view="roll"]').click()
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(300)
        check(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1") and
              page.locator("#roll").get_attribute("data-layout") == "guitar-six-string-lanes" and
              page.locator("#guitarCue").is_visible(),
              "guitar roll/fretboard and play cue render without overflow at 390px")
        page.set_viewport_size({"width": 320, "height": 740})
        page.wait_for_timeout(220)
        check(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1") and
              page.locator("#guitarCue").is_visible(),
              "guitar play cue stays inside the narrow 320px viewport")
        page.screenshot(path=str(args.screenshots / "guitar_roll_390.png"), full_page=True)
        check(len(page_errors) == 0, "no uncaught JS errors during guitar view switching")
        browser.close()

    failed = [label for ok, label in checks if not ok]
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {len(checks) - len(failed)}/{len(checks)} checks")
    if failed:
        print("FAILED:", failed)
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
