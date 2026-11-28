"""The Intelligence Routing Challenge (seção 10 do documento-mestre).

Compara, sob condições controladas e com sementes fixas:

* ``single_model`` — A. um único especialista generalista resolve tudo;
* ``rule_based``   — B. tabela estática domínio -> especialista, configurada
  com o MELHOR mapeamento inicial verdadeiro (baseline forte, não espantalho);
* ``adaptive``     — C. maestro adaptativo, que começa sem nenhum conhecimento;
* ``oracle``       — referência teórica que conhece as confiabilidades reais
  a cada instante (limite superior; não é uma estratégia realizável).

Todas as estratégias recebem exatamente as mesmas tarefas, e o ruído de cada
especialista é função determinística da tarefa — comparações pareadas.

Uso::

    python -m maestro.benchmark --seeds 10 --out benchmarks/results
"""

from __future__ import annotations

import argparse
import json
import platform
import random
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Sequence

from . import __version__
from .coordinator import Coordinator
from .evaluation import mean_ci95, summarize
from .routing import AdaptiveRouter, FixedRouter, Router, RuleBasedRouter
from .specialists import SimulatedSpecialist, Specialist
from .tasks import make_task
from .types import Outcome, Task

COST_WEIGHT = 0.05
LATENCY_WEIGHT = 0.1
KNOWN_CATEGORIES = ["math.arith", "math.sort", "text.reverse", "text.upper", "logic.bool"]


def default_roster(seed: int, failure_rate: float = 0.0) -> list[SimulatedSpecialist]:
    """Quatro especialistas simulados com perfis heterogêneos."""
    return [
        SimulatedSpecialist("math_expert", ("math",), {"math": 0.97}, cost=1.0, latency=0.2, failure_rate=failure_rate, seed=seed),
        SimulatedSpecialist("text_expert", ("text",), {"text": 0.95}, cost=1.0, latency=0.2, failure_rate=failure_rate, seed=seed),
        SimulatedSpecialist("logic_expert", ("logic",), {"logic": 0.96}, cost=0.8, latency=0.15, failure_rate=failure_rate, seed=seed),
        SimulatedSpecialist("generalist", ("*",), {"*": 0.80}, cost=3.0, latency=0.8, failure_rate=failure_rate, seed=seed),
    ]


@dataclass
class DriftEvent:
    step: int
    specialist: str
    key: str
    reliability: float


@dataclass
class Scenario:
    name: str
    description: str
    n_tasks: int
    drift: list[DriftEvent] = field(default_factory=list)
    novel_category: str | None = None
    novel_from: int | None = None
    failure_rate: float = 0.0
    max_attempts: int = 1


SCENARIOS: dict[str, Scenario] = {
    "stationary": Scenario(
        "stationary",
        "Distribuição fixa de tarefas; perfis dos especialistas não mudam.",
        n_tasks=600,
    ),
    "drift": Scenario(
        "drift",
        "No passo 300 o text_expert sofre regressão (acerto 0.95 -> 0.30).",
        n_tasks=900,
        drift=[DriftEvent(300, "text_expert", "text", 0.30)],
    ),
    "novel": Scenario(
        "novel",
        "A partir do passo 400 surge uma categoria inédita (text.vowels).",
        n_tasks=600,
        novel_category="text.vowels",
        novel_from=400,
    ),
    "faults": Scenario(
        "faults",
        "Cada chamada tem 10% de falha (exceção); até 2 tentativas por tarefa.",
        n_tasks=600,
        failure_rate=0.10,
        max_attempts=2,
    ),
}


class OracleRouter(Router):
    """Limite superior: conhece a confiabilidade verdadeira e atual."""

    name = "oracle"

    def __init__(self, cost_weight: float = COST_WEIGHT, latency_weight: float = LATENCY_WEIGHT):
        self.cw, self.lw = cost_weight, latency_weight

    def select(self, task, candidates):
        scores = {
            c.name: c.reliability_for(task.category) - self.cw * c.nominal_cost - self.lw * c.nominal_latency
            for c in candidates
            if isinstance(c, SimulatedSpecialist)
        }
        if not scores:
            return None, {}
        return max(scores, key=lambda k: (scores[k], k)), scores


STRATEGIES: dict[str, Callable[[int], Router]] = {
    "single_model": lambda seed: FixedRouter("generalist"),
    "rule_based": lambda seed: RuleBasedRouter(
        {"math": "math_expert", "text": "text_expert", "logic": "logic_expert"}, default="generalist"
    ),
    "adaptive": lambda seed: AdaptiveRouter(cost_weight=COST_WEIGHT, latency_weight=LATENCY_WEIGHT, seed=seed),
    "oracle": lambda seed: OracleRouter(),
}


