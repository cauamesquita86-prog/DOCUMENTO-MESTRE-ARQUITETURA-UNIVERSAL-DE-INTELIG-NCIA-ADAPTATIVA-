"""Memória persistente de experiências e versões de política.

* **Episódios**: cada tentativa (tarefa, especialista, qualidade, custo,
  latência, erro, scores da decisão) é gravada em SQLite.
* **Snapshots**: o estado do roteador pode ser salvo com versão, marcado
  como validado e restaurado (rollback) quando uma atualização degradar o
  desempenho. Nenhum snapshot é considerado validado por padrão.

Observação: armazenar dados não é aprender. O aprendizado ocorre no
roteador; a memória permite reaquecê-lo (``replay_into``), auditá-lo e
revertê-lo.
"""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass
from typing import Any

from .routing import Router

_SCHEMA = """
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


class ExperienceStore:
    """Armazenamento SQLite de episódios e snapshots de política."""

    def __init__(self, path: str = ":memory:"):
        self.path = path
        self._db = sqlite3.connect(path)
        self._db.executescript(_SCHEMA)

    # -- episódios -----------------------------------------------------------
    def record(self, ep: Episode) -> None:
        self._db.execute(
            "INSERT INTO episodes (ts, run_id, task_id, category, specialist, attempt, success, quality, cost, latency, error, scores)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                time.time(), ep.run_id, ep.task_id, ep.category, ep.specialist, ep.attempt,
                None if ep.success is None else int(ep.success), ep.quality, ep.cost, ep.latency,
                ep.error, json.dumps(ep.scores),
            ),
        )
        self._db.commit()

    def episodes(self, category: str | None = None, specialist: str | None = None) -> list[Episode]:
        q = "SELECT run_id, task_id, category, specialist, attempt, success, quality, cost, latency, error, scores FROM episodes"
        cond, args = [], []
        if category is not None:
            cond.append("category = ?")
            args.append(category)
        if specialist is not None:
            cond.append("specialist = ?")
            args.append(specialist)
        if cond:
            q += " WHERE " + " AND ".join(cond)
        q += " ORDER BY id"
        out = []
        for run_id, tid, cat, spec, att, succ, qual, cost, lat, err, scores in self._db.execute(q, args):
            out.append(Episode(tid, cat, spec, att, None if succ is None else bool(succ), qual, cost, lat, err,
                               json.loads(scores or "{}"), run_id))
        return out

    def stats(self) -> list[dict[str, Any]]:
        """Agregado por (categoria, especialista) — apenas episódios avaliados."""
        rows = self._db.execute(
            "SELECT category, specialist, COUNT(*), AVG(quality), AVG(cost), AVG(latency),"
            " SUM(CASE WHEN error IS NOT NULL THEN 1 ELSE 0 END)"
            " FROM episodes WHERE quality IS NOT NULL GROUP BY category, specialist ORDER BY category, specialist"
        )
        return [
            {"category": c, "specialist": s, "n": n, "mean_quality": q, "mean_cost": co, "mean_latency": la, "errors": e}
            for c, s, n, q, co, la, e in rows
        ]

    def replay_into(self, router: Router) -> int:
        """Reaquece um roteador com episódios avaliados. Retorna quantos foram usados."""
        n = 0
        for ep in self.episodes():
            if ep.quality is None:
                continue
            router.update(ep.category, ep.specialist, ep.quality, ep.cost, ep.latency)
            n += 1
        return n

    # -- snapshots / rollback ------------------------------------------------
    def save_snapshot(self, router: Router, note: str = "", validated: bool = False) -> int:
        cur = self._db.execute(
            "INSERT INTO snapshots (ts, router, state, note, validated) VALUES (?, ?, ?, ?, ?)",
            (time.time(), router.name, json.dumps(router.state_dict()), note, int(validated)),
        )
        self._db.commit()
        return int(cur.lastrowid)

    def mark_validated(self, version: int, validated: bool = True) -> None:
        self._db.execute("UPDATE snapshots SET validated = ? WHERE version = ?", (int(validated), version))
        self._db.commit()

    def list_snapshots(self) -> list[dict[str, Any]]:
        rows = self._db.execute("SELECT version, ts, router, note, validated FROM snapshots ORDER BY version")
        return [{"version": v, "ts": t, "router": r, "note": n, "validated": bool(val)} for v, t, r, n, val in rows]

    def load_snapshot(self, router: Router, version: int | None = None, validated_only: bool = False) -> int:
        """Restaura o estado do roteador. Sem ``version``, usa o mais recente
        (ou o mais recente validado, se ``validated_only``)."""
        if version is not None:
            row = self._db.execute("SELECT version, state FROM snapshots WHERE version = ?", (version,)).fetchone()
        else:
            q = "SELECT version, state FROM snapshots"
            if validated_only:
                q += " WHERE validated = 1"
            row = self._db.execute(q + " ORDER BY version DESC LIMIT 1").fetchone()
        if row is None:
            raise LookupError("snapshot não encontrado")
        router.load_state_dict(json.loads(row[1]))
        return int(row[0])

    def close(self) -> None:
        self._db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
