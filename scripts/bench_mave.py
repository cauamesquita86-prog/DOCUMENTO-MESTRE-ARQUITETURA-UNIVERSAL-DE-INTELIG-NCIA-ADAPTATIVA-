#!/usr/bin/env python3
"""Benchmark reproduzível dos analisadores do MAVE em projetos SINTÉTICOS (gerados, mesma semente → mesmos arquivos).

Mede, por tamanho (pequeno, médio, grande): tempo de relógio, tempo de CPU e pico de memória alocada (tracemalloc) de
* modelo arquitetural Python (ArchModel + summary),
* analisador de outras linguagens (PolyglotModel + summary, projeto TypeScript),
* ecossistemas (mave_eco.analyze),
e o painel (``mave_overview``) com N execuções registradas, mais concorrência de leituras do painel.

Uso: python scripts/bench_mave.py [--out benchmarks/results] [--sizes 50,500,3000] [--repeat 3]
Resultados variam com a máquina: compare sempre na MESMA máquina (o relatório registra CPU e Python).
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import random
import statistics
import sys
import tempfile
import threading
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def gen_python(root: Path, n: int, seed: int = 7) -> None:
    rnd = random.Random(seed)
    pk = root / "app"
    pk.mkdir(parents=True)
    (pk / "__init__.py").write_text("")
    for i in range(n):
        deps = rnd.sample(range(n), k=min(4, n))
        body = "".join(f"from app import m{d}\n" for d in deps if d < i)  # só para trás: sem ciclos na carga
        body += "import os\nimport json\n\n\ndef f(x):\n    import app.m0  # tardio\n    return [y * 2 for y in range(x)]\n"
        body += "".join(f"\n\ndef g{k}(a, b):\n    if a > b:\n        return {{'k': a}}\n    return [a, b]\n" for k in range(8))
        (pk / f"m{i}.py").write_text(body)
    (root / "tests").mkdir()
    for i in range(0, n, 10):
        (root / "tests" / f"test_m{i}.py").write_text(f"from app import m{i}\n\n\ndef test_f():\n    assert m{i}.f(2)\n")


def gen_ts(root: Path, n: int, seed: int = 7) -> None:
    rnd = random.Random(seed)
    src = root / "web"
    src.mkdir(parents=True)
    for i in range(n):
        deps = rnd.sample(range(n), k=min(4, n))
        body = "".join(f"import {{ v{d} }} from './m{d}'\n" for d in deps if d != i)
        body += "import React from 'react'\nconst lazy = () => import('./m0')\n" + f"export const v{i} = {i}\n" * 1
        body += "\n".join(f"export function f{k}(a: number): number {{ return a * {k} }}" for k in range(10)) + "\n"
        (src / f"m{i}.ts").write_text(body)
    (root / "package.json").write_text(json.dumps({"dependencies": {"react": "18.3.1"}}))
    (root / "package-lock.json").write_text(json.dumps({"lockfileVersion": 3, "packages": {"": {"dependencies": {"react": "18.3.1"}}}}))


def measure(fn, repeat: int) -> dict:
    """Tempo SEM rastreamento de memória (o tracemalloc deixa lento o código que aloca muito); o pico de memória
    vem de uma execução separada, com tracemalloc."""
    walls, cpus = [], []
    for _ in range(repeat):
        w, c = time.perf_counter(), time.process_time()
        out = fn()
        walls.append(time.perf_counter() - w)
        cpus.append(time.process_time() - c)
    tracemalloc.start()
    fn()
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return {"wall_s": round(statistics.median(walls), 4), "cpu_s": round(statistics.median(cpus), 4),
            "peak_mib": round(peak / 2**20, 2), "result": out}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "benchmarks" / "results"))
    ap.add_argument("--sizes", default="50,500,3000")
    ap.add_argument("--repeat", type=int, default=3)
    a = ap.parse_args()
    os.environ.pop("MAESTRO_MASTER_KEY", None)
    from maestro.platform.mave_arch import ArchModel
    from maestro.platform.mave_eco import analyze
    from maestro.platform.mave_langs import PolyglotModel
    from maestro.platform.services import Maestro
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for n in (int(x) for x in a.sizes.split(",")):
            py, ts = Path(tmp) / f"py{n}", Path(tmp) / f"ts{n}"
            gen_python(py, n)
            gen_ts(ts, n)
            def py_run(py=py):
                m = ArchModel(py)
                s = m.summary()
                return len(m.modules), s["edges"], len(s["cycles"])
            r = measure(py_run, a.repeat)
            rows.append({"analisador": "Python (ArchModel + summary)", "arquivos": n, **{k: v for k, v in r.items() if k != "result"},
                         "saída": f"módulos={r['result'][0]} arestas={r['result'][1]} ciclos={r['result'][2]}"})
            def ts_run(ts=ts):
                s = PolyglotModel(ts).summary()
                return s["files"], s["edges"], s["dynamic_edges"]
            r = measure(ts_run, a.repeat)
            rows.append({"analisador": "TypeScript (PolyglotModel + summary)", "arquivos": n, **{k: v for k, v in r.items() if k != "result"},
                         "saída": f"arquivos={r['result'][0]} arestas={r['result'][1]} dinâmicas={r['result'][2]}"})
            r = measure(lambda ts=ts: len(analyze(ts)["findings"]), a.repeat)
            rows.append({"analisador": "ecossistemas (mave_eco)", "arquivos": n, **{k: v for k, v in r.items() if k != "result"},
                         "saída": f"achados={r['result']}"})
        # painel com execuções registradas + leituras concorrentes
        (Path(tmp) / "dados").mkdir()
        m = Maestro(str(Path(tmp) / "dados"))
        uid = m.store.create_user("bench@maestro.invalid", "senha-forte-bench")
        pid = m.mave_save_project(uid, {"name": "bench", "source": "maestro"})["id"]
        rep = {"results": [{"id": f"c{i}", "title": f"c{i}", "status": "APROVADO EM TESTE LOCAL"} for i in range(12)],
               "counts_by_status": {"APROVADO EM TESTE LOCAL": 12}, "issues": [{"id": "P-1"}] * 5,
               "fixes": [{"check": "qualidade.ruff", "state": "AGUARDANDO AUTORIZAÇÃO", "proposal_files": ["a.py"] * 30,
                          "command": "ruff", "reason": "ampla"}], "version": "abc"}
        blob = json.dumps(rep)
        for _ in range(200):
            m.store.x("INSERT INTO mave_runs(user_id, project_id, objective, status, progress, created, finished, report) "
                      "VALUES (?,?,?,?,?,?,?,?)", (uid, pid, "validar", "concluída", "fim", time.time(), time.time(), blob))
        r = measure(lambda: len(m.mave_overview(uid)["pending_proposals"]), a.repeat)
        rows.append({"analisador": "painel (mave_overview, 200 execuções)", "arquivos": 200,
                     **{k: v for k, v in r.items() if k != "result"}, "saída": f"propostas={r['result']}"})
        errs, lat = [], []

        def reader():
            for _ in range(20):
                t = time.perf_counter()
                try:
                    m.mave_overview(uid)
                except Exception as exc:  # noqa: BLE001
                    errs.append(repr(exc))
                lat.append(time.perf_counter() - t)
        th = [threading.Thread(target=reader) for _ in range(8)]
        w = time.perf_counter()
        for t in th:
            t.start()
        for t in th:
            t.join()
        total = time.perf_counter() - w
        rows.append({"analisador": "painel concorrente (8 threads × 20 leituras)", "arquivos": 200, "wall_s": round(total, 4),
                     "cpu_s": None, "peak_mib": None,
                     "saída": f"erros={len(errs)} latência mediana={statistics.median(lat):.4f}s p95={sorted(lat)[int(len(lat) * .95)]:.4f}s"})
        m.store.close()
    env = {"python": platform.python_version(), "machine": platform.machine(), "processor": platform.processor() or "?",
           "cpus": os.cpu_count(), "repeat": a.repeat, "sizes": a.sizes, "date": time.strftime("%Y-%m-%d")}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "MAVE_BENCH.json").write_text(json.dumps({"environment": env, "rows": rows}, ensure_ascii=False, indent=1))
    md = ["# Benchmark dos analisadores do MAVE", "",
          f"Projetos sintéticos gerados com semente fixa. Mediana de {a.repeat} repetições. Python {env['python']}, "
          f"{env['cpus']} CPUs, {env['machine']}, {env['date']}. Tempos dependem da máquina: compare na mesma.", "",
          "| analisador | arquivos | relógio (s) | CPU (s) | pico de memória (MiB) | saída |", "|---|---:|---:|---:|---:|---|"]
    md += [f"| {r['analisador']} | {r['arquivos']} | {r['wall_s']} | {r['cpu_s'] if r['cpu_s'] is not None else '—'} | "
           f"{r['peak_mib'] if r['peak_mib'] is not None else '—'} | {r['saída']} |" for r in rows]
    (out / "MAVE_BENCH.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
