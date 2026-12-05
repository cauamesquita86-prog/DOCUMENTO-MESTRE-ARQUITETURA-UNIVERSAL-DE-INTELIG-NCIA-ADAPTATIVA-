"""Fila durável entre processos: idempotência, leases, cerca, dead-letter, backpressure, SIGKILL de workers."""

import json
import os
import subprocess
import sys
import time

import pytest

from maestro.workqueue import QueueFull, StaleLease, WorkQueue, run_worker

SRC = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_memory_path_refused_and_validation(tmp_path):
    with pytest.raises(ValueError):
        WorkQueue(":memory:")
    with pytest.raises(ValueError):
        WorkQueue(str(tmp_path / "q"), lease_seconds=0)


def test_duplicate_message_is_idempotent(tmp_path):
    q = WorkQueue(str(tmp_path / "q.db"))
    a = q.enqueue({"x": 1}, key="k1")
    assert q.enqueue({"x": 999}, key="k1") == a
    assert q.stats()["pending"] == 1
    lease = q.claim("w")
    assert lease.payload == {"x": 1}


def test_backpressure(tmp_path):
    q = WorkQueue(str(tmp_path / "q.db"), max_pending=3)
    for i in range(3):
        q.enqueue(i)
    with pytest.raises(QueueFull):
        q.enqueue(99)
    q.complete(q.claim("w"), "ok")
    q.enqueue(100)  # abriu vaga


def test_priority_then_fifo(tmp_path):
    q = WorkQueue(str(tmp_path / "q.db"))
    q.enqueue("a", key="a")
    q.enqueue("b", key="b", priority=5)
    q.enqueue("c", key="c")
    assert [q.claim("w").key for _ in range(3)] == ["b", "a", "c"]


def test_slow_worker_loses_lease_and_cannot_overwrite(tmp_path):
    c = Clock()
    q = WorkQueue(str(tmp_path / "q.db"), lease_seconds=10, clock=c)
    q.enqueue("job", key="j")
    slow = q.claim("slow")
    c.t += 11  # lease vencido (worker lento ou sem conexão)
    fast = q.claim("fast")
    assert fast.token > slow.token and fast.attempt == 2
    q.complete(fast, "certo")
    with pytest.raises(StaleLease):
        q.complete(slow, "atrasado")
    with pytest.raises(StaleLease):
        q.heartbeat(slow)
    assert q.result("j")["result"] == "certo"


def test_heartbeat_keeps_long_task(tmp_path):
    c = Clock()
    q = WorkQueue(str(tmp_path / "q.db"), lease_seconds=10, clock=c)
    q.enqueue("job", key="j")
    lease = q.claim("w")
    for _ in range(5):
        c.t += 8
        q.heartbeat(lease)
    assert q.claim("other") is None
    q.complete(lease, 1)


def test_dead_letter_after_failures_and_requeue(tmp_path):
    c = Clock()
    q = WorkQueue(str(tmp_path / "q.db"), lease_seconds=10, max_attempts=2, clock=c)
    q.enqueue("bad", key="b")
    assert q.fail(q.claim("w"), "erro 1") == "pending"
    assert q.fail(q.claim("w"), "erro 2") == "dead"
    assert q.claim("w") is None
    assert q.dead_letters() == [{"key": "b", "attempts": 2, "error": "erro 2"}]
    q.enqueue("x", key="lost")
    q.claim("w")
    c.t += 11
    q.enqueue("y", key="y2")
    q.claim("w")  # reentrega "lost" (tentativa 2)
    c.t += 11
    q.claim("w")
    assert {d["key"] for d in q.dead_letters()} >= {"b"}
    assert q.requeue_dead("b") and q.claim("w").key in {"b", "y2", "lost"}


def test_handler_exception_is_retried_then_succeeds(tmp_path):
    q = WorkQueue(str(tmp_path / "q.db"), max_attempts=3)
    q.enqueue({"n": 1}, key="flaky")
    calls = []

    def h(p):
        calls.append(p)
        if len(calls) < 3:
            raise TimeoutError("transitório")
        return "ok"

    assert run_worker(q, "w", h, idle_exit=0.05) == 1
    assert q.result("flaky") == {"status": "done", "result": "ok", "error": None, "attempts": 3}


