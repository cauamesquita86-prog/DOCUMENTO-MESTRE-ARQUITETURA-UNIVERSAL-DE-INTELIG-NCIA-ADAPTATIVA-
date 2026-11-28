"""Testes das funcionalidades v0.2: limites, resiliência, detecção de mudança,
estado seguro, verificador, requisitos e regressões da auditoria."""

import random
import time

import pytest

from maestro import (AdaptiveRouter, CascadeRouter, CircuitBreaker, Coordinator, FixedRouter, FunctionSpecialist,
                     InvalidInput, RuleBasedRouter, SimulatedSpecialist, Task, ToolSpecialist)
from maestro.evaluation import holm_correction, paired_permutation_test, summarize
from maestro.resilience import SpecialistTimeout, run_with_timeout
from maestro.routing import PageHinkley
from maestro.specialists import solve_arith, solve_sort
from maestro.tasks import GENERATORS, make_task


# -- regressões da auditoria ---------------------------------------------------

def test_regression_deep_expression_rejected_not_recursion_error():
    with pytest.raises(InvalidInput):
        solve_arith("*".join(["9"] * 3000))
    with pytest.raises(InvalidInput):
        solve_arith("(" * 300 + "1" + ")" * 300)
    with pytest.raises(InvalidInput):
        solve_arith("1 +")  # sintaxe inválida vira InvalidInput, não SyntaxError
    with pytest.raises(InvalidInput):
        solve_sort(list(range(5000)))
    with pytest.raises(InvalidInput):
        solve_sort([1, "a"])


def test_regression_snapshot_cannot_inject_attributes():
    r = AdaptiveRouter()
    for bad in ({"params": {"name": "pwned"}}, {"params": {"_stats": {}}}, {"params": {"discount": 5.0}},
                {"params": {"discount": "x"}}, {"params": {"greedy": "yes"}}, {"stats": [[1, "a", {}]]}):
        with pytest.raises(ValueError):
            r.load_state_dict(bad)
    assert r.name == "adaptive"


def test_regression_unevaluated_not_counted_as_accuracy():
    outs = Coordinator([FunctionSpecialist("a", ("*",), lambda t: 0)], FixedRouter("a")).run_many(
        [Task("1", "x", None), Task("2", "x", None, 0)])
    s = summarize(outs)
    assert s["evaluated_n"] == 1 and s["accuracy"] == 1.0


def test_regression_budget_uses_observed_cost():
    class Expensive(FunctionSpecialist):
        def solve(self, task, attempt=0):
            o = super().solve(task)
            o.cost = 10.0
            return o

    c = Coordinator([Expensive("a", ("*",), lambda t: 1, cost=1.0)], FixedRouter("a"), budget=15.0)
    c.run(Task("1", "x", None, 1))
    out = c.run(Task("2", "x", None, 1))  # estimativa agora é 10: 10 + 10 > 15
    assert out.error_kind == "budget" and c.spent == 10.0


def test_regression_update_cost_independent_of_unrelated_arms():
    r = AdaptiveRouter()
    for i in range(3000):
        r.update(f"d{i}.c", "s", 1, 1, 1)
    t0 = time.perf_counter()
    for _ in range(2000):
        r.update("z.x", "s", 1, 1, 1)
    assert time.perf_counter() - t0 < 1.0  # folgado para runners lentos (Windows/macOS)


# -- resiliência ---------------------------------------------------------------

def test_timeout_and_classification():
    with pytest.raises(SpecialistTimeout):
        run_with_timeout(lambda: time.sleep(0.5), 0.05)
    assert run_with_timeout(lambda: 3, 1.0) == 3
    slow = FunctionSpecialist("slow", ("*",), lambda t: time.sleep(0.5) or 1, timeout=0.05)
    fast = FunctionSpecialist("fast", ("*",), lambda t: 1)
    c = Coordinator([slow, fast], RuleBasedRouter({"x": "slow"}, default="fast"), max_attempts=2)
    out = c.run(Task("1", "x", None, 1))
    assert out.success and out.specialist == "fast" and out.attempts == 2
    out = Coordinator([slow], FixedRouter("slow")).run(Task("2", "x", None, 1))
    assert out.error_kind == "timeout" and out.latency == pytest.approx(0.05)


