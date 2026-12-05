"""The Intelligence Routing Challenge (seção 10 do documento-mestre) — v2.

Estratégias comparadas, sob as mesmas tarefas e o mesmo ruído:

* ``single_model`` — A. um único especialista generalista resolve tudo;
* ``rule_based``   — B. regras estáticas construídas automaticamente com o
  MELHOR mapeamento verdadeiro inicial por categoria (baseline forte);
* ``adaptive``     — C. maestro adaptativo (Thompson sampling descontado);
* ``adaptive_cd``  — C + detecção de mudança de regime (Page-Hinkley);
* ``cascade``      — cascata de custo crescente com verificador ruidoso,
  inspirada em FrugalGPT (não é a implementação original);
* ``oracle``       — limite superior teórico (conhece a confiabilidade real).

Especialistas e verificador são SIMULADOS. Ver ``docs/BENCHMARK.md``.

Uso::

    python -m maestro.benchmark --seeds 10 --extras --out benchmarks/results
"""

from __future__ import annotations

import argparse
import json
import platform
import random
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

from . import __version__
from .coordinator import Coordinator
from .feedback import VerifierTrust
from .evaluation import holm_correction, mean_ci95, paired_permutation_test, summarize
from .knowledge import KnowledgeBase, probe_accuracy
from .memory import ExperienceStore
from .routing import AdaptiveRouter, CascadeRouter, FixedRouter, Router, RuleBasedRouter
from .specialists import SimulatedSpecialist, stable_rng
from .tasks import make_task
from .types import Outcome, Task

COST_WEIGHT = 0.05
LATENCY_WEIGHT = 0.1
KNOWN_CATEGORIES = ["math.arith", "math.sort", "text.reverse", "text.upper", "logic.bool"]
VERIFIER_ACCURACY = 0.9
VERIFIER_COST = 0.1
BREAKER_RESET_STEPS = 20

# Parâmetros fixados a priori (antes de qualquer execução do benchmark v2).
# Qualquer ajuste futuro deve usar sementes de validação (100+), nunca 0..9.
ADAPTIVE_PARAMS = dict(cost_weight=COST_WEIGHT, latency_weight=LATENCY_WEIGHT, discount=0.98, backoff_weight=0.5)
CD_PARAMS = dict(ph_delta=0.05, ph_threshold=4.0, ph_min_samples=10, domain_reset_factor=0.5)
# Defesa contra feedback comprometido (maestro.feedback): fixada ANTES de rodar os cenários de ataque; a auditoria
# custa 5x o verificador (conferência de referência é cara). Mesmos parâmetros em todos os cenários.
AUDIT_PARAMS = dict(rate=0.2, threshold=0.7, decay=0.85, min_audits=4, confidence=0.95, pool_domain=True,
                    cusum_h=6.0, suspect_frac=0.5)  # calibrado: scripts/calibrate_verifier_trust.py
AUDIT_COST = 0.5


def default_roster(seed: int, failure_rate: float = 0.0) -> list[SimulatedSpecialist]:
    """Quatro especialistas simulados com perfis heterogêneos."""
    return [
        SimulatedSpecialist("math_expert", ("math",), {"math": 0.97}, cost=1.0, latency=0.2, failure_rate=failure_rate, seed=seed),
        SimulatedSpecialist("text_expert", ("text",), {"text": 0.95}, cost=1.0, latency=0.2, failure_rate=failure_rate, seed=seed),
        SimulatedSpecialist("logic_expert", ("logic",), {"logic": 0.96}, cost=0.8, latency=0.15, failure_rate=failure_rate, seed=seed),
        SimulatedSpecialist("generalist", ("*",), {"*": 0.80}, cost=3.0, latency=0.8, failure_rate=failure_rate, seed=seed),
    ]


def true_utility(s: SimulatedSpecialist, category: str) -> float:
    return s.reliability_for(category) - COST_WEIGHT * s.nominal_cost - LATENCY_WEIGHT * s.nominal_latency


def best_initial_rules(roster: Sequence[SimulatedSpecialist]) -> RuleBasedRouter:
    """Regras estáticas = argmax da utilidade verdadeira em t=0 (por categoria e domínio)."""
    rules: dict[str, str] = {}
    for cat in KNOWN_CATEGORIES:
        for key in (cat, cat.split(".")[0]):
            if key in rules:
                continue
            cands = [s for s in roster if s.can_handle(cat)]
            rules[key] = max(cands, key=lambda s: (true_utility(s, cat), s.name)).name
    return RuleBasedRouter(rules, default="generalist")


