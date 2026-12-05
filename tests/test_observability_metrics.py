"""Métricas operacionais: valores corretos, Prometheus válido, cardinalidade limitada, sem conteúdo de tarefa."""

import sys
import re
import threading

from maestro.coordinator import Coordinator
from maestro.observability import Metrics, process_gauges, queue_gauges, store_gauges
from maestro.routing import AdaptiveRouter
from maestro.specialists import FunctionSpecialist
from maestro.types import Task

LINE = re.compile(r'^[a-z_]+(\{[a-z_]+="[^"]*"(,[a-z_]+="[^"]*")*\})? -?[0-9.e+-]+$|^[a-z_]+(\{.*\})? -?(inf|nan)$')


def test_counters_histogram_quantiles_and_export():
    m = Metrics()
    m.describe("x_total", "teste")
    for i in range(100):
        m.inc("x_total", kind="a")
        m.observe("lat", i / 1000)
    assert m.value("x_total", kind="a") == 100
    q = m.quantiles("lat")
    assert q["p50"] == 0.05 and q["p99"] == 0.099 and q["n"] == 100
    text = m.prometheus()
    assert "# HELP x_total teste" in text and "# TYPE lat histogram" in text
    assert 'lat_bucket{le="+Inf"} 100' in text and "lat_count 100" in text
    for line in text.splitlines():
        assert line.startswith("#") or LINE.match(line), line


def test_cardinality_is_bounded():
    m = Metrics(max_series=10)
    for i in range(1000):
        m.inc("c", user=str(i))
    assert len(m._counters) <= 11 and m.total("c") == 1000


def test_label_values_are_escaped():
    m = Metrics()
    m.inc("c", v='a"b\\c\nd')
    assert 'v="a\\"b\\\\c d"' in m.prometheus()


def test_coordinator_answers_operational_questions():
    m = Metrics()
    calls = {"n": 0}

    def flaky(t):
        calls["n"] += 1
        if calls["n"] % 4 == 0:
            raise TimeoutError("lento")
        return sum(t.payload)

    c = Coordinator([FunctionSpecialist("calc", ("math",), flaky)], AdaptiveRouter(seed=1), max_attempts=2, metrics=m)
    for i in range(40):
        c.run(Task(id=f"t{i}", category="math.add", payload=[i, 1]))
    assert m.total("maestro_tasks_total") == 40                       # quantas tarefas
    assert m.quantiles("maestro_task_seconds")["n"] == 40              # latência p50/p95/p99
    assert m.total("maestro_selected_total") >= 40                     # qual especialista
    assert m.value("maestro_attempts_total", specialist="calc", result="timeout") > 0  # taxa de falhas
    assert m.total("maestro_retries_total") > 0
    txt = m.prometheus()
    assert "t17" not in txt and "[17, 1]" not in txt                   # nada de conteúdo/ids de tarefa


def test_quarantine_and_adaptation_events_are_counted():
    from maestro import benchmark as B
    m = Metrics()
    sc, seed = B.SCENARIOS["adversarial_feedback"], 0
    r = B.run_once(sc, "adaptive_audit", seed)  # referência: quantas quarentenas o benchmark registra
    orig = B.Coordinator

    class Instrumented(orig):
        def __init__(self, *a, **kw):
            super().__init__(*a, **{**kw, "metrics": m})

    B.Coordinator = Instrumented
    try:
        r2 = B.run_once(sc, "adaptive_audit", seed)
    finally:
        B.Coordinator = orig
    assert r2["events"]["verifier_quarantines"] == r["events"]["verifier_quarantines"] >= 1
    assert m.value("maestro_events_total", type="verifier_quarantine") == r["events"]["verifier_quarantines"]
    assert m.value("maestro_last_event_timestamp_seconds", type="verifier_quarantine") > 0


def test_process_store_queue_gauges(tmp_path):
    from maestro.memory import Episode, ExperienceStore
    from maestro.workqueue import WorkQueue
    m = Metrics()
    process_gauges(m)
    assert m.value("maestro_process_cpu_seconds") >= 0
    if sys.platform != "win32":  # sem /proc nem resource no Windows: RSS não é exportado
        assert m.value("maestro_process_rss_bytes") > 0
    s = ExperienceStore(max_episodes=5)
    for i in range(20):
        s.record(Episode(f"t{i}", "a.b", "x", 1, True, 1.0, 0, 0, None, {}))
    store_gauges(m, s)
    assert m.value("maestro_store_rows", table="episodes") <= 6
    q = WorkQueue(str(tmp_path / "q.db"))
    q.enqueue(1)
    q.claim("w1")
    queue_gauges(m, q)
    assert m.value("maestro_queue_tasks", status="leased") == 1


def test_thread_safety():
    m = Metrics()
    ts = [threading.Thread(target=lambda: [m.inc("c") or m.observe("h", 0.01) for _ in range(5000)]) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert m.total("c") == 40000 and "h_count 40000" in m.prometheus()


def _serve():
    from maestro.server import MaestroServer
    srv = MaestroServer(("127.0.0.1", 0))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def test_metrics_endpoint_reachable_over_http():
    """Regressão: /metrics ficava atrás do filtro "/api/" e respondia 404 (nunca foi exercitado por HTTP)."""
    import urllib.request
    srv, base = _serve()
    try:
        with urllib.request.urlopen(base + "/metrics", timeout=10) as r:
            body = r.read().decode()
            assert r.status == 200 and r.headers["Content-Type"].startswith("text/plain")
        assert "maestro_sessions" in body and "maestro_rejected_connections" in body
        assert "Set-Cookie" not in dict(r.headers)
        for path in ("/api/live", "/api/health", "/api/ready"):
            with urllib.request.urlopen(base + path, timeout=10) as r:
                assert r.status == 200
    finally:
        srv.shutdown()
        srv.server_close()


def test_readiness_reports_saturation():
    from maestro.server import MaestroServer
    srv = MaestroServer(("127.0.0.1", 0))
    try:
        assert srv.readiness() == (True, "ok")
        while srv.scenario_slots.acquire(blocking=False):
            pass
        assert srv.readiness() == (False, "cenários no limite")
        srv.scenario_slots.release()
        while srv.conn_slots.acquire(blocking=False):
            pass
        assert srv.readiness() == (False, "conexões no limite")
    finally:
        srv.server_close()