def test_task_max_latency_caps_timeout_and_filters():
    slow = FunctionSpecialist("slow", ("*",), lambda t: 1, latency=5.0)
    c = Coordinator([slow], FixedRouter("slow"))
    assert c.run(Task("1", "x", None, 1, {"max_latency": 1.0})).error_kind == "no_candidate"
    cheap = FunctionSpecialist("cheap", ("*",), lambda t: 1, cost=0.1)
    pricey = FunctionSpecialist("pricey", ("*",), lambda t: 1, cost=9.0)
    c = Coordinator([cheap, pricey], RuleBasedRouter({}, default="pricey"))
    assert c.candidates(Task("1", "x", None, 1, {"max_cost": 1.0})) == [cheap]


def test_circuit_breaker_states():
    now = [0.0]
    br = CircuitBreaker(failure_threshold=2, reset_after=10, clock=lambda: now[0])
    assert br.allow() and not br.record_failure()
    assert br.record_failure() and br.state == "open" and not br.allow()
    now[0] = 10
    assert br.allow() and br.state == "half_open"
    assert br.record_failure() and br.state == "open"
    now[0] = 25
    assert br.allow()
    br.record_success()
    assert br.state == "closed" and br.trips == 2


def test_coordinator_opens_circuit_and_routes_around():
    now = [0.0]
    calls = []

    def broken(t):
        calls.append(1)
        raise RuntimeError("fora do ar")

    specs = [FunctionSpecialist("b", ("*",), broken), FunctionSpecialist("ok", ("*",), lambda t: 1)]
    c = Coordinator(specs, RuleBasedRouter({"x": "b"}, default="ok"), breaker_threshold=3, breaker_reset=100,
                    clock=lambda: now[0])
    for i in range(10):
        c.run(Task(str(i), "x", None, 1))
    assert len(calls) == 3  # depois do 3º erro o circuito abre e "b" deixa de ser candidato
    assert any(e["type"] == "circuit_open" for e in c.events)
    assert c.run(Task("z", "x", None, 1)).specialist == "ok"
    assert c.catalog()[0]["circuit"]["state"] == "open"


def test_wrong_answers_do_not_open_circuit():
    c = Coordinator([FunctionSpecialist("w", ("*",), lambda t: 0)], FixedRouter("w"), breaker_threshold=2)
    for i in range(5):
        c.run(Task(str(i), "x", None, 1))
    assert c.breaker("w").state == "closed"


def test_unavailable_specialist_skipped():
    a = FunctionSpecialist("a", ("*",), lambda t: 1)
    a.set_available(False)
    c = Coordinator([a, FunctionSpecialist("b", ("*",), lambda t: 1)], RuleBasedRouter({}, default="a"))
    assert [s.name for s in c.candidates(Task("1", "x", None))] == ["b"]


# -- verificador vs gabarito -----------------------------------------------------

def test_verifier_drives_retry_and_learning_not_ground_truth():
    specs = [FunctionSpecialist("cheap", ("*",), lambda t: 0, cost=0.1), FunctionSpecialist("big", ("*",), lambda t: 1, cost=2)]
    verifier = lambda task, v: float(v == 1)  # verificador de produção (não lê task.expected)
    c = Coordinator(specs, CascadeRouter(), max_attempts=2, retry_on="verifier", verifier=verifier, verifier_cost=0.05)
    out = c.run(Task("1", "x", None))  # sem gabarito
    assert out.specialist == "big" and out.attempts == 2 and not out.evaluated
    assert out.cost == pytest.approx(0.1 + 2 + 0.1)
    r = AdaptiveRouter()
    c = Coordinator(specs, r, learn_from="verifier", verifier=verifier)
    c.run(Task("2", "x", None))
    assert sum(st.n for st in r.stats().values()) > 0
    with pytest.raises(ValueError):
        Coordinator(specs, r, retry_on="verifier")


# -- roteamento ---------------------------------------------------------------