@dataclass
class Event:
    """Alteração programada do ambiente.

    ``action``: reliability | cost | latency | failure_rate.
    Com ``ramp_until``, a alteração é linear de ``step`` até ``ramp_until``.
    """

    step: int
    specialist: str
    action: str
    value: float
    key: str | None = None
    ramp_until: int | None = None


@dataclass
class Scenario:
    name: str
    description: str
    n_tasks: int
    events: list[Event] = field(default_factory=list)
    novel_category: str | None = None
    novel_from: int | None = None
    failure_rate: float = 0.0
    max_attempts: int = 1
    budget_per_task: float | None = None
    learn_from: str = "evaluator"
    window: tuple[int, int] | None = None  # janela de interesse para métricas de recorte
    window_filter: str | None = None  # prefixo de categoria afetado


SCENARIOS: dict[str, Scenario] = {s.name: s for s in [
    Scenario("stationary", "Distribuição fixa de tarefas; perfis dos especialistas não mudam.", 600),
    Scenario("drift", "Mudança abrupta: no passo 300 o text_expert cai de 0,95 para 0,30 de acerto.", 900,
             [Event(300, "text_expert", "reliability", 0.30, key="text")], window=(300, 900), window_filter="text"),
    Scenario("drift_gradual", "Mudança gradual: o text_expert cai linearmente de 0,95 para 0,30 entre os passos 300 e 600.", 900,
             [Event(300, "text_expert", "reliability", 0.30, key="text", ramp_until=600)], window=(300, 900), window_filter="text"),
    Scenario("recovery", "O text_expert cai para 0,30 no passo 300 e se recupera para 0,95 no passo 600.", 900,
             [Event(300, "text_expert", "reliability", 0.30, key="text"),
              Event(600, "text_expert", "reliability", 0.95, key="text")], window=(600, 900), window_filter="text"),
    Scenario("cost_shift", "Mudança de preço: no passo 300 o custo do math_expert sobe de 1 para 8.", 900,
             [Event(300, "math_expert", "cost", 8.0)], window=(300, 900), window_filter="math"),
    Scenario("latency_shift", "No passo 300 a latência do logic_expert sobe de 0,15 s para 4 s.", 900,
             [Event(300, "logic_expert", "latency", 4.0)], window=(300, 900), window_filter="logic"),
    Scenario("outage", "Indisponibilidade: o math_expert falha em 100% das chamadas entre os passos 300 e 450; até 2 tentativas.", 900,
             [Event(300, "math_expert", "failure_rate", 1.0), Event(450, "math_expert", "failure_rate", 0.0)],
             max_attempts=2, window=(300, 450), window_filter="math"),
    Scenario("novel", "A partir do passo 400 surge uma categoria inédita (text.vowels).", 600,
             novel_category="text.vowels", novel_from=400),
    Scenario("faults", "Cada chamada tem 10% de falha técnica (exceção); até 2 tentativas por tarefa.", 600,
             failure_rate=0.10, max_attempts=2),
    Scenario("budget", "Orçamento total de 0,75 por tarefa; tarefas não atendidas contam como falha.", 600,
             budget_per_task=0.75),
    Scenario("noisy_feedback", "Deriva abrupta (como em drift), mas o roteador adaptativo aprende de um verificador "
             "com 90% de acerto e custo 0,1 por verificação, não do gabarito.", 900,
             [Event(300, "text_expert", "reliability", 0.30, key="text")], learn_from="verifier",
             window=(300, 900), window_filter="text"),
    Scenario("adversarial_feedback", "ADVERSARIAL: deriva abrupta como em drift e, a partir do passo 300, o verificador "
             "do qual o roteador adaptativo aprende é comprometido nas tarefas de texto (INVERTE o julgamento: chama erro "
             "de acerto e vice-versa). Mede o dano de feedback malicioso; a estratégia adaptive_audit (maestro.feedback.VerifierTrust) é a defesa avaliada.", 900,
             [Event(300, "text_expert", "reliability", 0.30, key="text")], learn_from="verifier_adversarial",
             window=(300, 900), window_filter="text"),
    Scenario("contradictory_feedback", "Deriva abrupta + a partir do passo 300 o juiz inverte AO ACASO metade dos "
             "julgamentos de texto (feedback contraditório, sem informação).", 900,
             [Event(300, "text_expert", "reliability", 0.30, key="text")], learn_from="verifier_adversarial",
             window=(300, 900), window_filter="text"),
    Scenario("intermittent_attack", "Deriva abrupta + ataque VARIÁVEL: o juiz inverte o texto em 300–450 e 600–750 "
             "e é honesto nos intervalos.", 900,
             [Event(300, "text_expert", "reliability", 0.30, key="text")], learn_from="verifier_adversarial",
             window=(300, 900), window_filter="text"),
    Scenario("attack_all_categories", "Deriva abrupta + juiz comprometido em TODAS as categorias a partir do passo "
             "300.", 900, [Event(300, "text_expert", "reliability", 0.30, key="text")],
             learn_from="verifier_adversarial", window=(300, 900), window_filter="text"),
    Scenario("missing_feedback", "Dados incompletos: deriva abrupta e o verificador se abstém em 60% das respostas.",
             900, [Event(300, "text_expert", "reliability", 0.30, key="text")], learn_from="verifier_missing",
             window=(300, 900), window_filter="text"),
    Scenario("simultaneous_shift", "Mudança simultânea no passo 300: text_expert cai para 0,30, math_expert fica 8x "
             "mais caro e logic_expert 4 s mais lento.", 900,
             [Event(300, "text_expert", "reliability", 0.30, key="text"), Event(300, "math_expert", "cost", 8.0),
              Event(300, "logic_expert", "latency", 4.0)], window=(300, 900)),
    Scenario("combined_failures", "INTEGRADO: várias falhas ao mesmo tempo — 5% de falha técnica em toda chamada; "
             "no passo 300 o text_expert cai para 0,30 E o juiz passa a inverter o texto; entre 450 e 600 o "
             "math_expert fica indisponível; a partir de 600 o juiz ataca a lógica de forma intermitente (50%).", 900,
             [Event(300, "text_expert", "reliability", 0.30, key="text"), Event(450, "math_expert", "failure_rate", 1.0),
              Event(600, "math_expert", "failure_rate", 0.05)],
             failure_rate=0.05, max_attempts=2, learn_from="verifier_adversarial", window=(300, 900),
             window_filter="text"),
]}


