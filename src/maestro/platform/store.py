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
from contextlib import contextmanager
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
CREATE TABLE IF NOT EXISTS ratings (user_id INTEGER NOT NULL, call_id INTEGER NOT NULL, score REAL NOT NULL, created REAL NOT NULL,
    PRIMARY KEY (user_id, call_id));
CREATE TABLE IF NOT EXISTS plans (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, prompt TEXT NOT NULL, plan TEXT NOT NULL,
    status TEXT NOT NULL, run_id INTEGER, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS workflows (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, name TEXT NOT NULL, spec TEXT NOT NULL,
    created REAL NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS wf_runs (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, workflow_id INTEGER NOT NULL, input TEXT NOT NULL,
    state TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS projects (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, name TEXT NOT NULL,
    retention_days INTEGER, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS memories (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, project_id INTEGER NOT NULL, text TEXT NOT NULL,
    source TEXT NOT NULL, run_id INTEGER, created REAL NOT NULL, expires REAL);
CREATE INDEX IF NOT EXISTS idx_mem ON memories(user_id, project_id);
CREATE TABLE IF NOT EXISTS model_prefs (user_id INTEGER NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL,
    tags TEXT NOT NULL DEFAULT '[]', excluded INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (user_id, provider, model));
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS azure_links (user_id INTEGER PRIMARY KEY, tenant TEXT NOT NULL, secret BLOB NOT NULL,
    created REAL NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS mave_projects (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, name TEXT NOT NULL,
    source TEXT NOT NULL, budget_usd REAL NOT NULL DEFAULT 0, allow_exec INTEGER NOT NULL DEFAULT 0,
    allow_fix INTEGER NOT NULL DEFAULT 0, allow_net INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS mave_secrets (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, project_id INTEGER,
    name TEXT NOT NULL, secret BLOB NOT NULL, created REAL NOT NULL, last_used REAL);
CREATE TABLE IF NOT EXISTS mave_runs (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, project_id INTEGER NOT NULL,
    objective TEXT NOT NULL, status TEXT NOT NULL, progress TEXT, report TEXT, created REAL NOT NULL, finished REAL);
CREATE TABLE IF NOT EXISTS mave_knowledge (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, project_id INTEGER NOT NULL,
    kind TEXT NOT NULL, signature TEXT NOT NULL, summary TEXT NOT NULL, evidence_run INTEGER, confidence TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ativo', seen INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL, updated REAL NOT NULL,
    UNIQUE(project_id, kind, signature));
CREATE TABLE IF NOT EXISTS macs_profiles (user_id INTEGER PRIMARY KEY, profile TEXT NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS macs_state (user_id INTEGER PRIMARY KEY, halted INTEGER NOT NULL DEFAULT 0, reason TEXT, since REAL);
CREATE TABLE IF NOT EXISTS macs_approvals (id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, tool TEXT NOT NULL, category TEXT NOT NULL,
    resource TEXT NOT NULL, args_hash TEXT NOT NULL, args TEXT NOT NULL, context TEXT NOT NULL, status TEXT NOT NULL,
    created REAL NOT NULL, expires REAL NOT NULL, decided REAL, used REAL);
CREATE TABLE IF NOT EXISTS macs_proposals (id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, text TEXT NOT NULL, changes TEXT NOT NULL,
    status TEXT NOT NULL, created REAL NOT NULL, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS macs_tasks (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, objective TEXT NOT NULL, steps TEXT NOT NULL,
    status TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL, cancel INTEGER NOT NULL DEFAULT 0, level INTEGER NOT NULL,
    plan_approval TEXT, report TEXT);
CREATE TABLE IF NOT EXISTS macs_audit (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL,
    created REAL NOT NULL, prev TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS trials (id INTEGER PRIMARY KEY, owner_id INTEGER NOT NULL, organization TEXT NOT NULL,
    minutes INTEGER NOT NULL, max_ops INTEGER NOT NULL, package TEXT NOT NULL, token_hash TEXT UNIQUE NOT NULL,
    status TEXT NOT NULL, created REAL NOT NULL, invite_expires REAL NOT NULL, redeemed REAL, ends REAL,
    ops_used INTEGER NOT NULL DEFAULT 0, demo_user INTEGER);
CREATE INDEX IF NOT EXISTS trials_owner ON trials(owner_id);
CREATE INDEX IF NOT EXISTS trials_demo ON trials(demo_user);
CREATE TABLE IF NOT EXISTS run_categories (run_id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, category TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS budget_reservations (token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, usd REAL NOT NULL, created REAL NOT NULL, owner TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS inflight_calls (id INTEGER PRIMARY KEY, run_id INTEGER, user_id INTEGER NOT NULL, step TEXT, provider TEXT NOT NULL, model TEXT NOT NULL, est_usd REAL, started REAL NOT NULL);
"""
SCHEMA_VERSION = 12
NANO = 10 ** 9  # 1 US$ = 1e9 nano-dólares; inteiro exato até ~US$ 9 milhões por linha (2^53 nano)
# conversão REAL -> nano: ROUND de x*1e9 recupera o valor decimal gravado (repr do float tem <=17 dígitos)
_TO_NANO = "CAST(ROUND({col} * 1000000000.0) AS INTEGER)"
MIGRATIONS = {
    # v11 -> v12: estado explícito do custo de cada chamada (confirmed | estimated | possibly_billed |
    # not_executed). Antes só havia cost_known 0/1, que não separava "estimado" de "talvez cobrado".
    12: ["ALTER TABLE calls ADD COLUMN cost_state TEXT",
         "UPDATE calls SET cost_state = CASE WHEN cost_known = 1 THEN 'confirmed' ELSE 'estimated' END"],
    # v10 -> v11 (N-23): valores monetários também em INTEIRO (nano-dólar). As somas do orçamento passam a ser
    # exatas (antes: soma de floats). As colunas REAL ficam por compatibilidade (relatórios, APIs, bancos antigos);
    # gatilhos mantêm o inteiro em TODO caminho de escrita, e os dados existentes são convertidos aqui.
    11: ["ALTER TABLE calls ADD COLUMN cost_nusd INTEGER",
         "ALTER TABLE budget_reservations ADD COLUMN nusd INTEGER",
         "UPDATE calls SET cost_nusd = " + _TO_NANO.format(col="cost_est") + " WHERE cost_est IS NOT NULL",
         "UPDATE budget_reservations SET nusd = " + _TO_NANO.format(col="usd"),
         "CREATE TRIGGER IF NOT EXISTS calls_nusd_ins AFTER INSERT ON calls BEGIN UPDATE calls SET cost_nusd = "
         + _TO_NANO.format(col="NEW.cost_est") + " WHERE id = NEW.id; END",
         "CREATE TRIGGER IF NOT EXISTS calls_nusd_upd AFTER UPDATE OF cost_est ON calls BEGIN UPDATE calls SET cost_nusd = "
         + _TO_NANO.format(col="NEW.cost_est") + " WHERE id = NEW.id; END",
         "CREATE TRIGGER IF NOT EXISTS resv_nusd_ins AFTER INSERT ON budget_reservations BEGIN UPDATE budget_reservations "
         "SET nusd = " + _TO_NANO.format(col="NEW.usd") + " WHERE token = NEW.token; END"],
    # v9 -> v10: reservas de orçamento no BANCO (valem entre processos que usam o mesmo arquivo; antes, em memória)
    10: ["CREATE TABLE IF NOT EXISTS budget_reservations (token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, usd REAL NOT NULL, created REAL NOT NULL, owner TEXT NOT NULL)"],
    # v8 -> v9: chamadas em andamento gravadas ANTES do envio; se o processo cair, viram registro de custo
    # desconhecido na próxima inicialização (o provedor pode ter cobrado)
    9: ["CREATE TABLE IF NOT EXISTS inflight_calls (id INTEGER PRIMARY KEY, run_id INTEGER, user_id INTEGER NOT NULL, step TEXT, provider TEXT NOT NULL, model TEXT NOT NULL, est_usd REAL, started REAL NOT NULL)"],
    # v7 -> v8: categoria declarada de cada execução (aprendizado do roteador adaptativo por categoria)
    8: ["CREATE TABLE IF NOT EXISTS run_categories (run_id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, "
        "category TEXT NOT NULL)"],
    # v6 -> v7: demonstrações gratuitas com tempo limitado (trials)
    7: [t.strip() for t in """CREATE TABLE IF NOT EXISTS trials (id INTEGER PRIMARY KEY, owner_id INTEGER NOT NULL, organization TEXT NOT NULL,
    minutes INTEGER NOT NULL, max_ops INTEGER NOT NULL, package TEXT NOT NULL, token_hash TEXT UNIQUE NOT NULL,
    status TEXT NOT NULL, created REAL NOT NULL, invite_expires REAL NOT NULL, redeemed REAL, ends REAL,
    ops_used INTEGER NOT NULL DEFAULT 0, demo_user INTEGER);
CREATE INDEX IF NOT EXISTS trials_owner ON trials(owner_id);
CREATE INDEX IF NOT EXISTS trials_demo ON trials(demo_user);
""".split(";") if t.strip()],
    # v5 -> v6: MACS (controle de autonomia): perfis, kill switch, aprovações, propostas, tarefas, auditoria encadeada
    6: [t.strip() for t in """CREATE TABLE IF NOT EXISTS macs_profiles (user_id INTEGER PRIMARY KEY, profile TEXT NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS macs_state (user_id INTEGER PRIMARY KEY, halted INTEGER NOT NULL DEFAULT 0, reason TEXT, since REAL);
CREATE TABLE IF NOT EXISTS macs_approvals (id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, tool TEXT NOT NULL, category TEXT NOT NULL,
    resource TEXT NOT NULL, args_hash TEXT NOT NULL, args TEXT NOT NULL, context TEXT NOT NULL, status TEXT NOT NULL,
    created REAL NOT NULL, expires REAL NOT NULL, decided REAL, used REAL);
CREATE TABLE IF NOT EXISTS macs_proposals (id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, text TEXT NOT NULL, changes TEXT NOT NULL,
    status TEXT NOT NULL, created REAL NOT NULL, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS macs_tasks (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, objective TEXT NOT NULL, steps TEXT NOT NULL,
    status TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL, cancel INTEGER NOT NULL DEFAULT 0, level INTEGER NOT NULL,
    plan_approval TEXT, report TEXT);
CREATE TABLE IF NOT EXISTS macs_audit (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL,
    created REAL NOT NULL, prev TEXT NOT NULL, hash TEXT NOT NULL);
""".split(";") if t.strip()],
    # v1 -> v2: 2FA, versão de senha (invalida sessões ao trocar), sessões com criação
    2: ["ALTER TABLE users ADD COLUMN totp_secret BLOB", "ALTER TABLE users ADD COLUMN totp_enabled INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE sessions ADD COLUMN created REAL NOT NULL DEFAULT 0",
        "ALTER TABLE calls ADD COLUMN attempts INTEGER NOT NULL DEFAULT 1",
        "ALTER TABLE calls ADD COLUMN cost_known INTEGER NOT NULL DEFAULT 1"],
    # v2 -> v3: vínculo com a conta Microsoft (token de renovação CIFRADO pelo cofre) para descoberta Azure
    3: ["CREATE TABLE IF NOT EXISTS azure_links (user_id INTEGER PRIMARY KEY, tenant TEXT NOT NULL, secret BLOB NOT NULL, "
        "created REAL NOT NULL, updated REAL NOT NULL)"],
    # v4 -> v5: MAVE 2.0 — memória técnica (por projeto), permissões instalar/limite de correção
    5: ["""CREATE TABLE IF NOT EXISTS mave_knowledge (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, project_id INTEGER NOT NULL,
    kind TEXT NOT NULL, signature TEXT NOT NULL, summary TEXT NOT NULL, evidence_run INTEGER, confidence TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ativo', seen INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL, updated REAL NOT NULL,
    UNIQUE(project_id, kind, signature))""", "ALTER TABLE mave_projects ADD COLUMN allow_install INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE mave_projects ADD COLUMN max_fix_files INTEGER NOT NULL DEFAULT 20"],
    # v3 -> v4: MAVE (validação autônoma): projetos, credenciais por projeto (cifradas) e execuções
    4: [t.strip() for t in """CREATE TABLE IF NOT EXISTS mave_projects (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, name TEXT NOT NULL,
    source TEXT NOT NULL, budget_usd REAL NOT NULL DEFAULT 0, allow_exec INTEGER NOT NULL DEFAULT 0,
    allow_fix INTEGER NOT NULL DEFAULT 0, allow_net INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS mave_secrets (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, project_id INTEGER,
    name TEXT NOT NULL, secret BLOB NOT NULL, created REAL NOT NULL, last_used REAL);
CREATE TABLE IF NOT EXISTS mave_runs (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, project_id INTEGER NOT NULL,
    objective TEXT NOT NULL, status TEXT NOT NULL, progress TEXT, report TEXT, created REAL NOT NULL, finished REAL);""".split(";") if t.strip()],
}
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
        self._tx_depth = 0
        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA foreign_keys=ON")
            self._db.executescript(SCHEMA)
            self._migrate()
        if path != ":memory:" and os.name == "posix":
            os.chmod(path, 0o600)

    def _migrate(self) -> None:
        row = self._db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()
        cur = int(row[0]) if row else 1
        for v in range(cur + 1, SCHEMA_VERSION + 1):
            self._db.execute("BEGIN")
            try:
                for stmt in MIGRATIONS[v]:
                    try:
                        self._db.execute(stmt)
                    except sqlite3.OperationalError as exc:
                        if "duplicate column" not in str(exc):
                            raise
                self._db.execute("INSERT INTO meta VALUES ('schema', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                                 (str(v),))
                self._db.execute("COMMIT")
            except Exception:
                self._db.execute("ROLLBACK")
                raise

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def backup(self, dest: str) -> None:
        with self._lock:
            d = sqlite3.connect(dest)
            try:
                self._db.backup(d)
            finally:
                d.close()

    @contextmanager
    def tx(self):
        """Transação atômica (BEGIN IMMEDIATE … COMMIT). Reentrante: a interna junta-se à externa.

        Se o processo morrer antes do COMMIT, o SQLite descarta tudo na próxima abertura — protege contra
        interrupção, não só contra exceção."""
        with self._lock:
            if self._tx_depth:
                self._tx_depth += 1
                try:
                    yield
                finally:
                    self._tx_depth -= 1
                return
            self._db.execute("BEGIN IMMEDIATE")
            self._tx_depth = 1
            try:
                yield
            except BaseException:
                self._tx_depth = 0
                self._db.execute("ROLLBACK")
                raise
            self._tx_depth = 0
            try:
                self._db.execute("COMMIT")
            except BaseException:
                # COMMIT recusado (banco ocupado além do tempo, disco cheio, E/S): sem ROLLBACK a transação ficaria
                # ABERTA e todo tx() seguinte falharia ("transaction within a transaction") — e as escritas, inclusive
                # reservas de orçamento, poderiam ser confirmadas mais tarde por engano
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                raise

    def q(self, sql: str, args: tuple = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, args).fetchall()]

    def xc(self, sql: str, args: tuple = ()) -> int:
        """Executa e devolve o número de linhas afetadas (para trocas de estado atômicas)."""
        with self._lock:
            return self._db.execute(sql, args).rowcount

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
        now = time.time()
        self.x("DELETE FROM sessions WHERE expires < ?", (now,))  # limpeza: a tabela não cresce sem limite
        old = self.q("SELECT token_hash FROM sessions WHERE user_id=? ORDER BY created DESC LIMIT -1 OFFSET 19", (user_id,))
        for r in old:  # no máximo 20 sessões ativas por conta
            self.x("DELETE FROM sessions WHERE token_hash=?", (r["token_hash"],))
        self.x("INSERT INTO sessions(token_hash, user_id, expires, created) VALUES (?,?,?,?)",
               (hashlib.sha256(tok.encode()).hexdigest(), user_id, now + SESSION_TTL, now))
        return tok

    def end_all_sessions(self, user_id: int) -> None:
        self.x("DELETE FROM sessions WHERE user_id=?", (user_id,))

    def set_password(self, user_id: int, pw: str) -> None:
        self.x("UPDATE users SET pw=? WHERE id=?", (hash_password(pw), user_id))
        self.end_all_sessions(user_id)  # troca de senha derruba todas as sessões

    def delete_user(self, user_id: int) -> None:
        with self.tx():  # tudo ou nada: queda no meio não deixa conta meio apagada
            for t in ("sessions", "credentials", "prices", "budgets", "runs", "calls", "teams", "ratings", "plans",
                      "workflows", "wf_runs", "projects", "memories", "model_prefs", "azure_links", "mave_projects",
                      "mave_secrets", "mave_runs", "mave_knowledge", "macs_profiles", "macs_state", "macs_approvals",
                      "macs_proposals", "macs_tasks", "macs_audit", "run_categories", "inflight_calls", "budget_reservations"):
                self._db.execute(f"DELETE FROM {t} WHERE user_id=?", (user_id,))  # noqa: S608 (nomes fixos)
            for r in self._db.execute("SELECT demo_user FROM trials WHERE owner_id=? AND demo_user IS NOT NULL",
                                      (user_id,)).fetchall():
                self._db.execute("DELETE FROM sessions WHERE user_id=?", (r[0],))
                self._db.execute("DELETE FROM projects WHERE user_id=?", (r[0],))
                self._db.execute("DELETE FROM memories WHERE user_id=?", (r[0],))
                self._db.execute("DELETE FROM users WHERE id=?", (r[0],))
            self._db.execute("DELETE FROM trials WHERE owner_id=?", (user_id,))
            self._db.execute("UPDATE trials SET demo_user=NULL WHERE demo_user=?", (user_id,))
            self._db.execute("DELETE FROM users WHERE id=?", (user_id,))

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
        return self.q("SELECT id, email, plan, created, totp_enabled FROM users WHERE id = ?", (user_id,))[0]

    # orçamento e preços
    def budget(self, user_id: int) -> dict[str, Any]:
        r = self.q("SELECT per_run, daily, monthly, confirm_unknown_cost FROM budgets WHERE user_id = ?", (user_id,))
        return r[0] if r else {"per_run": None, "daily": None, "monthly": None, "confirm_unknown_cost": 1}

    def set_budget(self, user_id: int, per_run, daily, monthly, confirm_unknown: bool) -> None:
        self.x("INSERT INTO budgets VALUES (?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET per_run=excluded.per_run, "
               "daily=excluded.daily, monthly=excluded.monthly, confirm_unknown_cost=excluded.confirm_unknown_cost",
               (user_id, per_run, daily, monthly, int(confirm_unknown)))

    def unknown_cost_calls_since(self, user_id: int, since: float) -> int:
        return self.q("SELECT COUNT(*) AS n FROM calls WHERE user_id=? AND created>=? AND status='ok' AND cost_known=0",
                      (user_id, since))[0]["n"]

    def spent_nusd_since(self, since: float, user_id: int | None = None) -> int:
        """Gasto em nano-dólares (inteiro, soma EXATA). ``user_id=None``: todos os usuários (teto global)."""
        q = "SELECT COALESCE(SUM(cost_nusd), 0) AS s FROM calls WHERE created >= ?"
        return int(self.q(q + (" AND user_id = ?" if user_id is not None else ""),
                          (since,) + ((user_id,) if user_id is not None else ()))[0]["s"])

    def reserved_nusd(self, user_id: int | None = None) -> int:
        q = "SELECT COALESCE(SUM(nusd), 0) AS s FROM budget_reservations"
        return int(self.q(q + (" WHERE user_id = ?" if user_id is not None else ""),
                          (user_id,) if user_id is not None else ())[0]["s"])

    def spent_since(self, user_id: int, since: float) -> float:
        return self.spent_nusd_since(since, user_id) / NANO

    def spent_since_all(self, since: float) -> float:
        """Gasto estimado de TODOS os usuários (teto global do operador)."""
        return self.spent_nusd_since(since) / NANO

    def price(self, user_id: int, provider: str, model: str) -> dict[str, Any] | None:
        r = self.q("SELECT in_per_1m, out_per_1m, source, updated FROM prices WHERE user_id=? AND provider=? AND model=?",
                   (user_id, provider, model))
        return r[0] if r else None