def task_stream(scenario: Scenario, seed: int) -> list[Task]:
    rng = random.Random(f"tasks|{scenario.name}|{seed}")
    tasks = []
    for t in range(scenario.n_tasks):
        cats = list(KNOWN_CATEGORIES)
        if scenario.novel_category and scenario.novel_from is not None and t >= scenario.novel_from:
            cats.append(scenario.novel_category)
        tasks.append(make_task(rng.choice(cats), rng, f"{scenario.name}-{seed}-{t}"))
    return tasks


def run_once(scenario: Scenario, strategy: str, seed: int, factory: Callable[[int], Router] | None = None) -> dict:
    roster = default_roster(seed, scenario.failure_rate)
    by_name = {s.name: s for s in roster}
    router = (factory or STRATEGIES[strategy])(seed)
    coord = Coordinator(roster, router, max_attempts=scenario.max_attempts, run_id=f"{scenario.name}/{strategy}/{seed}",
                        retry_on="error")
    drift = sorted(scenario.drift, key=lambda d: d.step)
    outcomes: list[Outcome] = []
    for t, task in enumerate(task_stream(scenario, seed)):
        while drift and drift[0].step == t:
            ev = drift.pop(0)
            by_name[ev.specialist].set_reliability(ev.key, ev.reliability)
        outcomes.append(coord.run(task))

    result = {"overall": summarize(outcomes, COST_WEIGHT, LATENCY_WEIGHT)}
    if scenario.drift:
        start = min(d.step for d in scenario.drift)
        result["pre_drift"] = summarize(outcomes[:start], COST_WEIGHT, LATENCY_WEIGHT)
        result["post_drift"] = summarize(outcomes[start:], COST_WEIGHT, LATENCY_WEIGHT)
        result["post_drift_affected"] = summarize(
            [o for o in outcomes[start:] if o.category.startswith("text")], COST_WEIGHT, LATENCY_WEIGHT
        )
    if scenario.novel_category:
        result["novel_only"] = summarize(
            [o for o in outcomes if o.category == scenario.novel_category], COST_WEIGHT, LATENCY_WEIGHT
        )
    return result


def run_challenge(seeds: Sequence[int], scenarios: Sequence[str] | None = None, strategies: Sequence[str] | None = None) -> dict:
    scenarios = list(scenarios or SCENARIOS)
    strategies = list(strategies or STRATEGIES)
    out: dict = {
        "meta": {
            "maestro_version": __version__,
            "python": platform.python_version(),
            "seeds": list(seeds),
            "cost_weight": COST_WEIGHT,
            "latency_weight": LATENCY_WEIGHT,
            "roster": [
                {"name": s.name, "domains": s.domains, "cost": s.nominal_cost, "latency": s.nominal_latency,
                 "reliability": s._reliability}
                for s in default_roster(0)
            ],
            "scenarios": {k: asdict(SCENARIOS[k]) for k in scenarios},
        },
        "results": {},
    }
    for sc in scenarios:
        out["results"][sc] = {}
        for st in strategies:
            runs = [run_once(SCENARIOS[sc], st, s) for s in seeds]
            agg: dict = {}
            for section in runs[0]:
                agg[section] = {}
                for metric in runs[0][section]:
                    if metric == "n":
                        agg[section]["n"] = runs[0][section]["n"]
                        continue
                    m, ci = mean_ci95([r[section][metric] for r in runs])
                    agg[section][metric] = {"mean": m, "ci95": ci}
            out["results"][sc][st] = {"aggregate": agg, "per_seed": runs}
        if "adaptive" in strategies and "rule_based" in strategies:
            out["results"][sc]["paired_adaptive_minus_rule_based"] = _paired(out["results"][sc], "adaptive", "rule_based")
    return out


def _paired(res: dict, a: str, b: str) -> dict:
    diffs = {}
    for metric in ("accuracy", "cost_per_task", "mean_latency", "utility"):
        xs = [ra["overall"][metric] - rb["overall"][metric] for ra, rb in zip(res[a]["per_seed"], res[b]["per_seed"])]
        m, ci = mean_ci95(xs)
        diffs[metric] = {"mean": m, "ci95": ci}
    return diffs


ABLATION_DISCOUNTS = (0.90, 0.95, 0.98, 1.0)


