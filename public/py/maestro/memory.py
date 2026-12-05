"""Memória persistente de experiências, eventos e versões de política.

* **Episódios**: cada tentativa (tarefa, especialista, qualidade, custo,
  latência, erro, scores da decisão). Cada linha carrega o hash da anterior
  (cadeia SHA-256 por namespace): adulterações são detectáveis por
  ``verify_chain``.
* **Eventos**: circuito aberto, mudança de regime, expurgos.
* **Snapshots**: estado versionado do roteador, com validação explícita e
  rollback; toda ação sobre políticas vai para ``policy_audit``.
* **Namespaces** isolam contextos (ex.: aplicações distintas no mesmo banco).
* **Migrações**: ``PRAGMA user_version`` versiona o schema; bancos v1
  (Maestro 0.1) são migrados automaticamente.
* **Concorrência**: uma conexão protegida por ``RLock``; WAL em arquivos.

Armazenar não é aprender. O aprendizado está no roteador; a memória permite
reaquecê-lo (``replay_into``), auditá-lo e revertê-lo.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from dataclasses import dataclass
from typing import Any

from .routing import Router

SCHEMA_VERSION = 3

_V1 = """
CREATE TABLE IF NOT EXISTS episodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    run_id TEXT,
    task_id TEXT NOT NULL,
    category TEXT NOT NULL,
    specialist TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    success INTEGER,
    quality REAL,
    cost REAL NOT NULL,
    latency REAL NOT NULL,
    error TEXT,
    scores TEXT
);
CREATE INDEX IF NOT EXISTS idx_episodes_cat ON episodes(category, specialist);
CREATE TABLE IF NOT EXISTS snapshots (
    version INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    router TEXT NOT NULL,
    state TEXT NOT NULL,
    note TEXT,
    validated INTEGER NOT NULL DEFAULT 0
);
"""

_V2 = """
ALTER TABLE episodes ADD COLUMN namespace TEXT NOT NULL DEFAULT 'default';
ALTER TABLE episodes ADD COLUMN prev_hash TEXT;
ALTER TABLE episodes ADD COLUMN hash TEXT;
ALTER TABLE snapshots ADD COLUMN namespace TEXT NOT NULL DEFAULT 'default';
CREATE INDEX IF NOT EXISTS idx_episodes_ns ON episodes(namespace, id);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    namespace TEXT NOT NULL,
    type TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS policy_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    namespace TEXT NOT NULL,
    action TEXT NOT NULL,
    version INTEGER,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

# v3: retenção por volume. Episódios compactados viram agregados por (categoria, especialista) — o conhecimento
# estatístico sobrevive à remoção das linhas; índice para podar eventos antigos.
_V3 = """
CREATE TABLE IF NOT EXISTS episode_summary (
    namespace TEXT NOT NULL,
    category TEXT NOT NULL,
    specialist TEXT NOT NULL,
    n INTEGER NOT NULL,
    n_quality INTEGER NOT NULL,
    sum_quality REAL NOT NULL,
    sum_cost REAL NOT NULL,
    sum_latency REAL NOT NULL,
    errors INTEGER NOT NULL,
    first_ts REAL NOT NULL,
    last_ts REAL NOT NULL,
    PRIMARY KEY (namespace, category, specialist)
);
CREATE INDEX IF NOT EXISTS idx_events_ns ON events(namespace, id);
"""

GENESIS = "0" * 64


class CorruptDatabase(RuntimeError):
    """O arquivo não é um banco SQLite válido ou está danificado.

    Recuperação: restaure a partir de uma cópia feita com ``ExperienceStore.backup``.
    O Maestro nunca sobrescreve um arquivo corrompido automaticamente.
    """


@dataclass
class Episode:
    task_id: str
    category: str
    specialist: str
    attempt: int
    success: bool | None
    quality: float | None
    cost: float
    latency: float
    error: str | None
    scores: dict[str, float]
    run_id: str | None = None
    id: int | None = None
    ts: float | None = None


def _f(x):
    return None if x is None else float(x)