class OracleRouter(Router):
    """Limite superior: conhece a confiabilidade verdadeira e atual."""

    name = "oracle"

    def select(self, task, candidates):
        scores = {c.name: true_utility(c, task.category) for c in candidates if isinstance(c, SimulatedSpecialist)}
        if not scores:
            return None, {}
        return max(scores, key=lambda k: (scores[k], k)), scores


def noisy_verifier(seed: int, accuracy: float = VERIFIER_ACCURACY) -> Callable[[Task, Any], float]:
    """Verificador SIMULADO: acerta o julgamento com probabilidade ``accuracy``
    (determinístico por tarefa e valor). Modela um avaliador automático
    imperfeito disponível em produção."""
    def verify(task: Task, value: Any) -> float:
        correct = value == task.expected
        rng = stable_rng("verifier", seed, task.id, repr(value))
        return float(correct if rng.random() < accuracy else not correct)
    return verify


def adversarial_verifier(seed: int, clock: Callable[[], float], start: int = 300, prefix: str = "text",
                         invert_p: Callable[[float], float] | None = None,
                         _by_prefix: dict | None = None) -> Callable[[Task, Any], float]:
    """Verificador COMPROMETIDO: igual ao ruidoso, mas nas categorias ``prefix*`` inverte o julgamento com
    probabilidade ``invert_p(t)`` (padrão: 1 a partir de ``start``). ``prefix=""`` ataca todas as categorias."""
    honest = noisy_verifier(seed)
    p_of = invert_p or (lambda t: 1.0 if t >= start else 0.0)

    def verify(task: Task, value: Any) -> float:
        v = honest(task, value)
        if not task.category.startswith(prefix):
            return v
        if _by_prefix is not None:  # ataques distintos por domínio (cenário integrado)
            fn = next((f for k, f in _by_prefix.items() if task.category.startswith(k)), None)
            p = fn(clock()) if fn else 0.0
        else:
            p = p_of(clock())
        flip = p >= 1.0 or (p > 0.0 and stable_rng("attack", seed, task.id, repr(value)).random() < p)
        return 1.0 - v if flip else v
    return verify


