"""Fila de tarefas durável para workers independentes (processos) — base da execução distribuída.

Escolha de projeto: a solução mais simples que atende aos requisitos medidos. Um arquivo SQLite (WAL) é a fila e o
registro de resultados; não há processo coordenador (nada para cair): qualquer processo enfileira, qualquer worker
reivindica. Semântica:

* **entrega pelo menos uma vez; resultado registrado uma única vez**: o worker reivindica a tarefa com um
  *lease* (prazo) e um **token de cerca** (fencing token) crescente. ``complete``/``fail`` só valem com o token
  vigente — um worker lento cujo lease expirou e foi reentregue não sobrescreve o resultado do novo dono;
* **idempotência na entrada**: ``enqueue`` com a mesma ``key`` devolve a tarefa existente (mensagem repetida);
* **reentrega**: lease vencido (worker morto/lento/sem conexão) volta a ficar disponível;
* **dead-letter**: após ``max_attempts`` reivindicações sem sucesso a tarefa vai para ``dead`` (não some);
* **backpressure**: ``enqueue`` recusa (``QueueFull``) acima de ``max_pending`` tarefas não concluídas;
* **ordem**: por prioridade e depois por ordem de chegada; não há garantia de ordem entre workers (documentado).
* **efeitos externos**: a fila NÃO garante execução única do handler (um worker pode morrer depois de agir e antes
  de confirmar). Para efeitos fora da fila use ``queue.effect(lease, nome, fn)``: no máximo uma execução; se uma
  tentativa anterior iniciou e não confirmou, a tarefa vai para a dead-letter como ``EffectUncertain`` em vez de
  repetir o efeito às cegas.

Limite honesto: SQLite coordena processos na MESMA máquina (ou em sistema de arquivos com locks POSIX corretos).
Para várias máquinas a mesma interface deve ir para um banco servidor (ex.: PostgreSQL com ``FOR UPDATE SKIP
LOCKED``); isso NÃO está implementado nem testado aqui.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT UNIQUE NOT NULL,
    payload TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK (status IN ('pending', 'leased', 'done', 'dead')),
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL,
    token INTEGER NOT NULL DEFAULT 0,
    worker TEXT,
    lease_until REAL,
    enqueued_at REAL NOT NULL,
    finished_at REAL,
    result TEXT,
    error TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_ready ON tasks(status, priority DESC, id);
CREATE TABLE IF NOT EXISTS workers (name TEXT PRIMARY KEY, last_seen REAL NOT NULL, processed INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS effects (
    key TEXT PRIMARY KEY,
    task_key TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('started', 'done')),
    token INTEGER NOT NULL,
    started_at REAL NOT NULL,
    finished_at REAL,
    result TEXT
);
"""


class QueueFull(RuntimeError):
    """Backpressure: tarefas pendentes acima de ``max_pending``."""


class StaleLease(RuntimeError):
    """O worker perdeu o lease (expirou e a tarefa foi reentregue); o resultado dele é descartado."""


class EffectUncertain(RuntimeError):
    """Uma tentativa anterior INICIOU este efeito externo e morreu antes de registrar o fim: não se sabe se ele
    aconteceu. A fila NÃO o repete sozinha (pode ser um e-mail, um pagamento, uma chamada cobrada); a tarefa vai
    para a dead-letter com este motivo, para decisão humana ou para uma verificação no sistema externo."""


@dataclass(frozen=True)
class Lease:
    id: int
    key: str
    payload: Any
    token: int
    attempt: int