def test_page_hinkley_false_alarm_rate_and_delay():
    # Propriedades medidas e documentadas em docs/MODELOS_MATEMATICOS.md:
    # ~0,16 alarmes falsos/1000 obs com p=0,95; atraso médio ~7 obs (0,95 -> 0,30).
    false = 0
    for seed in range(40):
        rng, ph = random.Random(seed), PageHinkley()
        false += sum(1 for _ in range(2000) if ph.update(1.0 if rng.random() < 0.95 else 0.0))
    assert false / (40 * 2000) < 1 / 1000
    rng, ph = random.Random(7), PageHinkley()
    for _ in range(300):
        ph.update(1.0 if rng.random() < 0.95 else 0.0)
    seq = [ph.update(1.0 if rng.random() < 0.3 else 0.0) for _ in range(60)]
    assert "decrease" in seq and seq.index("decrease") < 30


def test_change_detection_resets_and_switches_faster():
    def after_drift_share(cd):
        specs = [SimulatedSpecialist("good", ("math",), {"math": 0.95}, 1.0, 0.2),
                 SimulatedSpecialist("gen", ("*",), {"*": 0.80}, 3.0, 0.8)]
        r = AdaptiveRouter(seed=3, discount=1.0, change_detection=cd)
        rng = random.Random(1)
        picks = []
        for i in range(800):
            if i == 400:
                specs[0].set_reliability("math", 0.2)
            name, _ = r.select(Task(f"t{i}", "math.x", None), specs)
            s = next(x for x in specs if x.name == name)
            r.update("math.x", name, float(rng.random() < s.reliability_for("math.x")), s.nominal_cost, s.nominal_latency)
            if i >= 400:
                picks.append(name)
        return picks[:200].count("good"), r

    without, _ = after_drift_share(False)
    with_cd, r = after_drift_share(True)
    assert with_cd < without
    assert r.events and r.events[0]["direction"] == "decrease"
    assert r.name == "adaptive_cd"


def test_explain_and_uncertainty():
    r = AdaptiveRouter()
    s = SimulatedSpecialist("s", ("math",), {"math": 1.0}, 1.0, 0.1)
    assert r.uncertainty("math.x", "s") > 0.28
    for _ in range(50):
        r.update("math.x", "s", 1.0, 1.0, 0.1)
    row = r.explain("math.x", [s])[0]
    assert row["mean_quality"] > 0.9 and row["uncertainty"] < 0.1


def test_state_roundtrip_with_detectors():
    r = AdaptiveRouter(change_detection=True)
    for i in range(30):
        r.update("math.x", "s", float(i % 2), 1, 1)
    r2 = AdaptiveRouter(change_detection=True)
    r2.load_state_dict(r.state_dict())
    assert r2.state_dict() == r.state_dict()


# -- componentes reais -----------------------------------------------------------

@pytest.mark.parametrize("category", sorted(GENERATORS))
def test_tool_specialist_is_exact(category):
    tool = ToolSpecialist(domains=("math", "text", "logic"))
    rng = random.Random(9)
    for i in range(50):
        t = make_task(category, rng, f"t{i}")
        assert tool.solve(t).value == t.expected
    assert tool.describe()["kind"] == "tool"


def test_describe_metadata_contract():
    for s in (ToolSpecialist(), SimulatedSpecialist("x", ("math",), {"math": 0.5}, 1, 1),
              FunctionSpecialist("f", ("*",), lambda t: 1)):
        d = s.describe()
        assert {"id", "kind", "version", "capabilities", "available", "limits", "estimated_cost",
                "estimated_latency_s"} <= set(d)


# -- estatística ---------------------------------------------------------------

def test_permutation_test_and_holm():
    assert paired_permutation_test([0.1] * 10) == pytest.approx(2 / 1024)
    assert paired_permutation_test([0.1, -0.1] * 5) == 1.0
    assert 0 < paired_permutation_test([0.1] * 20) < 0.01  # ramo Monte Carlo
    adj = holm_correction({"a": 0.01, "b": 0.04, "c": 0.5})
    assert adj == {"a": 0.03, "b": 0.08, "c": 0.5}