def _row_digest(prev: str, ns: str, ts: float, run_id, task_id, category, specialist, attempt, success, quality,
                cost, latency, error, scores: str) -> str:
    # Tipos normalizados como o SQLite os armazena (colunas REAL devolvem float mesmo
    # quando se grava int). Sem isso, gravar cost=1 gerava falso alarme de adulteração.
    payload = json.dumps([ns, _f(ts), run_id, task_id, category, specialist, int(attempt),
                          None if success is None else int(success), _f(quality), _f(cost), _f(latency),
                          error, scores], ensure_ascii=False, allow_nan=True)
    return hashlib.sha256((prev + payload).encode()).hexdigest()


class ExperienceStore:
    """Armazenamento SQLite de episódios, eventos e snapshots de política."""

    def __init__(self, path: str = ":memory:", namespace: str = "default", retention_seconds: float | None = None,
                 clock=time.time, durable: bool = False, max_episodes: int | None = None,
                 max_events: int | None = None, compact_slack: float = 0.1):
        if not namespace or len(namespace) > 128:
            raise ValueError("namespace inválido")
        self.path = path
        self.namespace = namespace
        self.retention_seconds = retention_seconds
        self.clock = clock
        for name, v in (("max_episodes", max_episodes), ("max_events", max_events)):
            if v is not None and (not isinstance(v, int) or isinstance(v, bool) or v < 1):
                raise ValueError(f"{name} deve ser inteiro >= 1")
        if not 0.0 <= compact_slack <= 1.0:
            raise ValueError("compact_slack em [0, 1]")
        # None = sem limite (compatível). Com limite, ao passar de max*(1+slack) compacta de volta a max:
        # o custo da compactação é amortizado (não roda a cada inserção).
        self.max_episodes = max_episodes
        self.max_events = max_events
        self.compact_slack = compact_slack
        self._n_eps: int | None = None
        self._n_evs: int | None = None
        self._lock = threading.RLock()
        self._db = None  # type: ignore[assignment]
        for attempt in range(20):
            try:
                self._open(path, durable)
                return
            except sqlite3.OperationalError as exc:
                # Vários PROCESSOS abrindo um banco novo juntos: "database is locked" na troca para WAL é transitório,
                # não corrupção (antes virava CorruptDatabase falso). Espera e tenta de novo.
                if "locked" not in str(exc) or attempt == 19:
                    raise CorruptDatabase(f"{path}: banco ilegível ({exc}); restaure de um backup") from None
                time.sleep(0.05 * (attempt + 1))

    def _open(self, path: str, durable: bool) -> None:
        try:
            self._db = sqlite3.connect(path, check_same_thread=False, timeout=5.0)
            self._db.execute("PRAGMA busy_timeout = 5000")
            if path != ":memory:":
                self._db.execute("PRAGMA journal_mode = WAL")
                # WAL + NORMAL: sobrevive a queda do PROCESSO sem perda; numa queda de energia/SO
                # as últimas transações podem ser perdidas (nunca corrompidas). Use durable=True para FULL.
                self._db.execute(f"PRAGMA synchronous = {'FULL' if durable else 'NORMAL'}")
            self._migrate()
        except sqlite3.DatabaseError as exc:
            if self._db is not None:
                self._db.close()
                self._db = None  # type: ignore[assignment]
            if isinstance(exc, sqlite3.OperationalError) and "locked" in str(exc):
                raise
            raise CorruptDatabase(f"{path}: banco ilegível ({exc}); restaure de um backup") from None

    # -- schema --------------------------------------------------------------
    def _migrate(self) -> None:
        """Migra o esquema. Vários PROCESSOS abrindo um banco novo ao mesmo tempo: quem perder a corrida recebe
        "duplicate column"/"already exists" — antes isso virava ``CorruptDatabase`` falso; agora relê a versão
        (o outro processo já migrou, de forma atômica) e segue."""
        for attempt in range(20):
            try:
                return self._migrate_once()
            except sqlite3.OperationalError as exc:
                msg = str(exc)
                if "duplicate column" not in msg and "already exists" not in msg and "locked" not in msg:
                    raise
                if self._db.in_transaction:
                    self._db.rollback()
                time.sleep(0.01 * (attempt + 1))
        return self._migrate_once()

    def _migrate_once(self) -> None:
        with self._lock:
            version = self._db.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise RuntimeError(f"banco com schema {version} mais novo que o suportado ({SCHEMA_VERSION})")
            if version < 1:
                # Bancos do Maestro 0.1 têm as tabelas mas user_version = 0.
                self._db.executescript(_V1)
                version = 1
            if version < 2:
                self._db.executescript("BEGIN;" + _V2 + "PRAGMA user_version = 2; COMMIT;")
                self._rehash_all()
            if version < 3:
                self._db.executescript("BEGIN;" + _V3 + "PRAGMA user_version = 3; COMMIT;")
            self._db.commit()

    @property
    def schema_version(self) -> int:
        return self._db.execute("PRAGMA user_version").fetchone()[0]

    def _rehash_all(self) -> None:
        """Constrói a cadeia de hash para linhas antigas (migração v1→v2)."""
        rows = self._db.execute(
            "SELECT id, namespace, ts, run_id, task_id, category, specialist, attempt, success, quality, cost, latency,"
            " error, scores FROM episodes ORDER BY id").fetchall()
        last: dict[str, str] = {}
        for r in rows:
            prev = last.get(r[1], GENESIS)
            h = _row_digest(prev, *r[1:])
            self._db.execute("UPDATE episodes SET prev_hash = ?, hash = ? WHERE id = ?", (prev, h, r[0]))
            last[r[1]] = h
        self._db.commit()

    def _last_hash(self) -> str:
        row = self._db.execute("SELECT hash FROM episodes WHERE namespace = ? ORDER BY id DESC LIMIT 1",
                               (self.namespace,)).fetchone()
        if row:
            return row[0]
        anchor = self._db.execute("SELECT value FROM meta WHERE key = ?", (f"anchor:{self.namespace}",)).fetchone()
        return anchor[0] if anchor else GENESIS

    # -- episódios -----------------------------------------------------------
    def record(self, ep: Episode) -> int:
        with self._lock:
            ts = self.clock()
            success = None if ep.success is None else int(ep.success)
            scores = json.dumps(ep.scores, sort_keys=True)
            # Ler o último hash e inserir na MESMA transação de escrita (BEGIN IMMEDIATE): antes a leitura ficava
            # fora do bloqueio e dois PROCESSOS gravando no mesmo arquivo liam o mesmo "prev" — a cadeia bifurcava
            # e verify_chain() acusava adulteração sem ter havido nenhuma.
            if self._db.in_transaction:
                self._db.commit()
            self._db.execute("BEGIN IMMEDIATE")
            try:
                prev = self._last_hash()
                h = _row_digest(prev, self.namespace, ts, ep.run_id, ep.task_id, ep.category, ep.specialist,
                                ep.attempt, success, ep.quality, ep.cost, ep.latency, ep.error, scores)
                cur = self._db.execute(
                    "INSERT INTO episodes (ts, run_id, task_id, category, specialist, attempt, success, quality, cost,"
                    " latency, error, scores, namespace, prev_hash, hash)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (ts, ep.run_id, ep.task_id, ep.category, ep.specialist, ep.attempt, success, ep.quality, ep.cost,
                     ep.latency, ep.error, scores, self.namespace, prev, h))
                self._db.commit()
            except BaseException:
                self._db.rollback()
                raise
            rid = int(cur.lastrowid)
            if self.max_episodes is not None:
                if self._n_eps is None:
                    self._n_eps = self._db.execute("SELECT COUNT(*) FROM episodes WHERE namespace = ?",
                                                   (self.namespace,)).fetchone()[0]
                else:
                    self._n_eps += 1
                if self._n_eps > self.max_episodes * (1.0 + self.compact_slack):
                    self.compact()
            return rid

    # -- retenção por volume -------------------------------------------------
    def compact(self, keep: int | None = None) -> int:
        """Mantém só os ``keep`` (padrão ``max_episodes``) episódios mais recentes do namespace. Os removidos são
        AGREGADOS em ``episode_summary`` (contagem, somas de qualidade/custo/latência, erros) numa única transação:
        uma queda no meio não perde nem duplica nada. A cadeia de hash continua verificável (âncora)."""
        keep = self.max_episodes if keep is None else keep
        if keep is None or keep < 0:
            raise ValueError("keep exige max_episodes ou valor >= 0")
        with self._lock:
            row = self._db.execute("SELECT id FROM episodes WHERE namespace = ? ORDER BY id DESC LIMIT 1 OFFSET ?",
                                   (self.namespace, keep)).fetchone() if keep > 0 else \
                self._db.execute("SELECT MAX(id) FROM episodes WHERE namespace = ?", (self.namespace,)).fetchone()
            if row is None or row[0] is None:
                self._n_eps = None
                return 0
            cut = row[0]  # remove id <= cut
            try:
                self._db.execute("BEGIN IMMEDIATE")
                self._db.execute(
                    "INSERT INTO episode_summary (namespace, category, specialist, n, n_quality, sum_quality, sum_cost,"
                    " sum_latency, errors, first_ts, last_ts)"
                    " SELECT namespace, category, specialist, COUNT(*), COUNT(quality), COALESCE(SUM(quality), 0),"
                    " COALESCE(SUM(cost), 0), COALESCE(SUM(latency), 0),"
                    " SUM(CASE WHEN error IS NOT NULL THEN 1 ELSE 0 END), MIN(ts), MAX(ts)"
                    " FROM episodes WHERE namespace = ? AND id <= ? GROUP BY category, specialist"
                    " ON CONFLICT(namespace, category, specialist) DO UPDATE SET n = n + excluded.n,"
                    " n_quality = n_quality + excluded.n_quality, sum_quality = sum_quality + excluded.sum_quality,"
                    " sum_cost = sum_cost + excluded.sum_cost, sum_latency = sum_latency + excluded.sum_latency,"
                    " errors = errors + excluded.errors, first_ts = MIN(first_ts, excluded.first_ts),"
                    " last_ts = MAX(last_ts, excluded.last_ts)", (self.namespace, cut))
                nxt = self._db.execute("SELECT prev_hash FROM episodes WHERE namespace = ? AND id > ? ORDER BY id"
                                       " LIMIT 1", (self.namespace, cut)).fetchone()
                anchor = nxt[0] if nxt else self._last_hash()
                cur = self._db.execute("DELETE FROM episodes WHERE namespace = ? AND id <= ?", (self.namespace, cut))
                self._db.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                                 (f"anchor:{self.namespace}", anchor))
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._n_eps = None
            removed = cur.rowcount
        self.record_event("compact", {"removed": removed, "kept": keep})
        return removed

    def summaries(self) -> list[dict[str, Any]]:
        """Agregados dos episódios já compactados."""
        with self._lock:
            rows = self._db.execute(
                "SELECT category, specialist, n, n_quality, sum_quality, sum_cost, sum_latency, errors, first_ts,"
                " last_ts FROM episode_summary WHERE namespace = ? ORDER BY category, specialist",
                (self.namespace,)).fetchall()
        return [{"category": c, "specialist": s, "n": n, "n_quality": nq, "sum_quality": sq, "sum_cost": sc,
                 "sum_latency": sl, "errors": e, "first_ts": f, "last_ts": la}
                for c, s, n, nq, sq, sc, sl, e, f, la in rows]

    def size(self) -> dict[str, int]:
        """Linhas atuais por tabela no namespace (para observabilidade e limites)."""
        with self._lock:
            ep = self._db.execute("SELECT COUNT(*) FROM episodes WHERE namespace = ?", (self.namespace,)).fetchone()[0]
            ev = self._db.execute("SELECT COUNT(*) FROM events WHERE namespace = ?", (self.namespace,)).fetchone()[0]
            sm = self._db.execute("SELECT COUNT(*) FROM episode_summary WHERE namespace = ?",
                                  (self.namespace,)).fetchone()[0]
        return {"episodes": ep, "events": ev, "summaries": sm}

    def episodes(self, category: str | None = None, specialist: str | None = None, limit: int | None = None) -> list[Episode]:
        q = ("SELECT id, ts, run_id, task_id, category, specialist, attempt, success, quality, cost, latency, error,"
             " scores FROM episodes WHERE namespace = ?")
        args: list[Any] = [self.namespace]
        if category is not None:
            q += " AND category = ?"
            args.append(category)
        if specialist is not None:
            q += " AND specialist = ?"
            args.append(specialist)
        q += " ORDER BY id"
        if limit is not None:
            q += " LIMIT ?"
            args.append(int(limit))
        with self._lock:
            rows = self._db.execute(q, args).fetchall()
        return [Episode(tid, cat, spec, att, None if succ is None else bool(succ), qual, cost, lat, err,
                        json.loads(scores or "{}"), run_id, rid, ts)
                for rid, ts, run_id, tid, cat, spec, att, succ, qual, cost, lat, err, scores in rows]

    def stats(self) -> list[dict[str, Any]]:
        """Memória de desempenho por (categoria, especialista) — episódios avaliados."""
        with self._lock:
            rows = self._db.execute(
                "SELECT category, specialist, COUNT(*), AVG(quality), AVG(cost), AVG(latency),"
                " SUM(CASE WHEN error IS NOT NULL THEN 1 ELSE 0 END)"
                " FROM episodes WHERE quality IS NOT NULL AND namespace = ?"
                " GROUP BY category, specialist ORDER BY category, specialist", (self.namespace,)).fetchall()
        out = {(c, s): {"category": c, "specialist": s, "n": n, "mean_quality": q, "mean_cost": co, "mean_latency": la,
                        "errors": e} for c, s, n, q, co, la, e in rows}
        for sm in self.summaries():  # agregados compactados entram na média ponderada
            if not sm["n_quality"]:
                continue
            k, nq = (sm["category"], sm["specialist"]), sm["n_quality"]
            cur = out.get(k)
            if cur is None:
                out[k] = {"category": k[0], "specialist": k[1], "n": nq, "mean_quality": sm["sum_quality"] / nq,
                          "mean_cost": sm["sum_cost"] / sm["n"], "mean_latency": sm["sum_latency"] / sm["n"],
                          "errors": sm["errors"]}
            else:
                n0 = cur["n"]
                tot = n0 + nq
                cur["mean_quality"] = (cur["mean_quality"] * n0 + sm["sum_quality"]) / tot
                cur["mean_cost"] = (cur["mean_cost"] * n0 + sm["sum_cost"] * nq / sm["n"]) / tot
                cur["mean_latency"] = (cur["mean_latency"] * n0 + sm["sum_latency"] * nq / sm["n"]) / tot
                cur["n"], cur["errors"] = tot, cur["errors"] + sm["errors"]
        return [out[k] for k in sorted(out)]

    def failures(self, limit: int = 100) -> list[Episode]:
        """Registro de falhas técnicas e respostas reprovadas (mais recentes primeiro)."""
        # Filtra no SQL (antes carregava todos os episódios em memória — auditoria P3)
        with self._lock:
            rows = self._db.execute(
                "SELECT id, ts, run_id, task_id, category, specialist, attempt, success, quality, cost, latency, error,"
                " scores FROM episodes WHERE namespace = ? AND (error IS NOT NULL OR success = 0)"
                " ORDER BY id DESC LIMIT ?", (self.namespace, int(limit))).fetchall()
        return [Episode(tid, cat, spec, att, None if succ is None else bool(succ), qual, cost, lat, err,
                        json.loads(scores or "{}"), run_id, rid, ts)
                for rid, ts, run_id, tid, cat, spec, att, succ, qual, cost, lat, err, scores in rows]

    def replay_into(self, router: Router, summary_weight: int = 20) -> int:
        """Reaquece um roteador com episódios avaliados. Retorna quantos foram usados. Agregados compactados entram
        primeiro (são mais antigos) como até ``summary_weight`` atualizações com a média — evidência antiga pesa
        menos que a recente, como no esquecimento do próprio roteador."""
        n = 0
        for sm in self.summaries():
            if not sm["n_quality"]:
                continue
            q, c, la = sm["sum_quality"] / sm["n_quality"], sm["sum_cost"] / sm["n"], sm["sum_latency"] / sm["n"]
            for _ in range(min(summary_weight, sm["n_quality"])):
                router.update(sm["category"], sm["specialist"], q, c, la)
                n += 1
        for ep in self.episodes():
            if ep.quality is None:
                continue
            router.update(ep.category, ep.specialist, ep.quality, ep.cost, ep.latency)
            n += 1
        return n

    # -- integridade ---------------------------------------------------------
    def verify_chain(self) -> tuple[bool, int | None]:
        """Recalcula a cadeia de hash. Retorna (íntegra, id da 1ª linha inválida)."""
        with self._lock:
            rows = self._db.execute(
                "SELECT id, namespace, ts, run_id, task_id, category, specialist, attempt, success, quality, cost,"
                " latency, error, scores, prev_hash, hash FROM episodes WHERE namespace = ? ORDER BY id",
                (self.namespace,)).fetchall()
            anchor = self._db.execute("SELECT value FROM meta WHERE key = ?", (f"anchor:{self.namespace}",)).fetchone()
        expected_prev = anchor[0] if anchor else GENESIS
        for r in rows:
            rid, prev, h = r[0], r[14], r[15]
            if prev != expected_prev or _row_digest(prev, *r[1:14]) != h:
                return False, rid
            expected_prev = h
        return True, None

    def check_integrity(self) -> dict[str, Any]:
        """Diagnóstico: relata (não lança) danos no arquivo ou na cadeia de hash."""
        try:
            with self._lock:
                sqlite_ok = self._db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            chain_ok, bad = self.verify_chain()
            return {"sqlite": sqlite_ok, "chain": chain_ok, "first_bad_row": bad, "schema_version": self.schema_version}
        except sqlite3.DatabaseError as exc:
            return {"sqlite": False, "chain": False, "first_bad_row": None, "schema_version": None,
                    "error": f"{type(exc).__name__}: {exc}"}

    def backup(self, dest_path: str) -> None:
        """Cópia consistente do banco inteiro (API de backup do SQLite)."""
        with self._lock:
            dest = sqlite3.connect(dest_path)
            try:
                self._db.backup(dest)
            finally:
                dest.close()

    def purge_older_than(self, seconds: float) -> int:
        """Expira episódios antigos do namespace, preservando a verificabilidade da cadeia."""
        cutoff = self.clock() - seconds
        with self._lock:
            first_kept = self._db.execute(
                "SELECT prev_hash FROM episodes WHERE namespace = ? AND ts >= ? ORDER BY id LIMIT 1",
                (self.namespace, cutoff)).fetchone()
            last = self._last_hash()
            cur = self._db.execute("DELETE FROM episodes WHERE namespace = ? AND ts < ?", (self.namespace, cutoff))
            anchor = first_kept[0] if first_kept else last
            self._db.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (f"anchor:{self.namespace}", anchor))
            self._db.commit()
        if cur.rowcount:
            self.record_event("purge", {"removed": cur.rowcount, "cutoff": cutoff})
        return cur.rowcount

    def purge_expired(self) -> int:
        return 0 if self.retention_seconds is None else self.purge_older_than(self.retention_seconds)

    # -- eventos -------------------------------------------------------------
    def record_event(self, type_: str, payload: dict[str, Any]) -> None:
        with self._lock:
            self._db.execute("INSERT INTO events (ts, namespace, type, payload) VALUES (?, ?, ?, ?)",
                             (self.clock(), self.namespace, type_, json.dumps(payload, ensure_ascii=False, default=str)))
            self._db.commit()
            if self.max_events is not None:
                self._n_evs = (self._db.execute("SELECT COUNT(*) FROM events WHERE namespace = ?",
                                                (self.namespace,)).fetchone()[0] if self._n_evs is None
                               else self._n_evs + 1)
                if self._n_evs > self.max_events * (1.0 + self.compact_slack):
                    self._db.execute("DELETE FROM events WHERE namespace = ? AND id <= (SELECT id FROM events WHERE"
                                     " namespace = ? ORDER BY id DESC LIMIT 1 OFFSET ?)",
                                     (self.namespace, self.namespace, self.max_events))
                    self._db.commit()
                    self._n_evs = None

    def events(self, type_: str | None = None) -> list[dict[str, Any]]:
        q, args = "SELECT ts, type, payload FROM events WHERE namespace = ?", [self.namespace]
        if type_:
            q += " AND type = ?"
            args.append(type_)
        with self._lock:
            rows = self._db.execute(q + " ORDER BY id", args).fetchall()
        return [{"ts": ts, "type": t, **json.loads(p)} for ts, t, p in rows]

    # -- snapshots / rollback ------------------------------------------------
    def log_policy(self, action: str, version: int | None, detail: dict[str, Any] | None = None) -> None:
        with self._lock:
            self._db.execute("INSERT INTO policy_audit (ts, namespace, action, version, detail) VALUES (?, ?, ?, ?, ?)",
                             (self.clock(), self.namespace, action, version, json.dumps(detail or {}, default=str)))
            self._db.commit()

    def policy_audit(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute("SELECT ts, action, version, detail FROM policy_audit WHERE namespace = ? ORDER BY id",
                                    (self.namespace,)).fetchall()
        return [{"ts": ts, "action": a, "version": v, "detail": json.loads(d or "{}")} for ts, a, v, d in rows]

    def save_snapshot(self, router: Router, note: str = "", validated: bool = False) -> int:
        with self._lock:
            cur = self._db.execute(
                "INSERT INTO snapshots (ts, router, state, note, validated, namespace) VALUES (?, ?, ?, ?, ?, ?)",
                (self.clock(), router.name, json.dumps(router.state_dict()), note, int(validated), self.namespace))
            self._db.commit()
            version = int(cur.lastrowid)
        self.log_policy("saved", version, {"note": note, "validated": validated})
        return version

    def mark_validated(self, version: int, validated: bool = True, reason: str = "") -> None:
        with self._lock:
            cur = self._db.execute("UPDATE snapshots SET validated = ? WHERE version = ? AND namespace = ?",
                                   (int(validated), version, self.namespace))
            self._db.commit()
        if cur.rowcount == 0:
            raise LookupError("snapshot não encontrado")
        self.log_policy("validated" if validated else "invalidated", version, {"reason": reason})

    def list_snapshots(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT version, ts, router, note, validated FROM snapshots WHERE namespace = ? ORDER BY version",
                (self.namespace,)).fetchall()
        return [{"version": v, "ts": t, "router": r, "note": n, "validated": bool(val)} for v, t, r, n, val in rows]

    def load_snapshot(self, router: Router, version: int | None = None, validated_only: bool = False) -> int:
        """Restaura o estado do roteador. Sem ``version``, usa o mais recente
        (ou o mais recente validado, se ``validated_only``)."""
        with self._lock:
            if version is not None:
                row = self._db.execute("SELECT version, state FROM snapshots WHERE version = ? AND namespace = ?",
                                       (version, self.namespace)).fetchone()
            else:
                q = "SELECT version, state FROM snapshots WHERE namespace = ?"
                if validated_only:
                    q += " AND validated = 1"
                row = self._db.execute(q + " ORDER BY version DESC LIMIT 1", (self.namespace,)).fetchone()
        if row is None:
            raise LookupError("snapshot não encontrado")
        router.load_state_dict(json.loads(row[1]))
        self.log_policy("restored", int(row[0]), {})
        return int(row[0])

    def close(self) -> None:
        with self._lock:
            if self._db is not None:
                self._db.close()
                self._db = None  # type: ignore[assignment]

    def __del__(self):  # rede de segurança: fecha conexões esquecidas
        try:
            self.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
