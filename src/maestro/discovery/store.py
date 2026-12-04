"""Persistência idempotente dos achados (SQLite próprio, separado do banco da plataforma).

Gravar o mesmo relatório duas vezes não duplica nada: achados são chaveados por ``key`` e evidências por
(achado, fonte, hash do registro bruto). Cada execução fica registrada para rastreabilidade.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .engine import Finding, Report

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
        row = (f.key, f.organization, f.problem, json.dumps(f.categories), f.sector, f.region, f.observed_at,
               json.dumps(f.quality), int(f.stale), f.relevance, f.origin, rid, rid)
        self.db.execute(
            "INSERT INTO findings VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(key) DO UPDATE SET "
            "sector=COALESCE(findings.sector, excluded.sector), region=COALESCE(findings.region, excluded.region), "
            "observed_at=MAX(COALESCE(findings.observed_at,''), COALESCE(excluded.observed_at,'')), "
            "quality=excluded.quality, stale=excluded.stale, relevance=excluded.relevance, "
            # uma vez confirmado por fonte local, não volta a ser só fixture
            "origin=CASE WHEN findings.origin='local' THEN 'local' ELSE excluded.origin END, last_run=excluded.last_run",
            row)
        for e in f.evidence:
            self.db.execute("INSERT OR IGNORE INTO evidence VALUES (?,?,?,?,?,?)",
                            (f.key, e.source, e.origin, e.raw_hash, e.fetched_at, e.source_url))

    def findings(self, include_fixture: bool = False) -> list[dict]:
        q = "SELECT key, organization, problem, categories, relevance, origin, stale FROM findings"
        if not include_fixture:
            q += " WHERE origin='local'"
        rows = self.db.execute(q + " ORDER BY relevance DESC, organization").fetchall()
        out = []
        for k, org, prob, cats, rel, origin, stale in rows:
            ev = self.db.execute("SELECT source, origin, raw_hash, fetched_at FROM evidence WHERE finding=?",
                                 (k,)).fetchall()
            out.append({"key": k, "organization": org, "problem": prob, "categories": json.loads(cats),
                        "relevance": rel, "origin": origin, "stale": bool(stale),
                        "evidence": [dict(zip(("source", "origin", "raw_hash", "fetched_at"), e)) for e in ev]})
        return out

    def runs(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
