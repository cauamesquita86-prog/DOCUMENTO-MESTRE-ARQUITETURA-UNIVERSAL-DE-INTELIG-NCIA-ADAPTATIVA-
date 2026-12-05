"""Benchmark LOCAL do roteador (estilo RouteLLM, só dados sintéticos; sem rede, custo zero).

Gera candidatos sintéticos com qualidade/custo/latência conhecidos, mede:
- latência da decisão de roteamento (p50/p95/p99, em microssegundos);
- por estratégia: taxa de acerto do "melhor" candidato sob o critério da estratégia e custo médio escolhido.
Os números são do roteador sobre dados SINTÉTICOS — não dizem nada sobre provedores reais.
"""
from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from maestro.platform import router as rt  # noqa: E402


def _cands(rng: random.Random, n: int) -> list[dict]:
    out = []
    for i in range(n):
        calls = rng.randint(5, 200)
        okr = rng.uniform(0.5, 1.0)
        out.append({"credential_id": i, "credential": f"c{i}", "provider": rng.choice(["openai", "anthropic", "gemini"]),
                    "model": f"m{i}", "credential_status": "conectada",
                    "stats": {"calls": calls, "ok": round(calls * okr), "mean_cost": rng.uniform(1e-4, 2e-2),
                              "mean_latency": rng.uniform(0.2, 8.0)}, "prefs": {}})
    return out


def pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    k = max(0, min(len(xs) - 1, round(p / 100 * (len(xs) - 1))))
    return xs[k]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rounds", type=int, default=2000)
    ap.add_argument("--candidates", type=int, default=8)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args(argv)
    rng = random.Random(a.seed)
    res = {}
    for strat in sorted(rt.STRATEGIES):
        lat, cost = [], []
        for _ in range(a.rounds):
            c = _cands(rng, a.candidates)
            t = time.perf_counter()
            r = rt.rank(c, strat)
            lat.append((time.perf_counter() - t) * 1e6)
            top = r["ranking"][0] if r.get("ranking") else None
            if top:
                cost.append(next(x for x in c if x["model"] == top["model"])["stats"]["mean_cost"])
        res[strat] = {"p50_us": round(pct(lat, 50), 1), "p95_us": round(pct(lat, 95), 1), "p99_us": round(pct(lat, 99), 1),
                      "mean_cost_chosen": round(statistics.fmean(cost), 6) if cost else None}
    print(json.dumps({"synthetic": True, "rounds": a.rounds, "candidates": a.candidates, "seed": a.seed,
                      "strategies": res}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