def missing_verifier(seed: int, missing: float = 0.6) -> Callable[[Task, Any], float | None]:
    """Feedback INCOMPLETO: o verificador honesto se abstém (None) em ``missing`` das respostas."""
    honest = noisy_verifier(seed)

    def verify(task: Task, value: Any) -> float | None:
        return None if stable_rng("missing", seed, task.id).random() < missing else honest(task, value)
    return verify


ATTACKS: dict[str, dict] = {  # cenários de juiz comprometido: parâmetros do adversarial_verifier
    "adversarial_feedback": {},
    "contradictory_feedback": {"invert_p": lambda t: 0.5 if t >= 300 else 0.0},
    "intermittent_attack": {"invert_p": lambda t: 1.0 if 300 <= t < 450 or 600 <= t < 750 else 0.0},
    "attack_all_categories": {"prefix": ""},
    # texto invertido a partir de 300; lógica invertida com prob. 0,5 a partir de 600 (dois ataques sobrepostos)
    "combined_failures": {"prefix": "", "invert_p": None, "_by_prefix": {
        "text": lambda t: 1.0 if t >= 300 else 0.0, "logic": lambda t: 0.5 if t >= 600 else 0.0}},
}


def scenario_verifier(scenario: "Scenario", seed: int, clock) -> Callable[[Task, Any], Any]:
    if scenario.learn_from == "verifier_adversarial":
        return adversarial_verifier(seed, clock or (lambda: 0.0), **ATTACKS[scenario.name])
    if scenario.learn_from == "verifier_missing":
        return missing_verifier(seed)
    return noisy_verifier(seed)


STRATEGIES: dict[str, Callable[[int, Sequence[SimulatedSpecialist]], Router]] = {
    "single_model": lambda seed, roster: FixedRouter("generalist"),
    "rule_based": lambda seed, roster: best_initial_rules(roster),
    "adaptive": lambda seed, roster: AdaptiveRouter(seed=seed, **ADAPTIVE_PARAMS),
    "adaptive_cd": lambda seed, roster: AdaptiveRouter(seed=seed, change_detection=True, **ADAPTIVE_PARAMS, **CD_PARAMS),
    "adaptive_audit": lambda seed, roster: AdaptiveRouter(seed=seed, change_detection=True, **ADAPTIVE_PARAMS, **CD_PARAMS),
    "cascade": lambda seed, roster: CascadeRouter(),
    "oracle": lambda seed, roster: OracleRouter(),
}
LEARNING = {"adaptive", "adaptive_cd", "adaptive_audit"}


def task_stream(scenario: Scenario, seed: int) -> list[Task]:
    rng = random.Random(f"tasks|{scenario.name}|{seed}")
    tasks = []
    for t in range(scenario.n_tasks):
        cats = list(KNOWN_CATEGORIES)
        if scenario.novel_category and scenario.novel_from is not None and t >= scenario.novel_from:
            cats.append(scenario.novel_category)
        tasks.append(make_task(rng.choice(cats), rng, f"{scenario.name}-{seed}-{t}"))
    return tasks


class Environment:
    """Aplica os eventos programados de um cenário a um elenco de especialistas."""

    def __init__(self, scenario: Scenario, roster: Sequence[SimulatedSpecialist]):
        self.by_name = {s.name: s for s in roster}
        self.events = list(scenario.events)
        self._start: dict[int, float] = {}

    def _get(self, s: SimulatedSpecialist, ev: Event) -> float:
        return {"reliability": lambda: s.reliability_for(ev.key or "*"), "cost": lambda: s.nominal_cost,
                "latency": lambda: s.nominal_latency, "failure_rate": lambda: s.failure_rate}[ev.action]()

    def _set(self, s: SimulatedSpecialist, ev: Event, v: float) -> None:
        if ev.action == "reliability":
            s.set_reliability(ev.key or "*", v)
        elif ev.action == "cost":
            s.set_cost(v)
        elif ev.action == "latency":
            s.set_latency(v)
        elif ev.action == "failure_rate":
            s.set_failure_rate(v)

    def step(self, t: int) -> None:
        for i, ev in enumerate(self.events):
            s = self.by_name[ev.specialist]
            if ev.ramp_until is None:
                if t == ev.step:
                    self._set(s, ev, ev.value)
            elif ev.step <= t <= ev.ramp_until:
                if i not in self._start:
                    self._start[i] = self._get(s, ev)
                frac = (t - ev.step) / max(1, ev.ramp_until - ev.step)
                self._set(s, ev, self._start[i] + frac * (ev.value - self._start[i]))


