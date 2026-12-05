"""Estresse progressivo do núcleo (coordenador + roteador adaptativo + memória de experiência), sem rede.

Mede, por nível de volume: vazão (tarefas/s), overhead de roteamento, memória Python (tracemalloc) e o tamanho de
cada estrutura que cresce (eventos, decisões, eventos internos do roteador, episódios na memória). Também mede a
escala por número de especialistas e de categorias. Determinístico (semente fixa); só números medidos.

    python scripts/stress_core.py [--max 200000]
"""
from __future__ import annotations

import argparse
import gc
import json
import random
import resource
import sys
import time
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from maestro.coordinator import Coordinator  # noqa: E402
from maestro.memory import ExperienceStore  # noqa: E402
from maestro.routing import AdaptiveRouter  # noqa: E402
from maestro.specialists import SimulatedSpecialist  # noqa: E402
from maestro.benchmark import KNOWN_CATEGORIES  # noqa: E402
from maestro.tasks import make_task  # noqa: E402
from maestro.types import Task  # noqa: E402


def roster(n_spec: int, cats: list[str], seed: int = 0):
    rng = random.Random(seed)
    out = []
    for i in range(n_spec):
        rel = {c: rng.uniform(0.5, 0.99) for c in rng.sample(cats, max(1, len(cats) // 3))}
        out.append(SimulatedSpecialist(f"s{i}", list(rel), rel, cost=rng.uniform(0.2, 3), latency=0.0, seed=seed + i))
    return out


def tasks(n: int, cats: list[str], seed: int = 0):
    rng = random.Random(seed)
    base = list(KNOWN_CATEGORIES)
    for i in range(n):
        c = cats[i % len(cats)]
        t = make_task(base[i % len(base)], rng, f"t{i}")
        yield Task(t.id, c, t.payload, t.expected) if c not in base else t


def level(n: int, n_spec: int = 6, n_cat: int | None = None, memory: bool = True, history: int | None = 500):
    cats = list(KNOWN_CATEGORIES) if n_cat is None else [f"cat{i}" for i in range(n_cat)]
    gc.collect()
    tracemalloc.start()
    mem = ExperienceStore(":memory:", namespace="stress") if memory else None
    router = AdaptiveRouter(seed=1)
    co = Coordinator(roster(n_spec, cats), router, memory=mem, max_attempts=2, max_history=history)
    t0 = time.perf_counter()
    for t in tasks(n, cats):
        co.run(t)
    dt = time.perf_counter() - t0
    cur, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    eps = mem._db.execute("SELECT COUNT(*) FROM episodes").fetchone()[0] if mem else 0
    out = {"tasks": n, "specialists": n_spec, "categories": len(cats), "seconds": round(dt, 3),
           "tasks_per_s": round(n / dt), "heap_now_mb": round(cur / 2**20, 2), "heap_peak_mb": round(peak / 2**20, 2),
           "coord_events": len(co.events), "coord_decisions": len(co.decisions),
           "router_events": len(getattr(router, "events", [])), "episodes": eps,
           "rss_peak_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)}
    if mem:
        mem.close()
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=200_000)
    a = ap.parse_args(argv)
    res = {"volume": [], "specialists": [], "categories": []}
    n = 1_000
    while n <= a.max:
        r = level(n)
        res["volume"].append(r)
        print(json.dumps(r), flush=True)
        n *= 10 if n < 100_000 else 2
    for k in (2, 8, 32, 128):
        r = level(5_000, n_spec=k)
        res["specialists"].append(r)
        print(json.dumps(r), flush=True)
    for k in (4, 64, 512, 4096):
        r = level(5_000, n_cat=k, n_spec=12)
        res["categories"].append(r)
        print(json.dumps(r), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
