# -*- coding: utf-8 -*-
"""SQLite account backend for Sonora.

Small, dependency-free, local-first auth:
- PBKDF2-HMAC-SHA256 password verification (310k iterations, random salt);
- opaque 256-bit session tokens stored ONLY as SHA-256 hashes;
- per-user score rows (completed scores sync);
- per-email login throttling in memory.

This module deliberately has no SMTP / OAuth / password-reset mail flow; those
need an external service or deployment decision and are documented as not done.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

PASSWORD_ITERATIONS = 310_000
SESSION_TTL_SECONDS = 30 * 24 * 3600
LOGIN_FAILURE_WINDOW = 300
LOGIN_FAILURE_LIMIT = 5
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
SCORE_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")
COLOR_PALETTES = [
    ("#61ead2", "#5c75ef"), ("#ffd166", "#ff8d74"), ("#b5a7ff", "#7168e8"),
    ("#84d7ff", "#5c8df0"), ("#ff9bc2", "#d768bf"), ("#c0f08a", "#28a98d"),
]


class AuthError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS)
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${_b64(salt)}${_b64(digest)}"


def _verify_password(password: str, encoded: str) -> bool:
    try:
        algo, iterations, salt_b64, digest_b64 = encoded.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                 _unb64(salt_b64), int(iterations))
        return hmac.compare_digest(dk, _unb64(digest_b64))
    except Exception:
        return False


def _iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _public_user(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"], "name": row["name"], "email": row["email"],
        "plan": row["plan"], "createdAt": row["created_at"],
        "colorA": row["color_a"], "colorB": row["color_b"],
        "accountType": "server",
    }


class AuthService:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self._failures: dict[str, list[float]] = {}
        self._dummy_hash = _hash_password("sonora-dummy-password-not-used")
        self._init_db()
        self._seed_demo_accounts()

    @contextmanager
    def _db(self):
        conn = sqlite3.connect(str(self.db_path), timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA busy_timeout=5000")
            yield conn
        finally:
            conn.close()

    def _init_db(self):
        with self.lock, self._db() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    plan TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    color_a TEXT NOT NULL,
                    color_b TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    created_at TEXT NOT NULL,
                    expires_at INTEGER NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    user_agent TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
                CREATE TABLE IF NOT EXISTS scores (
                    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    id TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, id)
                );
                CREATE INDEX IF NOT EXISTS idx_scores_user_time ON scores(user_id, created_at DESC);
                """
            )
            conn.commit()

    def _seed_demo_accounts(self):
        seeds = [
            ("u_lin", "林夏", "demo@sonora.app", "demo1234", "探索者", "2026-12-01T10:00:00Z", "#61ead2", "#5c75ef"),
            ("u_mira", "Mira", "mira@sonora.app", "mira1234", "夜曲收藏家", "2026-11-18T18:00:00Z", "#ffd166", "#ff8d74"),
        ]
        with self.lock, self._db() as conn:
            for uid, name, email, password, plan, created, ca, cb in seeds:
                row = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
                if row is None:
                    conn.execute(
                        "INSERT INTO users(id,name,email,password_hash,plan,created_at,color_a,color_b) VALUES(?,?,?,?,?,?,?,?)",
                        (uid, name, email.lower(), _hash_password(password), plan, created, ca, cb),
                    )
            conn.commit()

    def _cleanup_expired(self, conn):
        conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (int(time.time()),))

    def get_user(self, user_id: str) -> dict | None:
        with self._db() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return _public_user(row) if row else None

    def register(self, name: str, email: str, password: str) -> dict:
        name = (name or "").strip()
        email = (email or "").strip().lower()
        password = password or ""
        if len(name) < 2 or len(name) > 40:
            raise AuthError("名字需要 2–40 个字符。", 400)
        if not EMAIL_RE.match(email) or len(email) > 254:
            raise AuthError("邮箱格式不正确。", 400)
        if len(password) < 8 or len(password) > 128:
            raise AuthError("密码至少 8 位，最多 128 位。", 400)
        with self.lock, self._db() as conn:
            if conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone():
                raise AuthError("这个邮箱已经注册过，可以直接登录。", 409)
            count = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
            ca, cb = COLOR_PALETTES[count % len(COLOR_PALETTES)]
            uid = "u_" + secrets.token_hex(6)
            conn.execute(
                "INSERT INTO users(id,name,email,password_hash,plan,created_at,color_a,color_b) VALUES(?,?,?,?,?,?,?,?)",
                (uid, name, email, _hash_password(password), "探索者", _iso_now(), ca, cb),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
            return _public_user(row)

    def check_login_rate(self, email: str):
        now = time.time()
        with self.lock:
            recent = [t for t in self._failures.get(email, []) if now - t < LOGIN_FAILURE_WINDOW]
            self._failures[email] = recent
            if len(recent) >= LOGIN_FAILURE_LIMIT:
                raise AuthError("登录尝试次数过多，请约 5 分钟后再试。", 429)

    def _record_login_failure(self, email: str):
        with self.lock:
            self._failures.setdefault(email, []).append(time.time())

    def login(self, email: str, password: str, user_agent: str = "") -> tuple[dict, str]:
        email = (email or "").strip().lower()
        password = password or ""
        self.check_login_rate(email)
        with self._db() as conn:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if row is None:
            # Spend roughly the same hashing work for unknown emails.
            _verify_password(password, self._dummy_hash)
            self._record_login_failure(email)
            raise AuthError("邮箱或密码不正确。", 401)
        if not _verify_password(password, row["password_hash"]):
            self._record_login_failure(email)
            raise AuthError("邮箱或密码不正确。", 401)
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        with self.lock:
            self._failures.pop(email, None)
        with self.lock, self._db() as conn:
            self._cleanup_expired(conn)
            conn.execute(
                "INSERT INTO sessions(token_hash,user_id,created_at,expires_at,last_seen_at,user_agent) VALUES(?,?,?,?,?,?)",
                (_token_hash(token), row["id"], _iso_now(), now + SESSION_TTL_SECONDS, _iso_now(), user_agent[:240]),
            )
            conn.commit()
        return _public_user(row), token

    def get_session_user(self, token: str | None) -> dict | None:
        if not token:
            return None
        with self.lock, self._db() as conn:
            now = int(time.time())
            row = conn.execute(
                "SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires_at>?",
                (_token_hash(token), now),
            ).fetchone()
            if not row:
                # remove expired or invalid sessions lazily
                conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
                conn.commit()
                return None
            conn.execute("UPDATE sessions SET last_seen_at=? WHERE token_hash=?", (_iso_now(), _token_hash(token)))
            conn.commit()
            return _public_user(row)

    def logout(self, token: str | None) -> bool:
        if not token:
            return False
        with self.lock, self._db() as conn:
            cur = conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))
            conn.commit()
            return cur.rowcount > 0

    def list_scores(self, user: dict) -> list[dict]:
        with self._db() as conn:
            rows = conn.execute(
                "SELECT payload FROM scores WHERE user_id=? ORDER BY created_at DESC, id DESC", (user["id"],)
            ).fetchall()
        out = []
        for row in rows:
            try:
                item = json_loads(row["payload"])
                if isinstance(item, dict):
                    out.append(item)
            except Exception:
                continue
        return out

    def save_score(self, user: dict, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise AuthError("谱面数据必须是 JSON 对象。", 400)
        score_id = str(payload.get("id") or "")
        if not SCORE_ID_RE.match(score_id):
            raise AuthError("谱面 id 不合法。", 400)
        title = payload.get("title")
        if not isinstance(title, str) or not title.strip() or len(title) > 200:
            raise AuthError("谱面标题缺失或不合法。", 400)
        link = payload.get("link")
        if not isinstance(link, str) or not link or len(link) > 1000:
            raise AuthError("谱面链接缺失或不合法。", 400)
        for field in ("link", "midi"):
            value = payload.get(field)
            if value is None:
                continue
            if not isinstance(value, str) or len(value) > 1000 or any(ord(ch) < 32 for ch in value):
                raise AuthError("谱面文件链接不合法。", 400)
            try:
                scheme = urlsplit(value).scheme.lower()
            except Exception:
                raise AuthError("谱面文件链接不合法。", 400)
            if scheme not in ("", "http", "https"):
                raise AuthError("谱面文件链接只支持相对路径或 HTTP(S)。", 400)
        project = dict(payload)
        project["ownerEmail"] = user["email"]
        project["id"] = score_id
        project["title"] = title.strip()[:200]
        stored = json_dumps(project)
        now = _iso_now()
        with self.lock, self._db() as conn:
            existing = conn.execute("SELECT created_at FROM scores WHERE user_id=? AND id=?", (user["id"], score_id)).fetchone()
            created = existing["created_at"] if existing else now
            conn.execute(
                "INSERT INTO scores(user_id,id,payload,created_at,updated_at) VALUES(?,?,?,?,?) "
                "ON CONFLICT(user_id,id) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at",
                (user["id"], score_id, stored, created, now),
            )
            conn.commit()
        return project

    def delete_score(self, user: dict, score_id: str) -> bool:
        if not SCORE_ID_RE.match(score_id or ""):
            return False
        with self.lock, self._db() as conn:
            cur = conn.execute("DELETE FROM scores WHERE user_id=? AND id=?", (user["id"], score_id))
            conn.commit()
            return cur.rowcount > 0


# tiny wrappers so the file has one obvious JSON contract
def json_dumps(obj) -> str:
    import json
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def json_loads(text: str):
    import json
    return json.loads(text)
