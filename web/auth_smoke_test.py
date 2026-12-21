# -*- coding: utf-8 -*-
"""Direct API checks for the SQLite account backend.

Run against the app server (default http://127.0.0.1:8765):
    .venv\\Scripts\\python.exe web\\auth_smoke_test.py
Optional:
    --base http://127.0.0.1:8877 --db logs/web/test_smoke.sqlite3

All emails are generated per run, so the test can run against a long-lived DB.
The password-hash checks need the SQLite path; without --db they are skipped.
"""
from __future__ import annotations

import argparse
import http.cookiejar
import json
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
passed = 0
failed: list[str] = []


def check(condition: bool, label: str) -> None:
    global passed
    if condition:
        passed += 1
        print(f"[PASS] {label}")
    else:
        failed.append(label)
        print(f"[FAIL] {label}")


class Client:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def request(self, path: str, data=None, method: str | None = None, headers: dict | None = None):
        h = {"Accept": "application/json"}
        body = None
        if data is not None:
            body = json.dumps(data).encode("utf-8")
            h["Content-Type"] = "application/json"
        if headers:
            h.update(headers)
        req = urllib.request.Request(self.base + path, data=body, headers=h,
                                     method=method or ("POST" if data is not None else "GET"))
        try:
            with self.opener.open(req, timeout=15) as response:
                text = response.read().decode("utf-8")
                return response.status, (json.loads(text) if text else None), dict(response.headers)
        except urllib.error.HTTPError as exc:
            text = exc.read().decode("utf-8", "replace")
            try:
                parsed = json.loads(text)
            except Exception:
                parsed = {"text": text}
            return exc.code, parsed, dict(exc.headers)

    def cookie_value(self, name: str) -> str:
        for c in self.jar:
            if c.name == name:
                return c.value
        return ""


