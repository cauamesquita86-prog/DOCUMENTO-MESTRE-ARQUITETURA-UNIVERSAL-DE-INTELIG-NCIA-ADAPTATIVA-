"""Concorrência real: várias threads sobre a MESMA instância do núcleo.

Invariantes verificadas (perda silenciosa ou condição de corrida as quebram):
* cada tarefa produz exatamente um Outcome;
* nº de decisões == nº de tentativas == nº de episódios na memória;
* soma das observações no roteador == nº de atualizações esperadas;
* gasto do núcleo == soma exata dos custos dos Outcomes;
* orçamento nunca excedido; cadeia de hash íntegra; nenhum deadlock (join com prazo).
"""

import random
import threading
import time

import pytest

from maestro import (AdaptiveRouter, Coordinator, ExperienceStore, FunctionSpecialist, KnowledgeBase, Task,
                     ToolSpecialist)
from maestro.benchmark import default_roster
from maestro.tasks import make_task

CATS = ["math.arith", "math.sort", "text.reverse", "text.upper", "logic.bool"]


def _tasks(n, seed):
    rng = random.Random(seed)
    return [make_task(rng.choice(CATS), rng, f"s{seed}-{i}") for i in range(n)]


def _hammer(coord, n_threads, per_thread, seed=0, extra=None):
    outs, errors = [], []
    lock = threading.Lock()
    barrier = threading.Barrier(n_threads)

    def worker(k):
        try:
            barrier.wait(10)
            local = [coord.run(t) for t in _tasks(per_thread, seed * 1000 + k)]
            if extra:
                extra(k)
            with lock:
                outs.extend(local)
        except Exception as e:  # pragma: no cover
            errors.append(repr(e))

    ths = [threading.Thread(target=worker, args=(k,)) for k in range(n_threads)]
    for t in ths:
        t.start()
    for t in ths:
        t.join(120)
    assert not any(t.is_alive() for t in ths), "deadlock: threads não terminaram"
    assert not errors, errors
    return outs


@pytest.mark.parametrize("n_threads", [2, 10, 50, 100])
def test_shared_coordinator_invariants(n_threads):
    per = 2000 // n_threads
    mem = ExperienceStore(namespace=f"conc{n_threads}")
    router = AdaptiveRouter(seed=1, change_detection=True)
    coord = Coordinator(default_roster(0) + [ToolSpecialist()], router, memory=mem, max_attempts=2)
    outs = _hammer(coord, n_threads, per)
    n = n_threads * per
    assert len(outs) == n and len({o.task_id for o in outs}) == n
    attempts = sum(o.attempts for o in outs)
    assert len(coord.decisions) == attempts == coord.counters["attempts"]
    assert len(mem.episodes()) == attempts
    assert coord.counters["runs"] == n
    assert coord.counters["successes"] == sum(o.success for o in outs)
    assert sum(st.n for (ctx, _), st in router.stats().items() if "." in ctx) == attempts
    assert coord.spent == pytest.approx(sum(o.cost for o in outs))
    assert coord._reserved == pytest.approx(0.0, abs=1e-9)
    assert mem.verify_chain() == (True, None)
    mem.close()


def test_budget_never_exceeded_under_contention():
    spec = FunctionSpecialist("a", ("*",), lambda t: 1, cost=1.0)
    coord = Coordinator([spec], AdaptiveRouter(), budget=137.0)
    outs = []
    lk = threading.Lock()

    def worker():
        for i in range(40):
            o = coord.run(Task(f"{threading.get_ident()}-{i}", "x", None, 1))
            with lk:
                outs.append(o)

    ths = [threading.Thread(target=worker) for _ in range(25)]
    for t in ths:
        t.start()
    for t in ths:
        t.join(60)
    assert coord.spent <= 137.0
    assert sum(1 for o in outs if o.success) == 137  # exatamente o que cabia
    assert sum(1 for o in outs if o.error_kind == "budget") == 1000 - 137


