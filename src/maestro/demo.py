"""API JSON da demonstração interativa.

O site público executa ESTE módulo (o código real do Maestro) no navegador do
visitante, via Pyodide/WebAssembly. Nada é executado em servidor. Todas as
entradas são validadas e limitadas; as respostas são dicionários JSON.

Os especialistas da demonstração são os SIMULADOS do benchmark (rotulados
``kind="simulated"``), mais o ``ToolSpecialist`` determinístico real usado
como referência de resposta exata.
"""

from __future__ import annotations

import hashlib
import json
import random
from typing import Any

from . import __version__
from .benchmark import (COST_WEIGHT, KNOWN_CATEGORIES, LATENCY_WEIGHT, SCENARIOS, STRATEGIES, Environment,
                        build_coordinator, default_roster, task_stream)
from .coordinator import Coordinator
from .evaluation import summarize
from .knowledge import KnowledgeBase
from .memory import ExperienceStore
from .policy import PolicyGate
from .routing import AdaptiveRouter
from .specialists import MAX_EXPR_CHARS, MAX_LIST_LEN, SOLVERS, InvalidInput, ToolSpecialist
from .tasks import make_task
from .types import Task

MAX_DEMO_TASKS = 1500
MAX_SEED = 1_000_000
DEMO_STRATEGIES = ["single_model", "rule_based", "adaptive", "adaptive_cd", "cascade", "oracle"]
STRATEGY_LABELS = {
    "single_model": "A · Modelo único",
    "rule_based": "B · Regras estáticas",
    "adaptive": "C · Maestro adaptativo",
    "adaptive_cd": "C+ · Maestro com detecção de mudança",
    "cascade": "Cascata (estilo FrugalGPT)",
    "oracle": "Oráculo (limite teórico)",
}
USER_CATEGORIES = {
    "math.arith": "Expressão aritmética inteira (+, −, ×)",
    "math.sort": "Ordenar lista de inteiros (JSON)",
    "text.reverse": "Inverter texto",
    "text.upper": "Converter para maiúsculas",
    "text.vowels": "Contar vogais (categoria inédita para o roteador)",
    "logic.bool": "Expressão booleana (True/False/and/or/not)",
}


def _err(msg: str) -> dict[str, Any]:
    return {"ok": False, "error": msg}


def _seed(seed: Any) -> int:
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= MAX_SEED:
        raise InvalidInput(f"semente deve ser inteiro entre 0 e {MAX_SEED}")
    return seed


def catalog() -> dict[str, Any]:
    return {
        "ok": True, "version": __version__,
        "scenarios": [{"name": s.name, "description": s.description, "n_tasks": s.n_tasks} for s in SCENARIOS.values()],
        "strategies": [{"name": k, "label": STRATEGY_LABELS[k]} for k in DEMO_STRATEGIES],
        "roster": [s.describe() for s in default_roster(0)],
        "categories": [{"name": k, "label": v} for k, v in USER_CATEGORIES.items()],
        "utility": {"cost_weight": COST_WEIGHT, "latency_weight": LATENCY_WEIGHT},
    }


