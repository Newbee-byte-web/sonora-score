# -*- coding: utf-8 -*-
"""Browser acceptance for the homepage section refinement (2026-12-20).

Covers: slightly larger navigation, 3D flip hero console, avatar-menu
“我的谱子” entry, protected My Scores route (empty and populated states),
server-side score sync/delete, mobile layout and reduced-motion fallback.

Run with the app server up (default http://127.0.0.1:8765):
    .venv\\Scripts\\python.exe web\\home_section_test.py
Isolated server:
    set SONORA_BASE=http://127.0.0.1:8877/web/
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "logs" / "web"
BASE = os.environ.get("SONORA_BASE", "http://127.0.0.1:8765/web/").rstrip("/") + "/"
API = BASE.rsplit("/web/", 1)[0]

if str(ROOT / "web") not in sys.path:
    sys.path.insert(0, str(ROOT / "web"))
from auth_smoke_test import Client  # noqa: E402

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


def clear_toasts(page) -> None:
    page.evaluate("() => { const el = document.getElementById('toastRoot'); if (el) el.innerHTML = ''; }")


def main() -> int:
    nonce = str(time.time_ns())
    email = f"home-section-{nonce}@sonora.app"
    password = "HomeSection123"
    title = "首页板块测试谱 " + nonce[-6:]
    score_id = f"web_home_section_{nonce}"

    api = Client(API)
    status, body, _ = api.request("/api/auth/register", {"name": "首页测试", "email": email, "password": password})
    if status != 201:
        print("Could not register isolated homepage test account:", status, body)
        return 1

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, bypass_csp=True)
        page = ctx.new_page()
        page_errors: list[str] = []
        page.on("pageerror", lambda e: page_errors.append(str(e)))

        page.goto(BASE, wait_until="load")
        page.wait_for_selector(".hero-flipper")
        page.wait_for_timeout(500)

        nav = page.locator(".nav-inner").bounding_box()
        brand = page.locator(".brand-mark").bounding_box()
        nav_font = page.locator(".nav-link").first.evaluate("e => parseFloat(getComputedStyle(e).fontSize)")
        nav_avatar = page.locator(".site-nav .avatar").first.bounding_box()
        check(nav["height"] >= 80, "top navigation is slightly taller than the previous 74px")
        check(brand["width"] >= 34, "brand mark is slightly larger")
        check(nav_font >= 14, "nav link font is slightly larger")
        check(nav_avatar["width"] >= 41, "nav avatar is slightly larger")
        check(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),
              "enlarged navigation has no horizontal overflow at 1440")

        flip = page.evaluate("""() => {
          const el = document.querySelector('.hero-flipper');
          const cs = getComputedStyle(el);
          return {animationName: cs.animationName, transitionDuration: cs.transitionDuration,
                  resting: cs.transform};
        }""")
        check(flip["animationName"] == "none", "hero flip is wheel-triggered, not an automatic animation")
        check("0.95s" in flip["transitionDuration"], "hero flip uses a 0.95s wheel transition")
        page.evaluate("document.documentElement.style.scrollBehavior = 'auto'")
        page.mouse.move(30, 800)
        page.wait_for_timeout(1100)
        idle_again = page.locator(".hero-flipper").evaluate("e => getComputedStyle(e).transform")
        check(idle_again == flip["resting"], "hero card does not flip by itself while not hovered")
        page.wait_for_timeout(120)
        page.screenshot(path=str(OUT / "22-home-hero-front.png"))

        deck = page.locator(".hero-deck").bounding_box()
        cx, cy = deck["x"] + deck["width"] * 0.52, deck["y"] + deck["height"] * 0.5
        # Resting on the card no longer flips it: only wheel input does.
        page.mouse.move(cx, cy)
        page.wait_for_timeout(1100)
        check(not page.locator(".hero-deck").evaluate("e => e.classList.contains('is-flipped')"),
              "resting the pointer on the hero card no longer triggers a flip")
        check(page.locator(".hero-flipper").evaluate("e => getComputedStyle(e).transform") == flip["resting"],
              "hover alone leaves the wheel card on its front face")

        # Wheel outside the card scrolls the page and does not flip the card.
        page.mouse.move(30, 800)
        page.mouse.wheel(0, 180)
        page.wait_for_timeout(400)
        check(not page.locator(".hero-deck").evaluate("e => e.classList.contains('is-flipped')"),
              "wheel input outside the card does not flip it")
        check(page.evaluate("window.scrollY") > 0, "wheel outside the card still scrolls the page normally")
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(200)

        deck = page.locator(".hero-deck").bounding_box()
        cx, cy = deck["x"] + deck["width"] * 0.52, deck["y"] + deck["height"] * 0.5
        page.mouse.move(cx, cy)
        page.wait_for_timeout(300)
        before_scroll = page.evaluate("window.scrollY")
        # A sub-threshold wheel nudge is accumulated, not treated as a flip.
        page.mouse.wheel(0, 20)
        page.wait_for_timeout(420)
        check(not page.locator(".hero-deck").evaluate("e => e.classList.contains('is-flipped')"),
              "a small wheel nudge below the flip threshold does not flip the card")
        check(page.evaluate("window.scrollY") == before_scroll,
              "the sub-threshold wheel gesture is consumed instead of scrolling the page")

        # One wheel gesture while hovering the card flips it to the result face.
        page.mouse.wheel(0, 60)
        page.wait_for_timeout(1100)
        check(page.locator(".hero-deck").evaluate("e => e.classList.contains('is-flipped')"),
              "scrolling the wheel with the pointer on the card flips to the result face")
        check(page.evaluate("window.scrollY") == before_scroll,
              "the wheel gesture that flips the card does not scroll the page")
        page.wait_for_timeout(1100)
        flipped = page.locator(".hero-flipper").evaluate("e => getComputedStyle(e).transform")
        check(flipped != flip["resting"], "wheel flip still uses the 3D rotation to the result face")
        check(page.locator(".console-front").count() == 1 and page.locator(".console-back").count() == 1,
              "hero flip card has front and result faces still")
        check("一束声音" in page.locator(".console-back").inner_text(), "hero back face contains the result message")
        page.screenshot(path=str(OUT / "23-home-hero-back.png"))

        # After the flip, further wheel input in the same direction returns to normal page scrolling.
        before_scroll = page.evaluate("window.scrollY")
        page.mouse.wheel(0, 200)
        page.wait_for_timeout(350)
        check(page.evaluate("window.scrollY") > before_scroll,
              "once the back face is showing, the same wheel direction scrolls the page normally")
        check(page.locator(".hero-deck").evaluate("e => e.classList.contains('is-flipped')"),
              "normal page scrolling after the flip keeps the back face stable")
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(200)

        # Leaving the card keeps the chosen face; wheel up flips it back while hovering.
        page.mouse.move(30, 800)
        page.wait_for_timeout(700)
        check(page.locator(".hero-deck").evaluate("e => e.classList.contains('is-flipped')"),
              "moving the pointer off the card does not undo the wheel-selected face")
        deck = page.locator(".hero-deck").bounding_box()
        page.mouse.move(deck["x"] + deck["width"] * 0.52, deck["y"] + deck["height"] * 0.5)
        page.wait_for_timeout(250)
        page.mouse.wheel(0, -60)
        page.wait_for_timeout(1100)
        returned = page.locator(".hero-flipper").evaluate("e => getComputedStyle(e).transform")
        check(not page.locator(".hero-deck").evaluate("e => e.classList.contains('is-flipped')") and returned == flip["resting"],
              "scrolling the wheel up over a flipped card returns it to the front face")

        # Guest avatar menu exposes My Scores; the protected route sends to login and returns there.
        page.locator(".avatar-btn").first.click()
        page.wait_for_timeout(160)
        check(page.locator("#accountMenu a[href='#/my-scores']").count() == 1, "guest avatar menu exposes 我的谱子")
        check("登录后查看" in page.locator("#accountMenu a[href='#/my-scores']").inner_text(), "guest My Scores entry explains login is needed")
        page.locator("#accountMenu a[href='#/my-scores']").click()
        page.wait_for_function("document.body.dataset.route === '/login'", timeout=5000)
        check(page.url.endswith("#/login"), "guest opening My Scores is sent to login")
        page.fill("#authEmail", email)
        page.fill("#authPassword", password)
        page.locator("#authForm button[type=submit]").click()
        page.wait_for_function("document.body.dataset.route === '/my-scores'", timeout=6000)
        page.wait_for_selector(".my-scores-empty", timeout=4000)
        page.wait_for_timeout(350)
        clear_toasts(page)
        check("我的谱子" in page.title(), "My Scores page has its own title")
        check(page.locator(".my-scores-empty").count() == 1, "new account sees the My Scores empty state")
        check(page.locator(".my-scores-count strong").inner_text().strip() == "00", "empty My Scores counter is 00")
        check("Sonora 示例练习" not in page.locator(".my-scores-empty").inner_text() and
              page.locator(".my-scores-grid .project-card").count() == 0, "sample score is excluded from My Scores")
        check(page.locator(".site-nav .nav-link[href='#/library']").get_attribute("aria-current") == "location",
              "top nav marks 谱库 as the parent location on My Scores")
        page.screenshot(path=str(OUT / "30-home-my-scores-empty.png"), full_page=True)

        page.locator(".avatar-btn").first.click()
        page.wait_for_timeout(120)
        menu = page.locator("#accountMenu").inner_text()
        check("我的谱子" in menu and "0 张" in menu, "logged-in avatar menu shows My Scores with its count")
        page.keyboard.press("Escape")

        # Add a generated score on the server; a reload must sync it into My Scores.
        project = {
            "id": score_id, "title": title, "artist": "我的录音", "durationSec": 15.0,
            "noteCount": 95, "measureCount": 12, "bpm": 83.33, "key": "E minor",
            "badge": "本机转谱", "status": "ready", "createdAt": "2026-12-20",
            "sourceType": "upload", "ownerEmail": email,
            "link": "../dist/jobs/" + score_id + ".html", "midi": "../dist/jobs/" + score_id + ".mid",
            "buildId": "home-section-test",
        }
        status, saved, _ = api.request("/api/scores", project)
        check(status == 201 and saved["score"]["id"] == score_id, "test generated score saved to server account library")
        page.reload(wait_until="load")
        page.wait_for_function("(t) => [...document.querySelectorAll('.my-scores-grid .project-card h3')].some(e => e.textContent.includes(t))", arg=title, timeout=8000)
        page.wait_for_timeout(400)
        clear_toasts(page)
        check(page.locator(".my-scores-grid .project-card").filter(has_text=title).count() == 1,
              "generated score appears in My Scores after server sync")
        check(page.locator(".my-scores-count strong").inner_text().strip() == "01", "My Scores counter updates to 01")
        check(page.locator(".my-scores-grid .project-card").filter(has_text="Sonora 示例练习").count() == 0,
              "sample score remains excluded after adding a generated score")
        card = page.locator(".my-scores-grid .project-card").filter(has_text=title)
        check(card.locator(f"a[href='../dist/jobs/{score_id}.html']").count() == 1,
              "My Scores card links to the generated player")
        page.screenshot(path=str(OUT / "31-home-my-scores-with-score.png"), full_page=True)

        # UI delete on this new page removes both the card and the server score.
        card.locator("[data-action='delete-project']").click()
        page.wait_for_selector(".modal[role=dialog]", timeout=3000)
        check(title in page.locator(".modal").inner_text(), "My Scores delete confirmation names the generated score")
        page.locator(".modal [data-action='confirm-delete-project']").click()
        page.wait_for_selector(".my-scores-empty", timeout=5000)
        page.wait_for_timeout(300)
        check(page.locator(".my-scores-grid .project-card").count() == 0, "deleting from My Scores returns to the empty state")
        check(page.locator(".my-scores-count strong").inner_text().strip() == "00", "My Scores counter resets after delete")
        status, scores, _ = api.request("/api/scores")
        check(status == 200 and all(s.get("id") != score_id for s in scores.get("scores", [])),
              "My Scores UI delete removed the server row")
        check(page_errors == [], f"no uncaught JavaScript errors on desktop homepage ({len(page_errors)})")

        # Mobile 390px
        mobile_ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True,
                                          has_touch=True, bypass_csp=True)
        mobile = mobile_ctx.new_page()
        mobile.goto(BASE, wait_until="load")
        mobile.wait_for_selector(".hero-flipper")
        mobile.wait_for_timeout(350)
        check(mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),
              "mobile homepage has no horizontal overflow after enlarging nav / flip deck")
        check(mobile.locator(".nav-inner").bounding_box()["height"] >= 80, "mobile nav shares the slightly larger height")
        back_box = mobile.locator(".score-back").evaluate("e => ({scroll: e.scrollHeight, client: e.clientHeight})")
        check(back_box["client"] > 240, "hero back face keeps readable size on mobile")
        mobile.locator(".nav-toggle").click()
        mobile.locator(".avatar-btn").click()
        mobile.wait_for_timeout(120)
        check(mobile.locator("#accountMenu a[href='#/my-scores']").is_visible(), "mobile avatar menu keeps My Scores entry")
        mobile.locator("#accountMenu a[href='#/my-scores']").click()
        mobile.wait_for_function("document.body.dataset.route === '/login'", timeout=5000)
        mobile.fill("#authEmail", email)
        mobile.fill("#authPassword", password)
        mobile.locator("#authForm button[type=submit]").click()
        mobile.wait_for_function("document.body.dataset.route === '/my-scores'", timeout=6000)
        mobile.wait_for_selector(".my-scores-empty", timeout=4000)
        mobile.wait_for_timeout(300)
        clear_toasts(mobile)
        check(mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),
              "mobile My Scores has no horizontal overflow")
        mobile.screenshot(path=str(OUT / "29-home-mobile-my-scores.png"), full_page=True)
        mobile_ctx.close()

        # prefers-reduced-motion: wheel still changes the face, but without rotation.
        reduced_ctx = browser.new_context(viewport={"width": 1440, "height": 1000},
                                           bypass_csp=True, reduced_motion="reduce")
        reduced = reduced_ctx.new_page()
        reduced.goto(BASE, wait_until="load")
        reduced.wait_for_selector(".hero-flipper")
        reduced.wait_for_timeout(200)
        reduced_rest = reduced.locator(".hero-flipper").evaluate("e => getComputedStyle(e).transform")
        reduced_deck = reduced.locator(".hero-deck").bounding_box()
        reduced.mouse.move(reduced_deck["x"] + reduced_deck["width"] * 0.5,
                           reduced_deck["y"] + reduced_deck["height"] * 0.5)
        reduced.wait_for_timeout(800)
        check(not reduced.locator(".hero-deck").evaluate("e => e.classList.contains('is-flipped')"),
              "prefers-reduced-motion: hover alone does not flip the wheel card")
        reduced.mouse.wheel(0, 60)
        reduced.wait_for_function("document.querySelector('.hero-deck').classList.contains('is-flipped')", timeout=2500)
        reduced.wait_for_timeout(250)
        reduced_flipped = reduced.locator(".hero-flipper").evaluate("e => getComputedStyle(e).transform")
        check(reduced_flipped == reduced_rest, "prefers-reduced-motion suppresses the rotation while wheel still flips")
        check(reduced.locator(".console-front").evaluate("e => getComputedStyle(e).visibility") == "hidden" and
              reduced.locator(".console-back").evaluate("e => getComputedStyle(e).transform") != reduced_rest,
              "prefers-reduced-motion swaps instantly to the result face")
        reduced_ctx.close()

        ctx.close()
        browser.close()

    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    if failed:
        print("FAILED:", "; ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
