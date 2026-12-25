#!/usr/bin/env python3
"""Browser-level check for the controlled v1.9.4 triplet/grace fixture page."""

from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "logs" / "web" / "v194_quant_fixture.html"

passed = 0
failed: list[str] = []


def check(ok: bool, label: str):
    global passed
    if ok:
        passed += 1
        print("[PASS] " + label)
    else:
        failed.append(label)
        print("[FAIL] " + label)


def main() -> int:
    if not HTML.exists():
        raise SystemExit("run tools/quantize_piano_integration_test.py first")
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1200})
        errors, failed_requests = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("requestfailed", lambda r: failed_requests.append(r.url))
        page.goto(HTML.resolve().as_uri(), wait_until="load", timeout=60000)
        page.wait_for_function("document.body.dataset.pianoState === 'ready'", timeout=20000)
        page.wait_for_timeout(500)
        data = page.evaluate("""(() => {
          const score = JSON.parse(document.getElementById('score-data').textContent);
          const roll = JSON.parse(document.getElementById('song-data').textContent);
          return {q: score.quantization, noteCount: roll.notes.length,
            ornaments: roll.notes.filter(n => n.ornament && n.ornament.kind === 'grace').map(n => n.eventId),
            scoreCodeCount: score.code.length};
        })()""")
        check(data["q"]["version"] == "piano-adaptive-triplet-grace-v194"
              and data["q"]["tripletBeatCount"] == 3 and data["q"]["tripletOnsetCount"] == 12
              and data["q"]["graceCount"] == 1,
              "embedded score exposes triplet and grace counts")
        check(data["noteCount"] == data["scoreCodeCount"] == 24
              and data["ornaments"] == ["n0015"],
              "embedded roll retains the grace event while keeping all 24 notes")
        check(page.evaluate("document.body.dataset.handData") == "full",
              "adaptive ticks do not break full hand-map / single-hand unlock")
        page.screenshot(path=str(ROOT / "logs/web/v194_quant_fixture_roll.png"), full_page=True)
        page.locator(".viewtab[data-view='staff']").click()
        page.wait_for_timeout(400)
        html = page.locator("#staffHost").inner_html()
        check(page.locator("#staffView").is_visible() and page.locator("#staffHost svg").count() >= 1,
              "staff view renders the tuplets/grace fixture")
        check(html.count('class="tuplet"') >= 3,
              "rendered staff SVG contains triplet bracket/number groups")
        page.screenshot(path=str(ROOT / "logs/web/v194_quant_fixture_staff.png"), full_page=True)
        check(not errors and not failed_requests,
              f"fixture page loads with no JS errors/failed requests ({len(errors)}/{len(failed_requests)})")
        browser.close()
    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed+len(failed)} checks")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