def test_snapshots_during_operation_are_consistent():
    mem = ExperienceStore(namespace="snap")
    router = AdaptiveRouter(seed=3)
    coord = Coordinator(default_roster(0), router, memory=mem)
    stop = threading.Event()
    versions = []

    def snapshotter():
        while not stop.is_set():
            versions.append(mem.save_snapshot(router, "durante"))
            time.sleep(0.005)

    st = threading.Thread(target=snapshotter)
    st.start()
    _hammer(coord, 8, 150, seed=7)
    stop.set()
    st.join(10)
    assert len(versions) > 3
    for v in versions[:: max(1, len(versions) // 5)]:
        r = AdaptiveRouter()
        mem.load_snapshot(r, version=v)  # todo snapshot é carregável (estado nunca capturado pela metade)
        assert all(s.a >= 0 and s.b >= 0 for s in r.stats().values())
    mem.close()


def test_recovery_after_exceptions_under_concurrency():
    calls = {"n": 0}
    lk = threading.Lock()

    def flaky(task):
        with lk:
            calls["n"] += 1
            k = calls["n"]
        if k % 3 == 0:
            raise RuntimeError("falha intermitente")
        return 1

    coord = Coordinator([FunctionSpecialist("f", ("*",), flaky), FunctionSpecialist("ok", ("*",), lambda t: 1)],
                        AdaptiveRouter(seed=0), max_attempts=3, breaker_threshold=None)
    outs = []
    olk = threading.Lock()

    def worker(k):
        local = [coord.run(Task(f"{k}-{i}", "x", None, 1)) for i in range(100)]
        with olk:
            outs.extend(local)

    ths = [threading.Thread(target=worker, args=(k,)) for k in range(20)]
    for t in ths:
        t.start()
    for t in ths:
        t.join(60)
    assert len(outs) == 2000 and all(o.success for o in outs)
    assert coord.counters["technical_failures"] == sum(o.attempts - 1 for o in outs)


def test_knowledge_base_ids_unique_under_concurrency():
    kb = KnowledgeBase()
    ths = [threading.Thread(target=lambda: [kb.hypothesize("s", "p", "o", 0.5) for _ in range(200)]) for _ in range(20)]
    for t in ths:
        t.start()
    for t in ths:
        t.join(30)
    ids = [f["id"] for f in kb.to_list()]
    assert len(ids) == 4000 == len(set(ids))


def test_prolonged_stress_mixed_operations():
    """Estresse: 16 threads × 750 tarefas com memória em arquivo, snapshots e leituras simultâneas."""
    import tempfile
    import os
    d = tempfile.mkdtemp()
    mem = ExperienceStore(os.path.join(d, "stress.sqlite3"))
    router = AdaptiveRouter(seed=5, change_detection=True)
    coord = Coordinator(default_roster(1), router, memory=mem, max_attempts=2)

    def extra(k):
        if k % 4 == 0:
            mem.save_snapshot(router, f"t{k}")
        mem.stats()
        mem.failures(10)

    outs = _hammer(coord, 16, 750, seed=11, extra=extra)
    assert len(outs) == 12000
    assert len(mem.episodes()) == sum(o.attempts for o in outs)
    assert mem.check_integrity()["chain"] and mem.check_integrity()["sqlite"]
    mem.close()


def test_regression_race_budget_and_spent_with_slow_specialist():
    """Janela de corrida real: o especialista demora 2 ms. Sem reserva atômica, várias
    threads passam pela verificação de orçamento antes de alguém registrar o gasto."""
    spec = FunctionSpecialist("slow", ("*",), lambda t: time.sleep(0.002) or 1, cost=1.0)
    coord = Coordinator([spec], AdaptiveRouter(), budget=50.0)
    outs, lk = [], threading.Lock()

    def worker(k):
        local = [coord.run(Task(f"{k}-{i}", "x", None, 1)) for i in range(10)]
        with lk:
            outs.extend(local)

    ths = [threading.Thread(target=worker, args=(k,)) for k in range(30)]
    for t in ths:
        t.start()
    for t in ths:
        t.join(60)
    assert coord.spent <= 50.0, f"orçamento excedido: {coord.spent}"
    assert coord.spent == pytest.approx(sum(o.cost for o in outs))
    assert len(coord.decisions) == sum(o.attempts for o in outs)