class WorkQueue:
    def __init__(self, path: str, lease_seconds: float = 30.0, max_attempts: int = 3,
                 max_pending: int | None = None, clock: Callable[[], float] = time.time):
        if path == ":memory:":
            raise ValueError("a fila é compartilhada entre processos: use um arquivo")
        if lease_seconds <= 0 or max_attempts < 1 or (max_pending is not None and max_pending < 1):
            raise ValueError("lease_seconds > 0, max_attempts >= 1, max_pending >= 1")
        self.path, self.lease_seconds, self.max_attempts = path, lease_seconds, max_attempts
        self.max_pending, self.clock = max_pending, clock
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, timeout=30.0, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = NORMAL")
        self._db.execute("PRAGMA busy_timeout = 30000")
        self._db.executescript(_SCHEMA)

    def _tx(self, fn):
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                out = fn(self._db)
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")
            return out

    # -- produtor -----------------------------------------------------------
    def enqueue(self, payload: Any, key: str | None = None, priority: int = 0, max_attempts: int | None = None) -> int:
        key = key or uuid.uuid4().hex
        body = json.dumps(payload, sort_keys=True)

        def tx(db):
            row = db.execute("SELECT id FROM tasks WHERE key = ?", (key,)).fetchone()
            if row:  # mensagem repetida: idempotente
                return row[0]
            if self.max_pending is not None:
                n = db.execute("SELECT COUNT(*) FROM tasks WHERE status IN ('pending', 'leased')").fetchone()[0]
                if n >= self.max_pending:
                    raise QueueFull(f"{n} tarefas pendentes (limite {self.max_pending})")
            return db.execute("INSERT INTO tasks (key, payload, priority, status, max_attempts, enqueued_at)"
                              " VALUES (?, ?, ?, 'pending', ?, ?)",
                              (key, body, priority, max_attempts or self.max_attempts, self.clock())).lastrowid
        return self._tx(tx)

    # -- worker -------------------------------------------------------------
    def claim(self, worker: str) -> Lease | None:
        now = self.clock()

        def tx(db):
            # leases vencidos: tarefa esgotada vai para dead-letter; as demais voltam para a fila
            db.execute("UPDATE tasks SET status = 'dead', error = COALESCE(error, 'lease expirado'), finished_at = ?"
                       " WHERE status = 'leased' AND lease_until < ? AND attempts >= max_attempts", (now, now))
            db.execute("UPDATE tasks SET status = 'pending', worker = NULL WHERE status = 'leased' AND lease_until < ?",
                       (now,))
            row = db.execute("SELECT id, key, payload, token, attempts FROM tasks WHERE status = 'pending'"
                             " ORDER BY priority DESC, id LIMIT 1").fetchone()
            db.execute("INSERT INTO workers (name, last_seen, processed) VALUES (?, ?, 0)"
                       " ON CONFLICT(name) DO UPDATE SET last_seen = excluded.last_seen", (worker, now))
            if row is None:
                return None
            tid, key, payload, token, attempts = row
            db.execute("UPDATE tasks SET status = 'leased', worker = ?, lease_until = ?, token = token + 1,"
                       " attempts = attempts + 1 WHERE id = ?", (worker, now + self.lease_seconds, tid))
            return Lease(tid, key, json.loads(payload), token + 1, attempts + 1)
        return self._tx(tx)

    def heartbeat(self, lease: Lease) -> None:
        """Estende o lease de uma tarefa longa; ``StaleLease`` se já foi perdido."""
        def tx(db):
            cur = db.execute("UPDATE tasks SET lease_until = ? WHERE id = ? AND token = ? AND status = 'leased'",
                             (self.clock() + self.lease_seconds, lease.id, lease.token))
            if cur.rowcount != 1:
                raise StaleLease(lease.key)
        self._tx(tx)

    def complete(self, lease: Lease, result: Any) -> None:
        def tx(db):
            cur = db.execute("UPDATE tasks SET status = 'done', result = ?, error = NULL, finished_at = ?,"
                             " lease_until = NULL WHERE id = ? AND token = ? AND status = 'leased'",
                             (json.dumps(result, sort_keys=True), self.clock(), lease.id, lease.token))
            if cur.rowcount != 1:
                raise StaleLease(lease.key)
            db.execute("UPDATE workers SET processed = processed + 1 WHERE name ="
                       " (SELECT worker FROM tasks WHERE id = ?)", (lease.id,))
        self._tx(tx)

    def fail(self, lease: Lease, error: str, retry: bool = True) -> str:
        """Registra falha. Devolve o novo estado: 'pending' (vai ser reentregue) ou 'dead'."""
        def tx(db):
            row = db.execute("SELECT attempts, max_attempts FROM tasks WHERE id = ? AND token = ? AND status = 'leased'",
                             (lease.id, lease.token)).fetchone()
            if row is None:
                raise StaleLease(lease.key)
            state = "pending" if retry and row[0] < row[1] else "dead"
            db.execute("UPDATE tasks SET status = ?, error = ?, worker = NULL, lease_until = NULL,"
                       " finished_at = CASE WHEN ? = 'dead' THEN ? END WHERE id = ?",
                       (state, error[:500], state, self.clock(), lease.id))
            return state
        return self._tx(tx)

    def effect(self, lease: Lease, name: str, fn: Callable[[], Any], retry_uncertain: bool = False) -> Any:
        """Executa um efeito externo NO MÁXIMO UMA VEZ por (tarefa, nome), entre reentregas.

        * já concluído numa tentativa anterior → devolve o resultado gravado, sem executar de novo;
        * iniciado e não concluído (worker morreu no meio) → ``EffectUncertain``, salvo ``retry_uncertain=True``
          (use só quando o efeito é idempotente no destino, ex.: requisição com chave de idempotência);
        * o registro de início é gravado ANTES do efeito e o de fim DEPOIS — a janela de incerteza não some
          (é física), mas deixa de ser silenciosa.

        Exige o lease vigente (``StaleLease`` se perdido), então um worker lento não inicia efeito de tarefa alheia.
        """
        ekey = f"{lease.key}\x1f{name}"

        def begin(db):
            if db.execute("SELECT 1 FROM tasks WHERE id = ? AND token = ? AND status = 'leased'",
                          (lease.id, lease.token)).fetchone() is None:
                raise StaleLease(lease.key)
            row = db.execute("SELECT state, result FROM effects WHERE key = ?", (ekey,)).fetchone()
            if row is not None and row[0] == "done":
                return ("done", json.loads(row[1]))
            if row is not None and not retry_uncertain:
                raise EffectUncertain(f"efeito {name!r} da tarefa {lease.key!r} foi iniciado e não confirmado")
            db.execute("INSERT INTO effects (key, task_key, state, token, started_at) VALUES (?, ?, 'started', ?, ?)"
                       " ON CONFLICT(key) DO UPDATE SET state = 'started', token = excluded.token,"
                       " started_at = excluded.started_at", (ekey, lease.key, lease.token, self.clock()))
            return ("run", None)

        state, out = self._tx(begin)
        if state == "done":
            return out
        out = fn()

        def end(db):
            db.execute("UPDATE effects SET state = 'done', finished_at = ?, result = ? WHERE key = ?",
                       (self.clock(), json.dumps(out, sort_keys=True), ekey))
        self._tx(end)  # grava mesmo se o lease venceu: o efeito ACONTECEU e isso precisa ficar registrado
        return out

    def uncertain_effects(self) -> list[dict[str, Any]]:
        """Efeitos iniciados e nunca confirmados (candidatos a verificação manual)."""
        rows = self._db.execute("SELECT key, task_key, started_at FROM effects WHERE state = 'started'"
                                " ORDER BY started_at").fetchall()
        return [{"effect": k.split("\x1f", 1)[1], "task": t, "started_at": a} for k, t, a in rows]

    # -- consulta / operação ------------------------------------------------
    def result(self, key: str) -> dict[str, Any] | None:
        row = self._db.execute("SELECT status, result, error, attempts FROM tasks WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        return {"status": row[0], "result": None if row[1] is None else json.loads(row[1]), "error": row[2],
                "attempts": row[3]}

    def stats(self) -> dict[str, Any]:
        with self._lock:
            by = dict(self._db.execute("SELECT status, COUNT(*) FROM tasks GROUP BY status").fetchall())
            oldest = self._db.execute("SELECT MIN(enqueued_at) FROM tasks WHERE status = 'pending'").fetchone()[0]
            expired = self._db.execute("SELECT COUNT(*) FROM tasks WHERE status = 'leased' AND lease_until < ?",
                                       (self.clock(),)).fetchone()[0]
            uncertain = self._db.execute("SELECT COUNT(*) FROM effects WHERE state = 'started'").fetchone()[0]
            workers = self._db.execute("SELECT name, last_seen, processed FROM workers ORDER BY name").fetchall()
        now = self.clock()
        return {"pending": by.get("pending", 0), "leased": by.get("leased", 0), "done": by.get("done", 0),
                "dead": by.get("dead", 0), "oldest_pending_age_s": None if oldest is None else now - oldest,
                # leases vencidos ainda não reivindicados: worker morto/travado (indicador de tarefa bloqueada)
                "expired_leases": expired, "uncertain_effects": uncertain,
                "workers": [{"name": n, "idle_s": round(now - ls, 3), "processed": p} for n, ls, p in workers]}

    def dead_letters(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self._db.execute("SELECT key, attempts, error FROM tasks WHERE status = 'dead' ORDER BY id LIMIT ?",
                                (limit,)).fetchall()
        return [{"key": k, "attempts": a, "error": e} for k, a, e in rows]

    def requeue_dead(self, key: str) -> bool:
        """Devolve uma tarefa da dead-letter à fila (decisão de operador), zerando tentativas."""
        def tx(db):
            return db.execute("UPDATE tasks SET status = 'pending', attempts = 0, error = NULL, finished_at = NULL"
                              " WHERE key = ? AND status = 'dead'", (key,)).rowcount == 1
        return self._tx(tx)

    def close(self) -> None:
        with self._lock:
            self._db.close()


def run_worker(queue: WorkQueue, name: str, handler: Callable[[Any], Any], idle_exit: float | None = 1.0,
               poll: float = 0.02, max_tasks: int | None = None) -> int:
    """Laço de worker: reivindica, executa ``handler(payload)``, conclui. Exceção do handler = falha com reentrega
    até o limite. Sai após ``idle_exit`` s sem trabalho (None = nunca). Devolve quantas tarefas concluiu."""
    import inspect
    try:  # handler(payload, lease) recebe o lease para usar ``queue.effect``
        wants_lease = len(inspect.signature(handler).parameters) >= 2
    except (TypeError, ValueError):
        wants_lease = False
    done, idle_since = 0, time.monotonic()
    while max_tasks is None or done < max_tasks:
        lease = queue.claim(name)
        if lease is None:
            if idle_exit is not None and time.monotonic() - idle_since > idle_exit:
                return done
            time.sleep(poll)
            continue
        idle_since = time.monotonic()
        try:
            res = handler(lease.payload) if not wants_lease else handler(lease.payload, lease)
        except EffectUncertain as exc:  # não repetir: vai para a dead-letter com o motivo
            try:
                queue.fail(lease, f"EffectUncertain: {exc}", retry=False)
            except StaleLease:
                pass
            continue
        except Exception as exc:  # noqa: BLE001 — a falha vira dado na fila
            try:
                queue.fail(lease, f"{type(exc).__name__}: {exc}")
            except StaleLease:
                pass
            continue
        try:
            queue.complete(lease, res)
            done += 1
        except StaleLease:
            pass  # outro worker assumiu; o resultado dele prevalece
    return done