def test_maestro_coordinator_inside_worker(tmp_path):
    """Workers executam o Maestro de verdade (especialistas simulados) e o resultado fica na fila."""
    q = WorkQueue(str(tmp_path / "q.db"))
    for i in range(20):
        q.enqueue({"category": "math.add", "payload": [i, i]}, key=f"t{i}")
    from maestro.coordinator import Coordinator
    from maestro.routing import AdaptiveRouter
    from maestro.specialists import FunctionSpecialist
    from maestro.tasks import Task
    coord = Coordinator([FunctionSpecialist("calc", ("math",), lambda t: sum(t.payload))], AdaptiveRouter())

    def h(p):
        out = coord.run(Task(id=f"x{p['payload'][0]}", category=p["category"], payload=p["payload"]))
        return {"answer": out.value, "specialist": out.specialist, "success": out.success}

    assert run_worker(q, "w", h, idle_exit=0.05) == 20
    assert q.result("t7")["result"] == {"answer": 14, "specialist": "calc", "success": True}


WORKER = r"""
import sys, os, time, json
sys.path.insert(0, %(src)r)
from maestro.workqueue import WorkQueue, run_worker
q = WorkQueue(%(db)r, lease_seconds=%(lease)s, max_attempts=5)
log = open(%(log)r + "." + str(os.getpid()), "a", buffering=1)  # um arquivo por processo (append não é atômico no Windows)
def h(p):
    log.write(json.dumps(p) + "\n")          # efeito colateral observável (execução)
    time.sleep(p.get("sleep", 0.002))
    return p["i"] * 2
run_worker(q, sys.argv[1], h, idle_exit=1.5)
"""


def _spawn(tmp_path, name, lease=1.0):
    code = WORKER % {"src": SRC, "db": str(tmp_path / "q.db"), "lease": lease, "log": str(tmp_path / "exec.log")}
    return subprocess.Popen([sys.executable, "-c", code, name])


def test_multiprocess_workers_with_sigkill_and_duplicate_names(tmp_path):
    q = WorkQueue(str(tmp_path / "q.db"), max_attempts=5)
    n = 400
    for i in range(n):
        q.enqueue({"i": i}, key=f"k{i}")
    q.enqueue({"i": 0}, key="k0")  # mensagem repetida: não duplica
    procs = [_spawn(tmp_path, f"w{k % 3}") for k in range(4)]  # nomes duplicados de propósito
    time.sleep(0.6)
    procs[0].kill()  # SIGKILL (TerminateProcess no Windows)  # worker indisponível no meio do trabalho
    procs[0].wait()
    procs.append(_spawn(tmp_path, "w-recover"))
    deadline = time.time() + 60
    while time.time() < deadline and (q.stats()["pending"] or q.stats()["leased"]):
        time.sleep(0.2)
    for p in procs[1:]:
        p.wait(timeout=30)
    st = q.stats()
    assert st["done"] == n and st["dead"] == 0 and st["pending"] == 0
    for i in range(n):
        assert q.result(f"k{i}")["result"] == i * 2
    executed = [json.loads(line)["i"] for f in tmp_path.glob("exec.log.*") for line in open(f)]
    # pelo menos uma vez: tudo executado; duplicação limitada às tarefas do worker morto (no máx. 1 em curso)
    assert set(executed) == set(range(n))
    assert len(executed) - n <= 1


def test_slow_workers_reclaimed_across_processes(tmp_path):
    q = WorkQueue(str(tmp_path / "q.db"), max_attempts=5)
    for i in range(10):
        q.enqueue({"i": i, "sleep": 1.0 if i < 2 else 0.01}, key=f"s{i}")  # 2 tarefas mais longas que o lease
    procs = [_spawn(tmp_path, f"w{k}", lease=0.4) for k in range(3)]
    for p in procs:
        p.wait(timeout=60)
    st = q.stats()
    # Garantias (independentes do escalonamento): a fila não trava, toda tarefa termina em UM estado final, as curtas
    # sempre concluem e só as longas podem ir para dead-letter. Se ninguém retomar uma longa antes de ela terminar,
    # o ack com o token ainda válido é legítimo (num runner lento isso ocorreu: 9 concluídas) — não é duplicação.
    assert st["done"] + st["dead"] == 10 and st["pending"] == 0 and st["leased"] == 0
    dead = {d["key"] for d in q.dead_letters()}
    assert dead <= {"s0", "s1"} and st["dead"] == len(dead)


