"""Persistência idempotente dos achados (SQLite próprio, separado do banco da plataforma).

Gravar o mesmo relatório duas vezes não duplica nada: achados são chaveados por ``key`` e evidências por
(achado, fonte, hash do registro bruto). Cada execução fica registrada para rastreabilidade.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .engine import Finding, Report, instant_key

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, generated_at TEXT NOT NULL, summary TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS findings (
  key TEXT PRIMARY KEY, organization TEXT NOT NULL, problem TEXT NOT NULL, categories TEXT NOT NULL,
  sector TEXT, region TEXT, observed_at TEXT, quality TEXT NOT NULL, stale INTEGER NOT NULL,
  relevance REAL NOT NULL, origin TEXT NOT NULL CHECK (origin IN ('local','fixture')),
  first_run INTEGER NOT NULL, last_run INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS evidence (
  finding TEXT NOT NULL REFERENCES findings(key), source TEXT NOT NULL, origin TEXT NOT NULL, raw_hash TEXT NOT NULL,
  fetched_at TEXT NOT NULL, source_url TEXT, PRIMARY KEY (finding, source, raw_hash));
"""


class Store:
    def __init__(self, path: str | Path):
        self.db = sqlite3.connect(str(path))
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(SCHEMA)
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(findings)")}
        if "observed_instant" not in cols:  # bancos antigos: coluna nova, dados preservados (N-24)
            self.db.execute("ALTER TABLE findings ADD COLUMN observed_instant TEXT")
            self.db.commit()

    def close(self) -> None:
        self.db.close()

    def save(self, rep: Report) -> int:
        summary = {k: v for k, v in rep.as_dict().items() if k != "findings"}
        with self.db:  # transação única: ou grava tudo ou nada
            rid = self.db.execute("INSERT INTO runs(generated_at, summary) VALUES (?,?)",
                                  (rep.generated_at, json.dumps(summary, ensure_ascii=False))).lastrowid
            for f in rep.findings:
                self._upsert(f, rid)
        return rid

    def _upsert(self, f: Finding, rid: int) -> None:
        cur = self.db.execute("SELECT observed_at, observed_instant FROM findings WHERE key=?", (f.key,)).fetchone()
        newer = cur is None or instant_key(f.observed_instant, f.observed_at) >= instant_key(cur[1], cur[0])
        # observação e "desatualizado" andam JUNTOS: antes, observed_at ficava com o maior valor e stale vinha da
        # execução mais recente, mesmo que ela trouxesse uma observação mais antiga
        obs_at, obs_inst = (f.observed_at, f.observed_instant) if newer else (cur[0], cur[1])
        row = (f.key, f.organization, f.problem, json.dumps(f.categories), f.sector, f.region, obs_at,
               json.dumps(f.quality), int(f.stale), f.relevance, f.origin, rid, rid, obs_inst)
        self.db.execute(
            "INSERT INTO findings(key, organization, problem, categories, sector, region, observed_at, quality, stale, "
            "relevance, origin, first_run, last_run, observed_instant) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET "
            "sector=COALESCE(findings.sector, excluded.sector), region=COALESCE(findings.region, excluded.region), "
            "observed_at=excluded.observed_at, observed_instant=excluded.observed_instant, "
            "quality=excluded.quality, relevance=excluded.relevance, "
            # uma vez confirmado por fonte local, não volta a ser só fixture
            "origin=CASE WHEN findings.origin='local' THEN 'local' ELSE excluded.origin END, last_run=excluded.last_run",
            row)
        for e in f.evidence:
            self.db.execute("INSERT OR IGNORE INTO evidence VALUES (?,?,?,?,?,?)",
                            (f.key, e.source, e.origin, e.raw_hash, e.fetched_at, e.source_url))

    def findings(self, include_fixture: bool = False, max_age_days: int = 365,
                 now: datetime | None = None) -> list[dict]:
        """``stale`` é recalculado AGORA a partir da observação guardada: antes, valia o que foi calculado na
        ingestão e um achado nunca envelhecia depois de salvo."""
        now = now or datetime.now(timezone.utc)
        q = ("SELECT key, organization, problem, categories, relevance, origin, observed_at, observed_instant "
             "FROM findings")
        if not include_fixture:
            q += " WHERE origin='local'"
        rows = self.db.execute(q + " ORDER BY relevance DESC, organization").fetchall()
        out = []
        for k, org, prob, cats, rel, origin, obs_at, obs_inst in rows:
            key = instant_key(obs_inst, obs_at)
            stale = bool(key) and (now - datetime.fromisoformat(key)).days > max_age_days
            ev = self.db.execute("SELECT source, origin, raw_hash, fetched_at FROM evidence WHERE finding=?",
                                 (k,)).fetchall()
            out.append({"key": k, "organization": org, "problem": prob, "categories": json.loads(cats),
                        "relevance": rel, "origin": origin, "stale": stale, "observed_at": obs_at,
                        "observed_instant": obs_inst,
                        "evidence": [dict(zip(("source", "origin", "raw_hash", "fetched_at"), e)) for e in ev]})
        return out

    def runs(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
