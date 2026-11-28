"""Persistência da plataforma (SQLite, WAL). Toda consulta de dados do usuário filtra por ``user_id``."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
import time
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, pw TEXT NOT NULL,
    plan TEXT NOT NULL DEFAULT 'free', created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS credentials (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, provider TEXT NOT NULL,
    label TEXT NOT NULL, secret BLOB NOT NULL, hint TEXT NOT NULL, base_url TEXT, status TEXT NOT NULL DEFAULT 'não testada',
    status_detail TEXT, models TEXT NOT NULL DEFAULT '[]', checked REAL, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_cred_user ON credentials(user_id);
CREATE TABLE IF NOT EXISTS prices (user_id INTEGER NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL,
    in_per_1m REAL NOT NULL, out_per_1m REAL NOT NULL, source TEXT NOT NULL, updated REAL NOT NULL,
    PRIMARY KEY (user_id, provider, model));
CREATE TABLE IF NOT EXISTS budgets (user_id INTEGER PRIMARY KEY, per_run REAL, daily REAL, monthly REAL,
    confirm_unknown_cost INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, mode TEXT NOT NULL, prompt TEXT NOT NULL,
    status TEXT NOT NULL, result TEXT, created REAL NOT NULL, finished REAL, cost_est REAL NOT NULL DEFAULT 0,
    cost_known INTEGER NOT NULL DEFAULT 1, tokens_in INTEGER NOT NULL DEFAULT 0, tokens_out INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS idx_runs_user ON runs(user_id, id);
CREATE TABLE IF NOT EXISTS calls (id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
    step TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL, status TEXT NOT NULL, error TEXT,
    latency REAL, tokens_in INTEGER, tokens_out INTEGER, cost_est REAL, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_calls_user ON calls(user_id, created);
CREATE TABLE IF NOT EXISTS teams (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, name TEXT NOT NULL,
    spec TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, user_id INTEGER, action TEXT NOT NULL, detail TEXT,
    created REAL NOT NULL);
"""
SESSION_TTL = 7 * 24 * 3600


def hash_password(pw: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${dk.hex()}"


def check_password(pw: str, stored: str) -> bool:
    try:
        _, salt, dk = stored.split("$")
        return hmac.compare_digest(hash_password(pw, bytes.fromhex(salt)).split("$")[2], dk)
    except ValueError:
        return False


class Store:
    def __init__(self, path: str):
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA foreign_keys=ON")
            self._db.executescript(SCHEMA)
        if path != ":memory:" and os.name == "posix":
            os.chmod(path, 0o600)

    def q(self, sql: str, args: tuple = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, args).fetchall()]

    def x(self, sql: str, args: tuple = ()) -> int:
        with self._lock:
            return self._db.execute(sql, args).lastrowid

    def audit(self, user_id: int | None, action: str, detail: dict | None = None) -> None:
        self.x("INSERT INTO audit(user_id, action, detail, created) VALUES (?,?,?,?)",
               (user_id, action, json.dumps(detail or {}, ensure_ascii=False), time.time()))

    # usuários e sessões
    def create_user(self, email: str, pw: str) -> int:
        try:
            return self.x("INSERT INTO users(email, pw, created) VALUES (?,?,?)", (email, hash_password(pw), time.time()))
        except sqlite3.IntegrityError:
            raise ValueError("e-mail já cadastrado") from None

    def authenticate(self, email: str, pw: str) -> int | None:
        rows = self.q("SELECT id, pw FROM users WHERE email = ?", (email,))
        if not rows:
            hash_password(pw)  # tempo semelhante com e sem usuário (não revela cadastro)
            return None
        return rows[0]["id"] if check_password(pw, rows[0]["pw"]) else None

    def new_session(self, user_id: int) -> str:
        tok = secrets.token_urlsafe(32)
        self.x("INSERT INTO sessions VALUES (?,?,?)", (hashlib.sha256(tok.encode()).hexdigest(), user_id,
                                                       time.time() + SESSION_TTL))
        return tok

    def session_user(self, tok: str | None) -> int | None:
        if not tok or len(tok) > 100:
            return None
        rows = self.q("SELECT user_id, expires FROM sessions WHERE token_hash = ?", (hashlib.sha256(tok.encode()).hexdigest(),))
        if not rows or rows[0]["expires"] < time.time():
            return None
        return rows[0]["user_id"]

    def end_session(self, tok: str) -> None:
        self.x("DELETE FROM sessions WHERE token_hash = ?", (hashlib.sha256(tok.encode()).hexdigest(),))

    def user(self, user_id: int) -> dict[str, Any]:
        return self.q("SELECT id, email, plan, created FROM users WHERE id = ?", (user_id,))[0]

    # orçamento e preços
    def budget(self, user_id: int) -> dict[str, Any]:
        r = self.q("SELECT per_run, daily, monthly, confirm_unknown_cost FROM budgets WHERE user_id = ?", (user_id,))
        return r[0] if r else {"per_run": None, "daily": None, "monthly": None, "confirm_unknown_cost": 1}

    def set_budget(self, user_id: int, per_run, daily, monthly, confirm_unknown: bool) -> None:
        self.x("INSERT INTO budgets VALUES (?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET per_run=excluded.per_run, "
               "daily=excluded.daily, monthly=excluded.monthly, confirm_unknown_cost=excluded.confirm_unknown_cost",
               (user_id, per_run, daily, monthly, int(confirm_unknown)))

    def spent_since(self, user_id: int, since: float) -> float:
        return self.q("SELECT COALESCE(SUM(cost_est), 0) AS s FROM calls WHERE user_id = ? AND created >= ?",
                      (user_id, since))[0]["s"]

    def price(self, user_id: int, provider: str, model: str) -> dict[str, Any] | None:
        r = self.q("SELECT in_per_1m, out_per_1m, source, updated FROM prices WHERE user_id=? AND provider=? AND model=?",
                   (user_id, provider, model))
        return r[0] if r else None