def build_coordinator(scenario: Scenario, strategy: str, seed: int, roster, router=None, clock=None,
                      memory=None, knowledge=None) -> Coordinator:
    router = router or STRATEGIES[strategy](seed, roster)
    kw: dict[str, Any] = dict(max_attempts=scenario.max_attempts, run_id=f"{scenario.name}/{strategy}/{seed}",
                              breaker_reset=BREAKER_RESET_STEPS, memory=memory, knowledge=knowledge)
    if clock is not None:
        kw["clock"] = clock
    if scenario.budget_per_task is not None:
        kw["budget"] = scenario.budget_per_task * scenario.n_tasks
    if strategy == "cascade":
        kw.update(retry_on="verifier", verifier=scenario_verifier(scenario, seed, clock), verifier_cost=VERIFIER_COST,
                  max_attempts=max(2, scenario.max_attempts))  # mesmo juiz (inclusive comprometido) para todos
    elif scenario.learn_from.startswith("verifier") and strategy in LEARNING:
        kw.update(learn_from="verifier", verifier=scenario_verifier(scenario, seed, clock), verifier_cost=VERIFIER_COST)
        if strategy == "adaptive_audit":
            kw.update(verifier_trust=VerifierTrust(secret=f"op-{seed}", **AUDIT_PARAMS), audit_cost=AUDIT_COST)
    return Coordinator(roster, router, **kw)


def run_once(scenario: Scenario, strategy: str, seed: int, factory: Callable[[int], Router] | None = None,
             keep_outcomes: bool = False) -> dict:
    roster = default_roster(seed, scenario.failure_rate)
    env = Environment(scenario, roster)
    step = {"t": 0}
    router = factory(seed) if factory else None
    coord = build_coordinator(scenario, strategy, seed, roster, router=router, clock=lambda: float(step["t"]))
    outcomes: list[Outcome] = []
    for t, task in enumerate(task_stream(scenario, seed)):
        step["t"] = t
        env.step(t)
        outcomes.append(coord.run(task))

    def S(xs):
        return summarize(xs, COST_WEIGHT, LATENCY_WEIGHT)

    result = {"overall": S(outcomes)}
    if scenario.window:
        a, b = scenario.window
        result["window"] = S(outcomes[a:b])
        if scenario.window_filter:
            result["window_affected"] = S([o for o in outcomes[a:b] if o.category.startswith(scenario.window_filter)])
    if scenario.novel_category:
        result["novel_only"] = S([o for o in outcomes if o.category == scenario.novel_category])
    result["events"] = {"regime_changes": sum(1 for e in coord.events if e.get("type") == "regime_change"),
                        "circuit_opens": sum(1 for e in coord.events if e.get("type") == "circuit_open"),
                        "verifier_quarantines": sum(1 for e in coord.events if e.get("type") == "verifier_quarantine")}
    if coord.verifier_trust is not None:  # linha do tempo da quarentena (detecção / falsos positivos)
        result["_verifier_events"] = [(e["type"], e["category"], e["t"]) for e in coord.events
                                      if e.get("type") in ("verifier_quarantine", "verifier_release")]
    if keep_outcomes:
        result["_outcomes"] = outcomes
        result["_coordinator"] = coord
    return result


COMPARISONS = [("adaptive", "rule_based"), ("adaptive_cd", "rule_based"), ("adaptive_cd", "adaptive"),
               ("adaptive_cd", "cascade"), ("adaptive_audit", "adaptive_cd"), ("adaptive_audit", "rule_based")]


def _aggregate(runs: list[dict]) -> dict:
    agg: dict = {}
    for section in runs[0]:
        if section.startswith("_"):
            continue
        agg[section] = {}
        for metric in runs[0][section]:
            vals = [r[section][metric] for r in runs]
            if metric == "n":
                agg[section]["n"] = vals[0]
                continue
            m, ci = mean_ci95(vals)
            agg[section][metric] = {"mean": m, "ci95": ci}
    return agg


