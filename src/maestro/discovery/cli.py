"""``python -m maestro discovery run|report`` — sem rede, sem custo."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from . import engine
from .store import Store


def _default_db() -> Path:
    base = Path(os.environ.get("MAESTRO_DISCOVERY_HOME", Path.home() / ".maestro" / "discovery"))
    base.mkdir(parents=True, exist_ok=True)
    return base / "discovery.sqlite3"


def add_arguments(p: argparse.ArgumentParser) -> None:
    sub = p.add_subparsers(dest="disc_cmd", required=True)
    r = sub.add_parser("run", help="processa arquivos locais .json/.csv")
    r.add_argument("source", nargs="+", help="arquivo .json (lista de objetos) ou .csv com cabeçalho")
    r.add_argument("--max-age-days", type=int, default=365)
    r.add_argument("--db", help="arquivo SQLite (padrão ~/.maestro/discovery/discovery.sqlite3)")
    r.add_argument("--no-save", action="store_true")
    r.add_argument("--json", action="store_true")
    rep = sub.add_parser("report", help="lista os achados gravados")
    rep.add_argument("--db")
    rep.add_argument("--include-fixture", action="store_true")
    rep.add_argument("--json", action="store_true")


def run(a: argparse.Namespace) -> int:
    if a.disc_cmd == "run":
        try:
            sources = [engine.source_from_path(s) for s in a.source]
        except engine.DiscoveryError as exc:
            print(f"recusado: {exc}")
            return 2
        rep = engine.run(sources, max_age_days=a.max_age_days)
        if not a.no_save:
            st = Store(a.db or _default_db())
            try:
                st.save(rep)
            finally:
                st.close()
        if a.json:
            print(json.dumps(rep.as_dict(), ensure_ascii=False, indent=2))
        else:
            print(f"coletados {rep.collected}, descartados {rep.discarded}, duplicados unidos {rep.duplicates_merged}")
            for e in rep.errors:
                print(f"erro: {e}")
            for f in rep.findings:
                flag = " [desatualizado]" if f.stale else ""
                print(f"{f.relevance:.2f}  {f.organization} — {', '.join(f.categories) or 'sem categoria'}{flag}  "
                      f"({len(f.evidence)} evidência(s); {f.label})")
        return 1 if rep.errors and not rep.findings else 0
    st = Store(a.db or _default_db())
    try:
        rows = st.findings(include_fixture=a.include_fixture)
    finally:
        st.close()
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        for r in rows:
            print(f"{r['relevance']:.2f}  {r['organization']} — {', '.join(r['categories'])}  [{r['origin']}]")
        if not rows:
            print("nenhum achado gravado")
    return 0