def run_experiment(scenario: str, strategies: list[str], seed: int = 0, n_tasks: int | None = None,
                   audit_limit: int = 300) -> dict[str, Any]:
    """Executa um cenário completo do benchmark para as estratégias pedidas."""
    try:
        seed = _seed(seed)
        if scenario not in SCENARIOS:
            raise InvalidInput("cenário desconhecido")
        if not strategies or not isinstance(strategies, list) or any(s not in STRATEGIES for s in strategies):
            raise InvalidInput("estratégias inválidas")
        sc = SCENARIOS[scenario]
        n = sc.n_tasks if n_tasks is None else int(n_tasks)
        if not 1 <= n <= min(sc.n_tasks, MAX_DEMO_TASKS):
            raise InvalidInput(f"n_tasks deve estar entre 1 e {sc.n_tasks}")
    except (InvalidInput, TypeError, ValueError) as exc:
        return _err(str(exc))

    tasks = task_stream(sc, seed)[:n]
    runs = {}
    for st in dict.fromkeys(strategies):
        roster = default_roster(seed, sc.failure_rate)
        env = Environment(sc, roster)
        step = {"t": 0}
        mem = ExperienceStore(namespace=f"demo-{st}", clock=lambda: float(step["t"]))
        coord = build_coordinator(sc, st, seed, roster, clock=lambda: float(step["t"]), memory=mem)
        timeline, audit = [], []
        for t, task in enumerate(tasks):
            step["t"] = t
            env.step(t)
            o = coord.run(task)
            timeline.append([t, task.category, o.specialist, int(o.success), round(o.cost, 4), round(o.latency, 4),
                             o.attempts, o.error_kind])
            if len(audit) < audit_limit:
                d = [x for x in coord.decisions if x.task_id == task.id]
                audit.append({"step": t, "task_id": task.id, "category": task.category,
                              "payload": json.dumps(task.payload, ensure_ascii=False)[:80],
                              "chosen": o.specialist, "attempts": o.attempts, "success": o.success,
                              "value": json.dumps(o.value, ensure_ascii=False, default=str)[:80],
                              "expected": json.dumps(task.expected, ensure_ascii=False)[:80],
                              "error": o.error_kind,
                              "scores": [{k: round(v, 4) for k, v in x.scores.items()} for x in d]})
        outcomes_summary = summarize_from_timeline(timeline)
        runs[st] = {
            "label": STRATEGY_LABELS.get(st, st), "router": coord.router.name, "timeline": timeline,
            "summary": outcomes_summary, "events": coord.events, "audit": audit,
            "memory": {"integrity": mem.check_integrity(), "episodes": len(mem.episodes()), "stats": mem.stats()},
            "circuits": {s["id"]: s["circuit"] for s in coord.catalog()},
        }
        mem.close()
    return {"ok": True, "scenario": {"name": sc.name, "description": sc.description, "n_tasks": n,
                                     "events": [e.__dict__ for e in sc.events]},
            "seed": seed, "runs": runs, "simulated": True,
            "notice": "Especialistas simulados: solucionadores corretos com erros injetados de propósito."}


def summarize_from_timeline(timeline: list[list[Any]]) -> dict[str, float]:
    n = len(timeline)
    if not n:
        return {}
    acc = sum(r[3] for r in timeline) / n
    cost = sum(r[4] for r in timeline) / n
    lat = sum(r[5] for r in timeline) / n
    return {"n": n, "accuracy": acc, "cost_per_task": cost, "mean_latency": lat,
            "utility": acc - COST_WEIGHT * cost - LATENCY_WEIGHT * lat,
            "error_rate": sum(1 for r in timeline if r[7] in ("error", "timeout")) / n,
            "unserved_rate": sum(1 for r in timeline if r[7] in ("budget", "no_candidate")) / n}


def parse_user_payload(category: str, text: str) -> Any:
    if category not in USER_CATEGORIES:
        raise InvalidInput("categoria desconhecida")
    if not isinstance(text, str) or len(text) > 2000:
        raise InvalidInput("entrada deve ser texto de até 2000 caracteres")
    if category == "math.sort":
        try:
            v = json.loads(text)
        except ValueError:
            raise InvalidInput("use uma lista JSON, ex.: [3, 1, 2]") from None
        if not isinstance(v, list) or len(v) > MAX_LIST_LEN or not all(type(x) is int for x in v):
            raise InvalidInput("a lista deve conter apenas inteiros")
        return v
    if category in ("math.arith", "logic.bool") and len(text) > MAX_EXPR_CHARS:
        raise InvalidInput(f"expressão excede {MAX_EXPR_CHARS} caracteres")
    return text


