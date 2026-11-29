#!/usr/bin/env python3
"""Executa o MAVE pela linha de comando (mesmo motor da interface) e grava o relatório.

    python scripts/mave_run.py --source maestro --objetivo "validar tudo" --exec --out benchmarks/results
    python scripts/mave_run.py --source local:/caminho/projeto --objetivo "testes e segurança" --exec
(Para ``local:``, a pasta precisa estar em MAESTRO_MAVE_LOCAL_ROOTS.)
"""
import argparse
import json
import os
import secrets
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))


def main() -> int:
    for st in (sys.stdout, sys.stderr):
        if hasattr(st, "reconfigure"):
            st.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--nome", default=None)
    ap.add_argument("--objetivo", default="validar tudo")
    ap.add_argument("--exec", action="store_true", help="autoriza executar código e testes do projeto")
    ap.add_argument("--fix", action="store_true", help="autoriza correções automáticas seguras")
    ap.add_argument("--budget", type=float, default=0.0)
    ap.add_argument("--out", default=".")
    a = ap.parse_args()
    from maestro.platform import mave
    from maestro.platform.services import Maestro
    os.environ.pop("MAESTRO_MASTER_KEY", None)
    m = Maestro(tempfile.mkdtemp(prefix="mave-cli-"))
    uid = m.store.create_user("mave@cli.invalid", secrets.token_urlsafe(16))
    p = m.mave_save_project(uid, {"name": a.nome or a.source.split("/")[-1][:60] or "projeto", "source": a.source,
                                  "allow_exec": a.exec, "allow_fix": a.fix, "budget_usd": a.budget})
    rid = m.mave_start(uid, p["id"], a.objetivo)["run_id"]
    while True:
        r = m.mave_run_detail(uid, rid)
        if r["status"] not in ("na fila", "executando"):
            break
        print("…", r["progress"], flush=True)
        time.sleep(5)
    if not r["report"]:
        print("falhou:", r["progress"])
        return 1
    rep = r["report"]
    os.makedirs(a.out, exist_ok=True)
    base = os.path.join(a.out, f"MAVE_{p['name']}".replace(" ", "_"))
    open(base + ".md", "w", encoding="utf-8").write(mave.to_markdown(rep) + f"\nConferência independente do relatório: {rep['independent_report_check']}\n")
    json.dump(rep, open(base + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print(mave.to_markdown(rep))
    print("relatório:", base + ".md")
    return 0 if r["status"] == "concluída" else 1


if __name__ == "__main__":
    sys.exit(main())