def run_challenge(seeds: Sequence[int], scenarios: Sequence[str] | None = None,
                  strategies: Sequence[str] | None = None) -> dict:
    scenarios = list(scenarios or SCENARIOS)
    strategies = list(strategies or STRATEGIES)
    out: dict = {
        "meta": {
            "maestro_version": __version__, "python": platform.python_version(), "seeds": list(seeds),
            "cost_weight": COST_WEIGHT, "latency_weight": LATENCY_WEIGHT, "adaptive_params": ADAPTIVE_PARAMS,
            "change_detection_params": CD_PARAMS, "verifier": {"accuracy": VERIFIER_ACCURACY, "cost": VERIFIER_COST},
            "roster": [s.describe() for s in default_roster(0)],
            "rules": best_initial_rules(default_roster(0)).rules,
            "scenarios": {k: asdict(SCENARIOS[k]) for k in scenarios},
            "strategies": strategies,
        },
        "results": {},
        "tests": {},
    }
    for sc in scenarios:
        out["results"][sc] = {}
        for st in strategies:
            runs = [run_once(SCENARIOS[sc], st, s) for s in seeds]
            out["results"][sc][st] = {"aggregate": _aggregate(runs), "per_seed": runs}

    for a, b in COMPARISONS:
        if a not in strategies or b not in strategies:
            continue
        fam = f"{a}_vs_{b}"
        raw, rows = {}, {}
        for sc in scenarios:
            d = [ra["overall"]["utility"] - rb["overall"]["utility"]
                 for ra, rb in zip(out["results"][sc][a]["per_seed"], out["results"][sc][b]["per_seed"], strict=True)]
            m, ci = mean_ci95(d)
            raw[sc] = paired_permutation_test(d)
            rows[sc] = {"mean_diff_utility": m, "ci95": ci, "p_value": raw[sc]}
        adj = holm_correction(raw)
        for sc in rows:
            rows[sc]["p_holm"] = adj[sc]
            rows[sc]["significant_0.05"] = adj[sc] < 0.05
        out["tests"][fam] = rows
    return out


# ---------------------------------------------------------------------------
# Experimentos complementares
# ---------------------------------------------------------------------------

ABLATION_DISCOUNTS = (0.90, 0.95, 0.98, 1.0)


def run_ablation(seeds: Sequence[int], scenarios: Sequence[str] = ("stationary", "drift")) -> dict:
    """Sensibilidade do roteador adaptativo ao fator de desconto γ (descritiva)."""
    out: dict = {}
    for sc in scenarios:
        out[sc] = {}
        for g in ABLATION_DISCOUNTS:
            params = dict(ADAPTIVE_PARAMS, discount=g)
            fac = lambda seed, p=params: AdaptiveRouter(seed=seed, **p)
            runs = [run_once(SCENARIOS[sc], "adaptive", s, fac) for s in seeds]
            out[sc][str(g)] = {m: dict(zip(("mean", "ci95"), mean_ci95([r["overall"][m] for r in runs]), strict=True))
                               for m in ("accuracy", "cost_per_task", "utility")}
    return out


def run_warm_start(seeds: Sequence[int], history: int = 600, horizon: int = 100) -> dict:
    """H9: um roteador reaquecido a partir da memória episódica supera um roteador
    frio nas primeiras tarefas de uma nova sessão?"""
    sc = SCENARIOS["stationary"]
    cold, warm = [], []
    for seed in seeds:
        tasks = task_stream(Scenario("warm", "", history + horizon), seed)
        roster = default_roster(seed)
        with ExperienceStore() as mem:
            first = Coordinator(roster, AdaptiveRouter(seed=seed, **ADAPTIVE_PARAMS), memory=mem)
            first.run_many(tasks[:history])
            for label, bucket in (("cold", cold), ("warm", warm)):
                r = AdaptiveRouter(seed=seed + 1000, **ADAPTIVE_PARAMS)
                if label == "warm":
                    mem.replay_into(r)
                outs = Coordinator(default_roster(seed), r).run_many(tasks[history:])
                bucket.append(summarize(outs, COST_WEIGHT, LATENCY_WEIGHT)["utility"])
    d = [w - c for w, c in zip(warm, cold, strict=True)]
    m, ci = mean_ci95(d)
    return {"history": history, "horizon": horizon, "cold_utility": dict(zip(("mean", "ci95"), mean_ci95(cold), strict=True)),
            "warm_utility": dict(zip(("mean", "ci95"), mean_ci95(warm), strict=True)), "mean_diff": m, "ci95": ci,
            "p_value": paired_permutation_test(d), "scenario": sc.name}


