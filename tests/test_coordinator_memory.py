import io
import json
import math

import pytest

from maestro import AdaptiveRouter, Coordinator, ExperienceStore, FixedRouter, FunctionSpecialist, RuleBasedRouter, Task
from maestro.evaluation import Evaluator, mean_ci95, numeric_tolerance, summarize
from maestro.specialists import SimulatedSpecialist


def boom(task):
    raise RuntimeError("explodiu")


def test_failure_isolation_and_recovery_on_error():
    specs = [FunctionSpecialist("broken", ("math",), boom), FunctionSpecialist("ok", ("math",), lambda t: 2)]
    coord = Coordinator(specs, RuleBasedRouter({"math": "broken"}, default="ok"), max_attempts=2)
    out = coord.run(Task("a", "math.x", "1+1", 2))
    assert out.success and out.evaluated and out.attempts == 2 and out.specialist == "ok"
    assert not out.first_attempt_success and out.error is None


def test_single_attempt_reports_error():
    coord = Coordinator([FunctionSpecialist("broken", ("math",), boom)], FixedRouter("broken"))
    out = coord.run(Task("a", "math.x", None, 1))
    assert not out.success and "RuntimeError" in out.error


def test_retry_on_error_does_not_retry_wrong_answers():
    specs = [FunctionSpecialist("wrong", ("math",), lambda t: 0), FunctionSpecialist("right", ("math",), lambda t: 1)]
    task = Task("a", "math.x", None, 1)
    c1 = Coordinator(specs, RuleBasedRouter({"math": "wrong"}, default="right"), max_attempts=2)
    assert c1.run(task).attempts == 1
    c2 = Coordinator(specs, RuleBasedRouter({"math": "wrong"}, default="right"), max_attempts=2, retry_on="failure")
    out = c2.run(task)
    assert out.success and out.attempts == 2


def test_fixed_router_retries_same_specialist():
    calls = []

    def flaky(task):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("uma vez")
        return 1

    specs = [FunctionSpecialist("only", ("*",), flaky), FunctionSpecialist("other", ("*",), lambda t: 1)]
    out = Coordinator(specs, FixedRouter("only"), max_attempts=2).run(Task("a", "x", None, 1))
    assert out.success and out.specialist == "only" and len(calls) == 2


def test_no_capable_specialist_and_budget():
    coord = Coordinator([FunctionSpecialist("m", ("math",), lambda t: 1, cost=2.0)], FixedRouter("m"), budget=3.0)
    assert coord.run(Task("a", "text.x", None, 1)).error == "no_capable_specialist"
    assert coord.run(Task("b", "math.x", None, 1)).success
    out = coord.run(Task("c", "math.x", None, 1))
    assert out.error == "budget_exhausted" and out.attempts == 0 and coord.spent == 2.0


def test_register_unregister_replace():
    a = FunctionSpecialist("a", ("math",), lambda t: 1)
    coord = Coordinator([a], FixedRouter("a"))
    with pytest.raises(ValueError):
        coord.register(a)
    coord.register(FunctionSpecialist("b", ("math",), lambda t: 1))
    coord.unregister("a")
    assert set(coord.specialists) == {"b"}
    coord.replace(FunctionSpecialist("b", ("text",), lambda t: 1))
    assert coord.candidates(Task("x", "math.y", None)) == []


def test_router_choosing_invalid_candidate_raises():
    class Liar(FixedRouter):
        def select(self, task, candidates):
            return "ghost", {}

    coord = Coordinator([FunctionSpecialist("a", ("*",), lambda t: 1)], Liar("a"))
    with pytest.raises(RuntimeError):
        coord.run(Task("x", "y", None, 1))


def test_task_without_reference_runs_without_learning():
    r = AdaptiveRouter()
    coord = Coordinator([FunctionSpecialist("a", ("*",), lambda t: 42)], r)
    out = coord.run(Task("x", "y.z", None))
    assert out.value == 42 and out.success and not out.evaluated
    assert r.stats() == {}


def test_audit_log_and_memory_and_warm_start():
    buf = io.StringIO()
    specs = [SimulatedSpecialist("s", ("math",), {"math": 1.0}, 1.0, 0.1)]
    with ExperienceStore() as mem:
        coord = Coordinator(specs, AdaptiveRouter(), memory=mem, audit_log=buf, run_id="r1")
        coord.run_many([Task(f"t{i}", "math.arith", "1 + 1", 2) for i in range(5)])
        lines = [json.loads(line) for line in buf.getvalue().splitlines()]
        assert len(lines) == 5 and lines[0]["chosen"] == "s" and lines[0]["run_id"] == "r1"
        eps = mem.episodes(category="math.arith")
        assert len(eps) == 5 and all(e.success for e in eps)
        assert mem.stats()[0]["n"] == 5
        fresh = AdaptiveRouter()
        assert mem.replay_into(fresh) == 5
        assert fresh.posterior("math.arith", "s") == coord.router.posterior("math.arith", "s")


def test_snapshot_rollback(tmp_path):
    path = str(tmp_path / "mem.sqlite3")
    r = AdaptiveRouter()
    r.update("math.a", "s", 1.0, 1.0, 0.1)
    with ExperienceStore(path) as mem:
        v1 = mem.save_snapshot(r, "bom", validated=True)
        for _ in range(20):
            r.update("math.a", "s", 0.0, 1.0, 0.1)  # atualização que degrada
        v2 = mem.save_snapshot(r, "candidato")
        assert [s["validated"] for s in mem.list_snapshots()] == [True, False]
    with ExperienceStore(path) as mem:  # persistência entre processos
        restored = AdaptiveRouter()
        assert mem.load_snapshot(restored, validated_only=True) == v1
        a, b = restored.posterior("math.a", "s")
        assert a > b
        assert mem.load_snapshot(restored) == v2
        mem.mark_validated(v2)
        assert mem.load_snapshot(restored, validated_only=True) == v2
        with pytest.raises(LookupError):
            mem.load_snapshot(restored, version=999)


def test_evaluator_and_summary():
    ev = Evaluator({"num": numeric_tolerance(0.1)})
    assert ev.evaluate(Task("a", "num.x", None, 1.0), 1.05).success
    assert not ev.evaluate(Task("a", "num.x", None, 1.0), "x").success
    assert ev.evaluate(Task("a", "other", None, None), 1) is None
    specs = [FunctionSpecialist("a", ("*",), lambda t: 1, cost=2.0, latency=0.5)]
    outs = Coordinator(specs, FixedRouter("a")).run_many([Task("1", "x", None, 1), Task("2", "x", None, 0)])
    s = summarize(outs, cost_weight=0.1, latency_weight=0.2)
    assert s["accuracy"] == 0.5 and s["cost_per_task"] == 2.0
    assert math.isclose(s["utility"], 0.5 - 0.2 - 0.1, abs_tol=1e-3)


def test_mean_ci95():
    m, ci = mean_ci95([1.0, 1.0, 1.0])
    assert m == 1.0 and ci == 0.0
    m, ci = mean_ci95([0.0, 2.0])
    assert m == 1.0 and math.isclose(ci, 12.706 * math.sqrt(2) / math.sqrt(2))
