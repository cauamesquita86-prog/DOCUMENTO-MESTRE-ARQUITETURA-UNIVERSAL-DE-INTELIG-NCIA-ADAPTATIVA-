"""Benchmark reproduzível do roteador da plataforma (``maestro.platform.router``) — SIMULADO.

Não há provedores reais aqui: cada "modelo" tem qualidade, custo, latência e taxa de falha OCULTOS, sorteados
por semente. O roteador só enxerga o que enxergaria em uso real: chamadas observadas (sucesso, latência, custo
com preço informado) e notas do usuário em uma FRAÇÃO das respostas (simula quem avalia às vezes).

    python scripts/router_benchmark.py --seeds 20 --tasks 400 --rated 0.3

Métricas por estratégia (média ± desvio entre sementes): acurácia, custo/tarefa, latência/tarefa, falhas.
"Manual" = sempre o mesmo modelo escolhido pelo usuário (o primeiro do catálogo). "Oráculo" = sabe a qualidade
oculta (limite superior, inalcançável na prática).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from maestro.platform import router  # noqa: E402

PROFILES = [  # (nome, provedor, qualidade, US$/1M entrada, US$/1M saída, latência s, falha)
    ("grande-a", "p1", 0.90, 5.0, 15.0, 4.0, 0.02),
    ("medio-b", "p2", 0.82, 1.0, 3.0, 1.8, 0.03),
    ("pequeno-c", "p3", 0.65, 0.1, 0.4, 0.7, 0.02),
    ("instavel-d", "p4", 0.85, 0.5, 1.5, 1.2, 0.25),
    ("lento-e", "p5", 0.88, 2.0, 6.0, 9.0, 0.02),
]
IN_TOK, OUT_TOK = 600, 400


def run(strategy: str, seed: int, n_tasks: int, rated: float) -> dict:
    rng = random.Random(seed)
    jitter = {p[0]: rng.uniform(-0.05, 0.05) for p in PROFILES}  # cada semente = mundo um pouco diferente
    stats = {p[0]: {"calls": 0, "ok": 0, "lat_sum": 0.0, "cost_sum": 0.0, "ratings": 0, "rating_sum": 0.0} for p in PROFILES}
    acc = cost = lat = fails = 0.0
    for _ in range(n_tasks):
        cands = []
        for name, prov, _q, pin, pout, _lt, _fr in PROFILES:
            s = stats[name]
            st = {"calls": s["calls"], "ok": s["ok"]}
            if s["ok"]:
                st["mean_latency"], st["mean_cost"] = s["lat_sum"] / s["ok"], s["cost_sum"] / s["ok"]
            if s["ratings"]:
                st["ratings"], st["rating_sum"] = s["ratings"], s["rating_sum"]
            cands.append({"credential_id": 1, "credential": "c", "provider": prov, "model": name, "credential_status": "conectada",
                          "price": {"in_per_1m": pin, "out_per_1m": pout}, "stats": st, "prefs": None})
        if strategy == "manual":
            name = PROFILES[0][0]
        elif strategy == "oracle":
            name = max(PROFILES, key=lambda p: (p[2] + jitter[p[0]]) * (1 - p[6]))[0]
        else:
            ranked = router.rank(cands, strategy, prompt_chars=IN_TOK * 3, max_tokens=OUT_TOK)["ranking"]
            # exploração mínima: 5% das tarefas vão a um modelo ainda pouco observado (sem isso, nunca há dados novos)
            if rng.random() < 0.05:
                name = min(stats, key=lambda k: stats[k]["calls"])
            else:
                name = ranked[0]["model"]
        _, _, q, pin, pout, lt, fr = next(p for p in PROFILES if p[0] == name)
        s = stats[name]
        s["calls"] += 1
        if rng.random() < fr:
            fails += 1
            continue
        latency = rng.lognormvariate(0, 0.25) * lt
        c = (IN_TOK * pin + OUT_TOK * pout) / 1e6
        correct = rng.random() < min(1.0, q + jitter[name])
        s["ok"] += 1
        s["lat_sum"] += latency
        s["cost_sum"] += c
        if rng.random() < rated:
            s["ratings"] += 1
            s["rating_sum"] += 1.0 if correct else 0.0
        acc += correct
        cost += c
        lat += latency
    return {"accuracy": acc / n_tasks, "cost_per_task": cost / n_tasks, "latency_per_task": lat / n_tasks, "failures": fails / n_tasks}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--tasks", type=int, default=400)
    ap.add_argument("--rated", type=float, default=0.3)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    out = {}
    for st in ("manual", "cheapest", "fastest", "quality", "reliable", "balanced", "oracle"):
        rs = [run(st, s, a.tasks, a.rated) for s in range(a.seeds)]
        out[st] = {k: (statistics.mean(r[k] for r in rs), statistics.pstdev(r[k] for r in rs)) for k in rs[0]}
    if a.json:
        print(json.dumps(out, indent=2))
        return
    print(f"seeds={a.seeds} tarefas={a.tasks} fração avaliada={a.rated}  (SIMULADO; média ± desvio)")
    print(f"{'estratégia':10s} {'acurácia':>15s} {'US$/tarefa':>18s} {'latência s':>14s} {'falhas':>13s}")
    for st, m in out.items():
        print(f"{st:10s} {m['accuracy'][0]:.3f} ± {m['accuracy'][1]:.3f}  {m['cost_per_task'][0]:.5f} ± {m['cost_per_task'][1]:.5f}"
              f"  {m['latency_per_task'][0]:5.2f} ± {m['latency_per_task'][1]:.2f}  {m['failures'][0]:.3f} ± {m['failures'][1]:.3f}")


if __name__ == "__main__":
    main()