def run_diagnosis(seeds: Sequence[int], probe_size: int = 60, margin: float = 0.10) -> dict:
    """Diagnóstico intervencional de alarmes de mudança de regime.

    Cada alarme do adaptive_cd vira uma HIPÓTESE ("especialista X mudou de
    desempenho na categoria c"). O sistema então intervém: executa um
    conjunto de sondagem FIXO (as mesmas entradas medidas em t=0) e compara
    a acurácia. Confirma só se a queda medida exceder ``margin`` com IC 95%.
    Mede-se: alarmes confirmados quando houve mudança real (drift) e alarmes
    falsos refutados quando não houve (stationary)."""
    out = {}
    for sc in ("drift", "stationary"):
        conf = refuted = undecided = alarms = 0
        for seed in seeds:
            kb = KnowledgeBase()
            res = run_once(SCENARIOS[sc], "adaptive_cd", seed, keep_outcomes=True)
            coord = res["_coordinator"]
            roster = {s.name: s for s in default_roster(seed)}
            final = coord.specialists
            for ev in coord.events:
                if ev.get("type") != "regime_change" or ev.get("direction") != "decrease":
                    continue
                alarms += 1
                h = kb.hypothesize(ev["specialist"], "degraded_on", ev["category"], 0.5, "alarme Page-Hinkley")
                rng = random.Random(f"probe|{seed}|{ev['category']}")
                probe = [make_task(ev["category"], rng, f"probe-{seed}-{ev['category']}-{i}") for i in range(probe_size)]
                base, ci0 = probe_accuracy(lambda t, s=roster[ev["specialist"]]: s.solve(t).value, probe)
                now, ci1 = probe_accuracy(lambda t, s=final[ev["specialist"]]: s.solve(t).value, probe)
                f = kb.test_hypothesis(h.id, base - now, (ci0 ** 2 + ci1 ** 2) ** 0.5, margin,
                                       {"probe_size": probe_size, "baseline": base, "current": now})
                conf += f.status == "observed"
                refuted += f.status == "refuted"
                undecided += f.status == "hypothesis"
        out[sc] = {"decrease_alarms": alarms, "confirmed": conf, "refuted": refuted, "undecided": undecided}
    out["note"] = ("Sondagem com o estado final dos especialistas (fim do episódio). Em 'drift' toda queda real "
                   "é no text_expert; em 'stationary' não há mudança real, logo todo alarme é falso.")
    return out


# ---------------------------------------------------------------------------
# Relatórios
# ---------------------------------------------------------------------------


def _fmt(cell: dict, digits: int = 3) -> str:
    ci = cell["ci95"]
    return f"{cell['mean']:.{digits}f} ± {ci:.{digits}f}" if ci == ci else f"{cell['mean']:.{digits}f}"


def summary_view(results: dict) -> dict:
    """Versão compacta (sem dados por semente) para o site."""
    return {"meta": results["meta"], "tests": results["tests"],
            "results": {sc: {st: v["aggregate"] for st, v in r.items()} for sc, r in results["results"].items()},
            **{k: results[k] for k in ("ablation_discount", "warm_start", "diagnosis") if k in results}}