def run_ablation(seeds: Sequence[int], scenarios: Sequence[str] = ("stationary", "drift")) -> dict:
    """Sensibilidade do roteador adaptativo ao fator de desconto γ.

    γ = 0.98 é o valor padrão, escolhido a priori (janela efetiva ~50) e NÃO
    ajustado a partir destes resultados. A tabela existe para tornar visível
    o compromisso estabilidade × reatividade.
    """
    out: dict = {}
    for sc in scenarios:
        out[sc] = {}
        for g in ABLATION_DISCOUNTS:
            fac = lambda seed, g=g: AdaptiveRouter(COST_WEIGHT, LATENCY_WEIGHT, discount=g, seed=seed)
            runs = [run_once(SCENARIOS[sc], "adaptive", s, fac) for s in seeds]
            out[sc][str(g)] = {
                m: dict(zip(("mean", "ci95"), mean_ci95([r["overall"][m] for r in runs])))
                for m in ("accuracy", "cost_per_task", "utility")
            }
    return out


def ablation_markdown(abl: dict) -> str:
    lines = ["## Sensibilidade: fator de desconto γ do roteador adaptativo", "",
             "γ = 0.98 é o padrão escolhido a priori; esta tabela não foi usada para ajustá-lo.", ""]
    for sc, rows in abl.items():
        lines += [f"### `{sc}`", "", "| γ | accuracy | cost_per_task | utility |", "|---|---|---|---|"]
        for g, r in rows.items():
            lines.append(f"| {g} | {_fmt(r['accuracy'])} | {_fmt(r['cost_per_task'])} | {_fmt(r['utility'])} |")
        lines.append("")
    return "\n".join(lines)


def _fmt(cell: dict, digits: int = 3) -> str:
    ci = cell["ci95"]
    return f"{cell['mean']:.{digits}f} ± {ci:.{digits}f}" if ci == ci else f"{cell['mean']:.{digits}f}"


def to_markdown(results: dict) -> str:
    meta = results["meta"]
    lines = [
        "# Resultados — The Intelligence Routing Challenge",
        "",
        f"Gerado automaticamente por `python -m maestro.benchmark` (maestro {meta['maestro_version']}, "
        f"Python {meta['python']}, {len(meta['seeds'])} sementes: {meta['seeds'][0]}..{meta['seeds'][-1]}).",
        "",
        "Valores: média ± meia-largura do IC 95% (t de Student) entre sementes. "
        f"Utilidade = acurácia − {meta['cost_weight']}·custo − {meta['latency_weight']}·latência.",
        "",
        "**Atenção:** os especialistas são simulados (solucionadores corretos + ruído calibrado). "
        "Estes números medem algoritmos de roteamento sob condições controladas, não a inteligência de modelos reais.",
        "",
    ]
    cols = ["accuracy", "cost_per_task", "mean_latency", "utility", "error_rate", "routing_overhead_us"]
    for sc, res in results["results"].items():
        lines += [f"## Cenário `{sc}`", "", meta["scenarios"][sc]["description"], ""]
        sections = [s for s in next(iter(v for k, v in res.items() if k != "paired_adaptive_minus_rule_based"))["aggregate"]]
        for section in sections:
            lines += [f"### {section}", "", "| estratégia | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
            for st, data in res.items():
                if st == "paired_adaptive_minus_rule_based":
                    continue
                agg = data["aggregate"][section]
                lines.append(f"| {st} | " + " | ".join(_fmt(agg[c], 1 if c == "routing_overhead_us" else 3) for c in cols) + " |")
            lines.append("")
        if "paired_adaptive_minus_rule_based" in res:
            p = res["paired_adaptive_minus_rule_based"]
            lines += ["Diferença pareada (adaptive − rule_based), geral: " +
                      ", ".join(f"{k} {_fmt(v)}" for k, v in p.items()), ""]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="The Intelligence Routing Challenge")
    ap.add_argument("--seeds", type=int, default=10, help="número de sementes (0..N-1)")
    ap.add_argument("--scenarios", nargs="*", default=None, choices=list(SCENARIOS))
    ap.add_argument("--out", type=Path, default=None, help="diretório para results.json e RESULTS.md")
    ap.add_argument("--ablation", action="store_true", help="inclui sensibilidade ao fator de desconto γ")
    args = ap.parse_args(argv)
    results = run_challenge(range(args.seeds), args.scenarios)
    md = to_markdown(results)
    if args.ablation:
        results["ablation_discount"] = run_ablation(range(args.seeds))
        md += "\n" + ablation_markdown(results["ablation_discount"])
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False))
        (args.out / "RESULTS.md").write_text(md + "\n")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
