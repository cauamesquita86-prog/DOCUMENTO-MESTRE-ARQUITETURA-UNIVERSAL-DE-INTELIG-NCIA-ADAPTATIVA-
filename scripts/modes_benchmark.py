#!/usr/bin/env python3
"""Benchmark reproduzível dos MODOS de uso — SIMULADO (mundo sintético, não provedores reais).

Pergunta: num mundo em que modelos têm acurácia, custo, latência e falhas diferentes POR TIPO DE TAREFA, quanto
ajuda usar o MAESTRO (paralelo, roteamento, consolidação) em vez de um modelo só? O resultado depende inteiramente
das hipóteses do mundo simulado (abaixo, explícitas). Serve para demonstrar o método e o comportamento, NÃO para
afirmar ganho real. O mesmo protocolo pode ser repetido com provedores reais (docs/BENCHMARK_MODOS.md).

    python scripts/modes_benchmark.py                       # calibração 100–119, avaliação 0–19
    python scripts/modes_benchmark.py --tasks 300 --out DIR

Hipóteses (desfavoráveis ao MAESTRO de propósito em dois pontos):
* erros CORRELACIONADOS: 30% das tarefas são "difíceis" para todos (reduz o ganho de votar/consolidar);
* o consolidador também erra: quando não há maioria, fica com a própria resposta.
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

CATS = ["programacao", "analise_documentos", "raciocinio", "pesquisa_estruturada", "resolucao_problemas", "planejamento"]
# nome, provedor, acurácia por categoria (mesma ordem de CATS), US$/chamada, latência s, prob. falha
MODELS = [
    ("grande-a", "p1", [0.88, 0.86, 0.90, 0.84, 0.87, 0.85], 0.020, 4.0, 0.02),
    ("medio-b", "p2", [0.84, 0.80, 0.74, 0.82, 0.78, 0.83], 0.004, 1.8, 0.03),
    ("pequeno-c", "p3", [0.62, 0.70, 0.55, 0.66, 0.58, 0.68], 0.0005, 0.7, 0.02),
    ("instavel-d", "p4", [0.80, 0.84, 0.82, 0.78, 0.80, 0.76], 0.003, 1.2, 0.20),
]
# Mundo 2 — especialistas: cada modelo é o melhor em categorias diferentes (onde roteamento PODERIA ganhar).
SPECIALISTS = [
    ("grande-a", "p1", [0.90, 0.70, 0.88, 0.70, 0.72, 0.70], 0.020, 4.0, 0.02),
    ("medio-b", "p2", [0.70, 0.90, 0.70, 0.88, 0.70, 0.72], 0.004, 1.8, 0.03),
    ("pequeno-c", "p3", [0.60, 0.62, 0.60, 0.62, 0.86, 0.88], 0.0005, 0.7, 0.02),
    ("instavel-d", "p4", [0.75, 0.75, 0.75, 0.75, 0.75, 0.75], 0.003, 1.2, 0.20),
]
WORLDS = {"generalista": (MODELS, 300), "especialistas": (SPECIALISTS, 3000)}
HARD_FRAC, HARD_PENALTY = 0.30, 0.35


def world(seed: int):
    rng = random.Random(seed)
    jit = {m[0]: [rng.uniform(-0.05, 0.05) for _ in CATS] for m in MODELS}
    return rng, jit


def call(rng, m, ci, hard, jit):
    name, _p, acc, cost, lat, fail = m
    if rng.random() < fail:
        return None, cost * 0.2, lat * 0.5  # falha: cobra parte, gasta tempo
    p = max(0.02, min(0.98, acc[ci] + jit[name][ci] - (HARD_PENALTY if hard else 0)))
    return (rng.random() < p), cost, lat * rng.uniform(0.7, 1.4)


def strategies(best_fixed: str):
    by = {m[0]: m for m in MODELS}

    def individual(rng, ci, hard, jit, st):
        ok, c, lt = call(rng, by[best_fixed], ci, hard, jit)
        return bool(ok), c, lt, ok is None

    def parallel(rng, ci, hard, jit, st):  # 3 respostas lado a lado; mede "alguma correta" e "maioria correta"
        rs = [call(rng, by[n], ci, hard, jit) for n in ("grande-a", "medio-b", "instavel-d")]
        oks = [r[0] for r in rs if r[0] is not None]
        maj = bool(oks) and sum(oks) * 2 > len(oks)
        return maj, sum(r[1] for r in rs), max(r[2] for r in rs), not oks

    def consolidate(rng, ci, hard, jit, st):
        rs = [call(rng, by[n], ci, hard, jit) for n in ("grande-a", "medio-b", "instavel-d")]
        oks = [r[0] for r in rs if r[0] is not None]
        cons_ok, cc, cl = call(rng, by["grande-a"], ci, hard, jit)
        if oks and sum(oks) * 2 != len(oks):
            final = sum(oks) * 2 > len(oks)  # há maioria: o consolidador a segue
        else:
            final = bool(cons_ok)  # empate ou nenhum: o consolidador decide sozinho (pode errar)
        return final, sum(r[1] for r in rs) + cc, max(r[2] for r in rs) + cl, not oks and cons_ok is None

    def make_auto(explore, strat="balanced", ucb=0.0):
      def auto(rng, ci, hard, jit, st):
          cands = []
          for name, prov, _a, cost, _l, _f in MODELS:
              s = st[name][ci]
              d = {"calls": s["calls"], "ok": s["ok"]}
              if s["ok"]:
                  d["mean_latency"], d["mean_cost"] = s["lat"] / s["ok"], s["cost"] / s["ok"]
              if s["r"]:
                  d["ratings"], d["rating_sum"] = s["r"], s["rs"]
              cands.append({"credential_id": 1, "credential": "c", "provider": prov, "model": name, "credential_status": "conectada",
                            "price": {"in_per_1m": cost * 1e6 / 2000, "out_per_1m": 0.0}, "stats": d, "prefs": {}})
          pick = router.rank(cands, strat, prompt_chars=6000, max_tokens=0, explore_min_calls=explore, ucb=ucb)["ranking"][0]["model"]
          ok, c, lt = call(rng, by[pick], ci, hard, jit)
          s = st[pick][ci]
          s["calls"] += 1
          if ok is not None:
              s["ok"] += 1; s["lat"] += lt; s["cost"] += c
              if rng.random() < 0.3:  # o usuário avalia 30% das respostas
                  s["r"] += 1; s["rs"] += 1.0 if ok else 0.0
          return bool(ok), c, lt, ok is None
      return auto

    return {"individual (melhor modelo fixo)": individual, "paralelo (3 modelos, maioria)": parallel,
            "roteamento automático (equilibrada)": make_auto(0),
            "roteamento automático + exploração (3 chamadas)": make_auto(3),
            "roteamento por qualidade + UCB 0,2 (v0.9.1)": make_auto(0, "quality", 0.2),
            "consolidação (3 + consolidador)": consolidate}


def run_seed(seed: int, n: int, best_fixed: str) -> dict:
    out = {}
    for name, fn in strategies(best_fixed).items():
        rng, jit = world(seed)
        st = {m[0]: [{"calls": 0, "ok": 0, "lat": 0.0, "cost": 0.0, "r": 0, "rs": 0.0} for _ in CATS] for m in MODELS}
        acc = cost = lat = fails = 0.0
        per_cat = [[0, 0] for _ in CATS]
        for i in range(n):
            ci = i % len(CATS)
            hard = rng.random() < HARD_FRAC
            ok, c, lt, f = fn(rng, ci, hard, jit, st)
            acc += ok; cost += c; lat += lt; fails += f
            per_cat[ci][0] += ok; per_cat[ci][1] += 1
        out[name] = {"acc": acc / n, "cost": cost / n, "lat": lat / n, "fail": fails / n,
                     "per_cat": [a / b for a, b in per_cat]}
    return out


def calibrate(seeds, n) -> str:
    """Escolhe o 'melhor modelo fixo' SÓ com as sementes de calibração (justo com o uso individual)."""
    score = {}
    for m in MODELS:
        accs = []
        for s in seeds:
            rng, jit = world(s)
            hits = 0
            for i in range(n):
                hard = rng.random() < HARD_FRAC
                hits += bool(call(rng, m, i % len(CATS), hard, jit)[0])
            accs.append(hits / n)
        score[m[0]] = statistics.mean(accs)
    return max(score, key=score.get)


def main() -> int:
    for st in (sys.stdout, sys.stderr):  # console do Windows (cp1252) não tem →, ±, —
        if hasattr(st, "reconfigure"):
            st.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", type=int, default=0, help="tarefas por semente (0 = padrão de cada mundo)")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "benchmarks", "results"))
    a = ap.parse_args()
    global MODELS
    cal, ev = list(range(100, 120)), list(range(0, 20))
    L = ["# Benchmark dos modos de uso — SIMULADO", "",
         "> **Mundo sintético.** Nenhum provedor real foi chamado. Os números mostram o comportamento do método sob as",
         "> hipóteses declaradas em `scripts/modes_benchmark.py` — não são evidência de ganho com IAs reais.", "",
         f"Reproduzir: `python scripts/modes_benchmark.py` · calibração: sementes 100–119 · avaliação: sementes 0–19 · "
         f"6 categorias · {int(HARD_FRAC * 100)}% de tarefas difíceis para todos (erros correlacionados) · o usuário avalia 30% das respostas.", ""]
    out_json = {"simulated": True, "worlds": {}}
    for wname, (models, default_n) in WORLDS.items():
        MODELS = models
        n = a.tasks or default_n
        best = calibrate(cal, n)
        runs = [run_seed(s, n, best) for s in ev]
        names = list(runs[0])
        agg = {}
        for k in names:
            col = lambda f, k=k, runs=runs: [r[k][f] for r in runs]  # noqa: E731
            agg[k] = {f: (statistics.mean(col(f)), statistics.stdev(col(f))) for f in ("acc", "cost", "lat", "fail")}
            agg[k]["per_cat"] = [statistics.mean(r[k]["per_cat"][i] for r in runs) for i in range(len(CATS))]
        out_json["worlds"][wname] = {"tasks": n, "best_fixed_from_calibration": best, "aggregate": agg}
        L += [f"## Mundo “{wname}” — {n} tarefas por semente; melhor modelo fixo (calibração): **{best}**", "",
              "| modo | acurácia | custo/tarefa (US$) | latência/tarefa (s) | sem resposta |", "|---|---|---|---|---|"]
        for k in names:
            g = agg[k]
            L.append(f"| {k} | {g['acc'][0]:.3f} ± {g['acc'][1]:.3f} | {g['cost'][0]:.5f} | {g['lat'][0]:.2f} | {g['fail'][0]:.3%} |")
        L += ["", "| modo | " + " | ".join(CATS) + " |", "|---|" + "---|" * len(CATS)]
        for k in names:
            L.append(f"| {k} | " + " | ".join(f"{v:.2f}" for v in agg[k]["per_cat"]) + " |")
        L.append("")
    L += ["## Leitura honesta", "",
          "* **Mundo generalista** (um modelo é o melhor em tudo): nenhum roteamento supera o melhor modelo fixo — no",
          "  máximo empata, pagando a exploração. Ali o valor do MAESTRO é a consolidação (mais acurácia, 2,3× o custo)",
          "  e a resistência a falhas, não o roteamento.",
          "* **Por que o roteador ficava abaixo:** (1) na “equilibrada”, qualidade desconhecida contava igual para todos e",
          "  o custo desempatava, então o modelo barato vencia para sempre e os outros nunca eram observados; (2) com",
          "  exploração mínima, notas escassas (30% das respostas) e a normalização min-max transformavam diferenças",
          "  ínfimas em 0 contra 1, e as escolhas ficavam quase aleatórias.",
          "* **Mundo de especialistas** (o melhor modelo muda por categoria): o UCB passa o melhor modelo fixo, mas só",
          "  com horizonte longo e notas por categoria — aqui cada categoria é aprendida separadamente.",
          "* **Limitação do produto:** a plataforma acumula estatísticas **por modelo**, não por tipo de tarefa (exceto",
          "  por especialidades atribuídas pelo usuário). Logo, o ganho do mundo de especialistas ainda **não** está",
          "  disponível na plataforma. Classificação: PENDENTE.",
          "* Paralelo por maioria simples não supera o melhor modelo: votar com modelos piores dilui o melhor.",
          "* Para resultados reais, use `scripts/real_benchmark.py` (docs/BENCHMARK_MODOS.md) e publique-os separados."]
    os.makedirs(a.out, exist_ok=True)
    open(os.path.join(a.out, "MODES.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    json.dump(out_json,
              open(os.path.join(a.out, "modes.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