def test_effect_runs_at_most_once_across_redelivery(tmp_path):
    from maestro.workqueue import EffectUncertain
    c = Clock()
    q = WorkQueue(str(tmp_path / "q.db"), lease_seconds=10, max_attempts=5, clock=c)
    q.enqueue({"to": "x"}, key="mail")
    calls = []
    a = q.claim("w1")
    assert q.effect(a, "enviar", lambda: calls.append(1) or "id-1") == "id-1"
    c.t += 11  # w1 morre ANTES de complete: lease vence, tarefa é reentregue
    b = q.claim("w2")
    assert q.effect(b, "enviar", lambda: calls.append(2) or "id-2") == "id-1"  # não reexecuta: devolve o gravado
    q.complete(b, "ok")
    assert calls == [1]
    # efeito iniciado e nunca confirmado: a reentrega NÃO o repete às cegas
    q.enqueue({}, key="pay")
    d = q.claim("w1")
    with pytest.raises(RuntimeError):
        q.effect(d, "cobrar", lambda: (_ for _ in ()).throw(RuntimeError("morreu no meio")))
    c.t += 11
    e = q.claim("w2")
    with pytest.raises(EffectUncertain):
        q.effect(e, "cobrar", lambda: calls.append(3))
    assert 3 not in calls and q.uncertain_effects()[0]["task"] == "pay"
    assert q.effect(e, "cobrar", lambda: "refeito", retry_uncertain=True) == "refeito"  # opt-in (destino idempotente)


def test_effect_requires_current_lease(tmp_path):
    c = Clock()
    q = WorkQueue(str(tmp_path / "q.db"), lease_seconds=10, clock=c)
    q.enqueue({}, key="k")
    old = q.claim("lento")
    c.t += 11
    q.claim("novo")
    with pytest.raises(StaleLease):
        q.effect(old, "x", lambda: 1)


EFFECT_WORKER = r"""
import os, sys
sys.path.insert(0, %(src)r)
from maestro.workqueue import WorkQueue, run_worker
q = WorkQueue(%(db)r, lease_seconds=0.5, max_attempts=4)
def h(p, lease):
    def act():
        with open(%(log)r + "." + str(os.getpid()), "a") as f:
            f.write(p["k"] + "\n")
        if p["k"] == "die" and lease.attempt == 1:
            os._exit(9)  # morre DEPOIS do efeito e ANTES de registrá-lo
        return "ok"
    return q.effect(lease, "side", act)
run_worker(q, sys.argv[1], h, idle_exit=1.5)
"""


def test_effect_crash_window_goes_to_dead_letter_not_duplicated(tmp_path):
    q = WorkQueue(str(tmp_path / "q.db"), max_attempts=4)
    for k in ("a", "die", "b"):
        q.enqueue({"k": k}, key=k)
    code = EFFECT_WORKER % {"src": SRC, "db": str(tmp_path / "q.db"), "log": str(tmp_path / "fx")}
    p1 = subprocess.Popen([sys.executable, "-c", code, "w1"])
    p1.wait(timeout=60)
    p2 = subprocess.Popen([sys.executable, "-c", code, "w2"])
    p2.wait(timeout=60)
    effects = [line.strip() for f in tmp_path.glob("fx.*") for line in open(f)]
    assert effects.count("die") == 1  # o efeito incerto NÃO foi repetido
    st = q.stats()
    assert st["done"] == 2 and st["dead"] == 1
    assert q.dead_letters()[0]["key"] == "die" and "EffectUncertain" in q.dead_letters()[0]["error"]


def test_stats_flag_expired_leases_and_uncertain_effects(tmp_path):
    from maestro.observability import Metrics, queue_gauges
    c = Clock()
    q = WorkQueue(str(tmp_path / "q.db"), lease_seconds=10, clock=c)
    q.enqueue({}, key="a")
    lease = q.claim("w")
    with pytest.raises(RuntimeError):
        q.effect(lease, "x", lambda: (_ for _ in ()).throw(RuntimeError("caiu")))
    c.t += 11
    st = q.stats()
    assert st["expired_leases"] == 1 and st["uncertain_effects"] == 1
    m = Metrics()
    queue_gauges(m, q)
    assert m.value("maestro_queue_expired_leases") == 1 and m.value("maestro_queue_uncertain_effects") == 1