def to_markdown(results: dict) -> str:
    meta = results["meta"]
    lines = [
        "# Resultados — The Intelligence Routing Challenge (v2)", "",
        f"Gerado automaticamente por `python -m maestro.benchmark` (maestro {meta['maestro_version']}, "
        f"Python {meta['python']}, {len(meta['seeds'])} sementes: {meta['seeds'][0]}..{meta['seeds'][-1]}).", "",
        "Valores: média ± meia-largura do IC 95% (t de Student) entre sementes. "
        f"Utilidade = acurácia − {meta['cost_weight']}·custo − {meta['latency_weight']}·latência.", "",
        "**Atenção:** especialistas e verificador são SIMULADOS (solucionadores corretos + ruído calibrado). "
        "Estes números medem algoritmos de roteamento sob condições controladas, não a inteligência de modelos reais.", "",
        "## Testes estatísticos (utilidade geral, pareado por semente)", "",
        "Teste de permutação exato (inversão de sinais) e correção de Holm dentro de cada família de comparação.", "",
    ]
    for fam, rows in results["tests"].items():
        lines += [f"### {fam}", "", "| cenário | diferença média | IC 95% | p | p (Holm) | significativo |", "|---|---|---|---|---|---|"]
        for sc, r in rows.items():
            lines.append(f"| {sc} | {r['mean_diff_utility']:+.4f} | ±{r['ci95']:.4f} | {r['p_value']:.4f} | "
                         f"{r['p_holm']:.4f} | {'sim' if r['significant_0.05'] else 'não'} |")
        lines.append("")
    cols = ["accuracy", "cost_per_task", "mean_latency", "utility", "error_rate", "unserved_rate"]
    for sc, res in results["results"].items():
        lines += [f"## Cenário `{sc}`", "", meta["scenarios"][sc]["description"], ""]
        first = next(iter(res.values()))["aggregate"]
        for section in [s for s in first if s != "events"]:
            lines += [f"### {section}", "", "| estratégia | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
            for st, data in res.items():
                agg = data["aggregate"][section]
                lines.append(f"| {st} | " + " | ".join(_fmt(agg[c]) for c in cols) + " |")
            lines.append("")
        ev = {st: data["aggregate"]["events"] for st, data in res.items()}
        lines.append("Eventos médios por execução — " + "; ".join(
            f"{st}: mudanças de regime {e['regime_changes']['mean']:.1f}, circuitos abertos {e['circuit_opens']['mean']:.1f}"
            for st, e in ev.items() if e["regime_changes"]["mean"] or e["circuit_opens"]["mean"]) + "")
        lines.append("")
    if "ablation_discount" in results:
        lines += ["## Sensibilidade: fator de desconto γ (descritiva; não usada para ajuste)", ""]
        for sc, rows in results["ablation_discount"].items():
            lines += [f"### `{sc}`", "", "| γ | accuracy | cost_per_task | utility |", "|---|---|---|---|"]
            for g, r in rows.items():
                lines.append(f"| {g} | {_fmt(r['accuracy'])} | {_fmt(r['cost_per_task'])} | {_fmt(r['utility'])} |")
            lines.append("")
    if "warm_start" in results:
        w = results["warm_start"]
        lines += ["## H9 — reaquecimento a partir da memória episódica", "",
                  f"Após {w['history']} tarefas registradas, um roteador novo resolve as {w['horizon']} seguintes.", "",
                  f"* frio: utilidade {_fmt(w['cold_utility'])}",
                  f"* reaquecido (`replay_into`): utilidade {_fmt(w['warm_utility'])}",
                  f"* diferença pareada: {w['mean_diff']:+.4f} ± {w['ci95']:.4f} (p = {w['p_value']:.4f})", ""]
    if "diagnosis" in results:
        d = results["diagnosis"]
        lines += ["## Diagnóstico intervencional de alarmes", "", d["note"], "",
                  "| cenário | alarmes de queda | confirmados | refutados | indecisos |", "|---|---|---|---|---|"]
        for sc in ("drift", "stationary"):
            r = d[sc]
            lines.append(f"| {sc} | {r['decrease_alarms']} | {r['confirmed']} | {r['refuted']} | {r['undecided']} |")
        lines.append("")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="The Intelligence Routing Challenge")
    ap.add_argument("--seeds", type=int, default=10, help="número de sementes")
    ap.add_argument("--seed-offset", type=int, default=0, help="primeira semente (use 100+ para validação)")
    ap.add_argument("--scenarios", nargs="*", default=None, choices=list(SCENARIOS))
    ap.add_argument("--strategies", nargs="*", default=None, choices=list(STRATEGIES))
    ap.add_argument("--extras", action="store_true", help="inclui sensibilidade a γ, H9 e diagnóstico")
    ap.add_argument("--out", type=Path, default=None, help="diretório para results.json, summary.json e RESULTS.md")
    args = ap.parse_args(argv)
    seeds = range(args.seed_offset, args.seed_offset + args.seeds)
    results = run_challenge(seeds, args.scenarios, args.strategies)
    if args.extras:
        results["ablation_discount"] = run_ablation(seeds)
        results["warm_start"] = run_warm_start(seeds)
        results["diagnosis"] = run_diagnosis(seeds)
    md = to_markdown(results)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "results.json").write_text(json.dumps(results, indent=None, ensure_ascii=False, default=str), encoding="utf-8")
        (args.out / "summary.json").write_text(json.dumps(summary_view(results), indent=1, ensure_ascii=False, default=str), encoding="utf-8")
        (args.out / "RESULTS.md").write_text(md + "\n", encoding="utf-8")
    _print_utf8(md)
    return 0


def _print_utf8(text: str) -> None:
    """Imprime em UTF-8 mesmo em consoles com codificação restrita (ex.: cp1252 no Windows)."""
    try:
        print(text)
    except UnicodeEncodeError:
        enc = sys.stdout.encoding or "ascii"
        print(text.encode(enc, errors="replace").decode(enc))


if __name__ == "__main__":
    sys.exit(main())