def score(score_id: str, title: str, email: str) -> dict:
    return {
        "id": score_id, "title": title, "artist": "Auth Test", "durationSec": 15.0,
        "noteCount": 95, "measureCount": 12, "bpm": 83.33, "key": "E minor",
        "badge": "本机转谱", "status": "ready", "createdAt": "2026-12-20",
        "sourceType": "upload", "ownerEmail": email,
        "link": "../dist/jobs/fake.html", "midi": "../dist/jobs/fake.mid", "buildId": "auth-test",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8765")
    parser.add_argument("--db", type=Path, default=None)
    args = parser.parse_args()
    base = args.base.rstrip("/")
    nonce = str(time.time_ns())
    email_a = f"auth-a-{nonce}@sonora.app"
    email_b = f"auth-b-{nonce}@sonora.app"
    email_c = f"auth-c-{nonce}@sonora.app"
    password = "AuthTestPassword123"

    anon = Client(base)
    status, _, _ = anon.request("/api/auth/me")
    check(status == 401, "anonymous /api/auth/me is 401")
    status, _, _ = anon.request("/api/scores")
    check(status == 401, "anonymous /api/scores is 401")
    status, _, _ = anon.request("/api/v1/jobs")
    check(status == 401, "anonymous /api/v1/jobs is 401 (jobs require login)")

    # register + cookie attributes
    a = Client(base)
    status, body, headers = a.request("/api/auth/register", {"name": "Auth A", "email": email_a, "password": password})
    check(status == 201 and body.get("ok") and body["user"]["email"] == email_a, "register returns 201 and user")
    set_cookie = headers.get("Set-Cookie", "")
    check("HttpOnly" in set_cookie, "session cookie has HttpOnly")
    check("SameSite=Lax" in set_cookie, "session cookie has SameSite=Lax")
    check("Path=/" in set_cookie, "session cookie path is /")
    check(a.cookie_value("sonora_session") != "", "cookie jar received sonora_session")
    status, body, _ = a.request("/api/auth/me")
    check(status == 200 and body["user"]["email"] == email_a and body["user"]["accountType"] == "server",
          "session cookie resolves to the server user via /me")

    b_dup = Client(base)
    status, body, _ = b_dup.request("/api/auth/register", {"name": "Duplicate", "email": email_a, "password": password})
    check(status == 409, "duplicate email registration is 409")
    status, _, _ = b_dup.request("/api/auth/login", {"email": email_a, "password": "wrong-password"})
    check(status == 401, "wrong password is rejected")
    check(b_dup.cookie_value("sonora_session") == "", "wrong password does not set a session cookie")

    # logout clears cookie; login issues a new one.
    status, _, _ = a.request("/api/auth/logout", method="POST")
    check(status == 200, "logout is 200")
    check(a.cookie_value("sonora_session") == "", "logout clears the browser session cookie")
    status, _, _ = a.request("/api/auth/me")
    check(status == 401, "old session no longer authenticates after logout")
    status, body, _ = a.request("/api/auth/login", {"email": email_a, "password": password})
    check(status == 200 and body["user"]["email"] == email_a, "login after logout works")
    check(a.cookie_value("sonora_session") != "", "login sets a new session cookie")

    # user A saves a score; B cannot see or delete it; B can save own.
    score_a = score("web_authtest_a_" + nonce, "Auth Test A", "someone-else@example.com")
    status, body, _ = a.request("/api/scores", score_a)
    check(status == 201 and body["score"]["ownerEmail"] == email_a, "saving a score forces the session owner email")
    status, body, _ = a.request("/api/scores")
    ids_a = {s["id"] for s in body.get("scores", [])}
    check(score_a["id"] in ids_a, "A sees its own server score")

    b = Client(base)
    status, body, _ = b.request("/api/auth/register", {"name": "Auth B", "email": email_b, "password": password})
    check(status == 201, "register B works")
    status, body, _ = b.request("/api/scores")
    ids_b = {s["id"] for s in body.get("scores", [])}
    check(score_a["id"] not in ids_b and ids_b == set(), "B cannot see A's score")
    status, _, _ = b.request("/api/scores/" + score_a["id"], method="DELETE")
    check(status == 404, "B cannot delete A's score")
    score_b = score("web_authtest_b_" + nonce, "Auth Test B", email_a)
    status, body, _ = b.request("/api/scores", score_b)
    check(status == 201 and body["score"]["ownerEmail"] == email_b, "B saves its own score with its real owner")
    status, body, _ = a.request("/api/scores")
    ids_a = {s["id"] for s in body.get("scores", [])}
    check(score_a["id"] in ids_a and score_b["id"] not in ids_a, "A's library stays isolated from B's score")
    status, _, _ = a.request("/api/scores/" + score_a["id"], method="DELETE")
    check(status == 200, "A can delete its own score")
    status, _, _ = b.request("/api/scores/" + score_b["id"], method="DELETE")
    check(status == 200, "B can delete its own score")

    # Cross-site write attempt with the same valid cookie is refused by Origin check.
    status, _, _ = a.request("/api/scores", score("web_authtest_x_" + nonce, "Evil", email_a),
                            headers={"Origin": "https://evil.example"})
    check(status == 403, "cross-origin write with a valid cookie is rejected")
    unsafe_score = score("web_authtest_js_" + nonce, "Unsafe Link", email_a)
    unsafe_score["link"] = "javascript:alert(1)"
    status, _, _ = a.request("/api/scores", unsafe_score)
    check(status == 400, "server rejects javascript: score links")

    # DB inspection: PBKDF2 hash only, hashed tokens only.
    if args.db:
        db = args.db if args.db.is_absolute() else ROOT / args.db
        with sqlite3.connect(str(db)) as con:
            row = con.execute("SELECT password_hash FROM users WHERE email=?", (email_a.lower(),)).fetchone()
            check(row is not None and row[0].startswith("pbkdf2_sha256$310000$"), "DB stores PBKDF2-SHA256 password hash, not plaintext")
            raw = b""
            try:
                raw = db.read_bytes()
            except OSError:
                pass
            check(password.encode() not in raw, "password plaintext is not present in the SQLite bytes")
            token_hash_row = con.execute(
                "SELECT token_hash FROM sessions s JOIN users u ON u.id=s.user_id WHERE u.email=? LIMIT 1",
                (email_a.lower(),)
            ).fetchone()
            token = a.cookie_value("sonora_session")
            check(token_hash_row is not None and token and token_hash_row[0] != token and len(token_hash_row[0]) == 64,
                  "DB stores a SHA-256 session token hash, not the raw cookie value")

    # Login throttling: use a disposable account so the real one isn't locked.
    c = Client(base)
    status, body, _ = c.request("/api/auth/register", {"name": "Auth C", "email": email_c, "password": password})
    check(status == 201, "register throttling-test account")
    c.request("/api/auth/logout", method="POST")
    statuses = []
    for _ in range(6):
        status, _, _ = c.request("/api/auth/login", {"email": email_c, "password": "wrong-password"})
        statuses.append(status)
    check(statuses[:5] == [401] * 5 and statuses[5] == 429, "repeated failed logins are throttled (429 after 5)")
    status, body, _ = c.request("/api/auth/login", {"email": email_c, "password": password})
    check(status == 429 and "次数过多" in body.get("error", ""), "throttle also blocks the correct password during the cooldown")

    print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {passed}/{passed + len(failed)} checks")
    if failed:
        print("FAILED:", "; ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
