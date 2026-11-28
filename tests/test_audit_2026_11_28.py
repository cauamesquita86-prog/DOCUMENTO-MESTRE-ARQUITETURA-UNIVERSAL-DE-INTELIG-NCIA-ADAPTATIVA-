"""Regressões da auditoria de engenharia de 2026-11-28 (F1–F5)."""
import logging

from maestro import AdaptiveRouter, Coordinator, FixedRouter, FunctionSpecialist, Task
from maestro.benchmark import SCENARIOS, default_roster, task_stream
from maestro.evaluation import Evaluator
from maestro.policy import policy_utilities


def test_regression_f1_verifier_exception_is_isolated():
    c = Coordinator([FunctionSpecialist("a", ("*",), lambda t: 1)], FixedRouter("a"),
                    verifier=lambda t, v: 1 / 0, retry_on="verifier")
    out = c.run(Task("1", "x", None))
    assert out.value == 1 and out.success  # sem veredito: concluído sem erro técnico
    assert c.events[-1]["type"] == "verifier_error" and "ZeroDivisionError" in c.events[-1]["error"]


def test_regression_f2_evaluator_exception_is_isolated():
    c = Coordinator([FunctionSpecialist("a", ("*",), lambda t: 1)], FixedRouter("a"),
                    evaluator=Evaluator({"x": lambda v, e: 1 / 0}))
    out = c.run(Task("1", "x", None, 1))
    assert not out.evaluated and any(e["type"] == "evaluator_error" for e in c.events)


def test_regression_f3_policy_utilities_does_not_mutate_router():
    r = AdaptiveRouter()
    policy_utilities(r, default_roster(0), task_stream(SCENARIOS["stationary"], 0)[:5])
    assert r.greedy is False


def test_regression_f4_budget_includes_verifier_cost():
    c = Coordinator([FunctionSpecialist("a", ("*",), lambda t: 1, cost=1.0)], FixedRouter("a"),
                    verifier=lambda t, v: 1.0, verifier_cost=0.5, budget=2.6)
    for i in range(3):
        c.run(Task(str(i), "x", None))
    assert c.spent <= 2.6


def test_regression_f5_snapshot_restores_rng():
    a = AdaptiveRouter(seed=1)
    b = AdaptiveRouter(seed=2)
    b.load_state_dict(a.state_dict())
    specs, t = default_roster(0), Task("t", "math.arith", None)
    assert [a.select(t, specs)[0] for _ in range(20)] == [b.select(t, specs)[0] for _ in range(20)]
    old = a.state_dict()
    old.pop("rng_state")  # snapshots v0.2.0 continuam carregáveis
    AdaptiveRouter().load_state_dict(old)


def test_events_are_logged(caplog):
    with caplog.at_level(logging.INFO, logger="maestro"):
        Coordinator([FunctionSpecialist("a", ("*",), lambda t: 1)], FixedRouter("a"),
                    verifier=lambda t, v: 1 / 0).run(Task("1", "x", None))
    assert any("verifier_error" in r.getMessage() for r in caplog.records)


def test_failures_query_is_filtered_in_sql():
    from maestro import Episode, ExperienceStore
    m = ExperienceStore()
    for i in range(50):
        m.record(Episode(f"t{i}", "c", "s", 0, i % 10 != 0, 1.0 if i % 10 else 0.0, 1, 1, None, {}))
    m.record(Episode("e", "c", "s", 0, False, 0.0, 1, 1, "RuntimeError: x", {}))
    f = m.failures(limit=3)
    assert [e.task_id for e in f] == ["e", "t40", "t30"]
    m.close()


def test_regression_http_timeout_classified_as_timeout():
    import threading
    import time
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    from maestro.adapters import BackendTimeout, OpenAICompatibleBackend

    class Slow(BaseHTTPRequestHandler):
        def do_POST(self):
            time.sleep(1.5)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Slow)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        backend = OpenAICompatibleBackend("m", f"http://127.0.0.1:{srv.server_address[1]}", None)
        try:
            backend.complete("s", "p", 8, timeout=0.2)
            raise AssertionError("deveria expirar")
        except BackendTimeout:
            pass
        from maestro.coordinator import classify_error
        assert classify_error(BackendTimeout("x")) == "timeout"  # o núcleo trata como timeout, não erro genérico
    finally:
        srv.shutdown()