def run_single(category: str, payload_text: str, seed: int = 0, warmup: int = 300) -> dict[str, Any]:
    """Uma tarefa do visitante, roteada por cada estratégia.

    Para que a estratégia adaptativa tenha experiência, ela primeiro observa
    ``warmup`` tarefas do cenário estacionário (mesmas para todos). A resposta
    correta é calculada pelo ``ToolSpecialist`` (exato, não simulado)."""
    try:
        seed = _seed(seed)
        if not isinstance(warmup, int) or not 0 <= warmup <= 1000:
            raise InvalidInput("warmup deve estar entre 0 e 1000")
        payload = parse_user_payload(category, payload_text)
        expected = ToolSpecialist().solve(Task("ref", category, payload)).value
    except InvalidInput as exc:
        return _err(str(exc))
    except Exception as exc:  # entrada inválida para o solucionador exato
        return _err(f"entrada inválida: {type(exc).__name__}")

    sc = SCENARIOS["stationary"]
    history = task_stream(sc, seed)[:warmup]
    digest = hashlib.sha256(f"{category}|{payload_text}".encode()).hexdigest()[:12]
    user_task = Task(f"user-{seed}-{digest}", category, payload, expected)
    rows = []
    for st in DEMO_STRATEGIES:
        roster = default_roster(seed)
        coord = build_coordinator(sc, st, seed, roster)
        coord.run_many(history)
        explain = coord.router.explain(category, coord.candidates(user_task)) if hasattr(coord.router, "explain") else None
        o = coord.run(user_task)
        d = coord.decisions[-o.attempts:] if o.attempts else []
        rows.append({"strategy": st, "label": STRATEGY_LABELS[st], "chosen": o.specialist, "attempts": o.attempts,
                     "value": o.value, "success": o.success, "cost": o.cost, "latency": o.latency,
                     "error": o.error_kind, "scores": [x.scores for x in d], "explain": explain})
    return {"ok": True, "category": category, "payload": payload, "expected": expected, "warmup": warmup,
            "results": rows, "simulated": True,
            "notice": "As respostas vêm de especialistas simulados; erros podem ter sido injetados de propósito. "
                      "A resposta de referência vem de um solucionador exato."}


def policy_demo(seed: int = 0) -> dict[str, Any]:
    """Ciclo de vida de políticas: treino → validação → candidata degradada → rejeição → rollback."""
    try:
        seed = _seed(seed)
    except InvalidInput as exc:
        return _err(str(exc))
    roster = default_roster(seed)
    rng = random.Random(f"val|{seed}")
    val = [make_task(rng.choice(KNOWN_CATEGORIES), rng, f"val-{seed}-{i}") for i in range(200)]
    store = ExperienceStore(namespace="policy-demo")
    kb = KnowledgeBase()
    gate = PolicyGate(store, lambda: AdaptiveRouter(), roster, val)
    r = AdaptiveRouter(seed=seed, change_detection=True)
    coord = Coordinator(roster, r, memory=store, knowledge=kb)
    coord.run_many(task_stream(SCENARIOS["stationary"], seed)[:400])
    steps = [{"step": "treino", "detail": "400 tarefas do cenário estacionário"}]
    d1 = gate.propose(r, "após 400 tarefas")
    steps.append({"step": "proposta 1", **d1})
    bad = AdaptiveRouter()
    bad.load_state_dict(r.state_dict())
    for c in KNOWN_CATEGORIES:
        for _ in range(150):
            bad.update(c, "generalist", 1.0, 0.0, 0.0)
            for s in ("math_expert", "text_expert", "logic_expert"):
                bad.update(c, s, 0.0, 1.0, 0.2)
    d2 = gate.propose(bad, "candidata corrompida de propósito")
    steps.append({"step": "proposta 2 (degradada)", **d2})
    restored = AdaptiveRouter()
    v = gate.rollback(restored)
    steps.append({"step": "rollback", "version": v})
    out = {"ok": True, "steps": steps, "audit": store.policy_audit(), "snapshots": store.list_snapshots(),
           "integrity": store.check_integrity(), "knowledge": kb.to_list(), "simulated": True}
    store.close()
    return out


def call(fn: str, args_json: str) -> str:
    """Ponto de entrada único usado pelo JavaScript: nome da função + JSON."""
    fns = {"catalog": catalog, "run_experiment": run_experiment, "run_single": run_single, "policy_demo": policy_demo}
    if fn not in fns:
        return json.dumps(_err("função desconhecida"))
    try:
        args = json.loads(args_json or "{}")
        if not isinstance(args, dict):
            raise ValueError
    except ValueError:
        return json.dumps(_err("argumentos inválidos"))
    try:
        return json.dumps(fns[fn](**args), ensure_ascii=False, default=str)
    except TypeError:
        return json.dumps(_err("argumentos inválidos"))
