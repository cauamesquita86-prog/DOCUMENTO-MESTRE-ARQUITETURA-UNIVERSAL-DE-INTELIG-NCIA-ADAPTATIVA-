"""Testes baseados em propriedades (gerador pseudoaleatório com semente fixa, só stdlib).

Cada propriedade é verificada em centenas de casos gerados; a semente do caso que falhar aparece na mensagem.
"""
import math
import random

import pytest

from maestro import AdaptiveRouter, CascadeRouter, Coordinator, FunctionSpecialist, RuleBasedRouter, Task
from maestro.resilience import CircuitBreaker

CATS = ["math.arith", "math.sort", "text.reverse", "logic.bool", "novo.desconhecido"]
WEIRD = [0.0, 1.0, -1.0, 1e300, -1e300, float("nan"), float("inf"), -float("inf"), 0.5]


def _roster(rng, n):
    out = []
    for i in range(n):
        dom = rng.choice([("*",), ("math",), ("text",), ("logic",), ("math", "text")])
        out.append(FunctionSpecialist(f"s{i}", dom, lambda t: None, cost=rng.choice([0.0, 0.1, 1.0, 5.0])))
    return out


@pytest.mark.parametrize("seed", range(300))
def test_router_always_picks_a_candidate_and_stays_finite(seed):
    rng = random.Random(seed)
    roster = _roster(rng, rng.randint(1, 6))
    r = AdaptiveRouter(seed=seed, change_detection=rng.random() < 0.5)
    for _ in range(rng.randint(0, 60)):
        s = rng.choice(roster)
        r.update(rng.choice(CATS), s.name, rng.choice(WEIRD), abs(rng.choice(WEIRD[:5])), rng.random())
    cat = rng.choice(CATS)
    pool = [s for s in roster if s.can_handle(cat)] or roster
    chosen, scores = r.select(Task("p", cat, None), pool)
    assert chosen in {s.name for s in pool}, f"seed={seed}"
    for row in r.explain(cat, pool):
        assert math.isfinite(row["expected_utility"]), f"seed={seed} {row}"


@pytest.mark.parametrize("seed", range(150))
def test_coordinator_attempt_bounds_and_no_repeat_while_untried(seed):
    """Nunca passa de max_attempts, nunca repete um especialista enquanto houver não tentados,
    e cada tentativa gera exatamente uma decisão auditável."""
    rng = random.Random(seed)
    roster = []
    for i in range(rng.randint(1, 5)):
        mode = rng.choice(["ok", "raise", "wrong"])
        fn = {"ok": lambda t: t.expected, "raise": lambda t: 1 / 0, "wrong": lambda t: "x"}[mode]
        roster.append(FunctionSpecialist(f"s{i}", ("*",), fn))
    router = rng.choice([AdaptiveRouter(seed=seed), RuleBasedRouter({}, default="s0"),
                         CascadeRouter()])
    k = rng.randint(1, 6)
    c = Coordinator(roster, router, max_attempts=k, retry_on=rng.choice(["error", "failure"]),
                    breaker_threshold=rng.choice([None, 1, 3]))
    for i in range(10):
        # candidatos elegíveis = circuito não aberto (especialista isolado pelo breaker não conta como "não tentado")
        eligible = {x.name for x in c.candidates(Task("probe", "math.arith", "1+1", 2))}
        o = c.run(Task(f"t{i}", "math.arith", "1+1", 2))
        tried = [d.chosen for d in c.decisions if d.task_id == f"t{i}"]
        assert 0 <= o.attempts <= k and len(tried) == o.attempts, f"seed={seed}"
        first_repeat = next((j for j in range(len(tried)) if tried[j] in tried[:j]), None)
        # Regra fixa recusa os não tentados de propósito ("modelo único"): o núcleo então repete o alvo,
        # limitado por max_attempts. Roteadores que aceitam qualquer candidato não podem repetir antes de esgotá-los.
        if first_repeat is not None and not isinstance(router, RuleBasedRouter):
            assert set(tried[:first_repeat]) >= eligible or o.error_kind is not None, f"seed={seed} {tried}"
        if o.success:
            assert o.value == 2


@pytest.mark.parametrize("seed", range(100))
def test_breaker_state_machine(seed):
    rng = random.Random(seed)
    clock = {"t": 0.0}
    th, reset = rng.randint(1, 5), rng.choice([0.5, 5.0])
    b = CircuitBreaker(th, reset, clock=lambda: clock["t"])
    consecutive = 0
    for _ in range(200):
        op = rng.random()
        if op < 0.4:
            was_open = b.state == "open"
            b.record_failure()
            consecutive += 1
            if not was_open and consecutive >= th:
                assert b.state == "open"
        elif op < 0.7:
            b.record_success()
            consecutive = 0
            assert b.state == "closed"
        elif op < 0.9:
            allowed = b.allow()
            assert allowed == (b.state != "open"), f"seed={seed}"
        else:
            clock["t"] += rng.choice([0.1, reset + 0.01])
        assert b.state in ("closed", "open", "half_open")
