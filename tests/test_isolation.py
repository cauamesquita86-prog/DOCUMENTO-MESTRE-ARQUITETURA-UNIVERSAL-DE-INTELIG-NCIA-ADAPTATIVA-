"""Isolamento por processo e timeout efetivo — execuções REAIS de processos
(sem mocks). Cada teste corresponde a um cenário obrigatório do P1/P3.

Limite operacional verificado: uma chamada que excede o prazo termina em
``timeout + grace (+ kill_wait se precisar de SIGKILL)`` e não deixa
processo vivo.
"""

import os
import sys
import threading
import time

import pytest

from maestro import AdaptiveRouter, Coordinator, RuleBasedRouter, Task
from maestro.isolation import (ExecutionTimeout, IsolatedSpecialist, ProcessCrashed, ProtocolError, RemoteError,
                               StartupTimeout, WorkerUnavailable)

T = Task("t1", "math.arith", "6 * 7", 42)
MARGIN = 3.0  # folga para runners de CI lentos (spawn no Windows/macOS)


def iso(factory, **kw):
    kw.setdefault("timeout", 2.0)
    kw.setdefault("grace", 0.5)
    return IsolatedSpecialist(f"maestro.faults:{factory}", **kw)


def assert_dead(w):
    st = w.status()
    assert not st["alive"], st


def test_01_normal_operation_and_metadata():
    with iso("exact") as w:
        out = w.solve(T)
        assert out.value == 42
        assert w.describe()["isolation"] == "process"
        assert w.status()["pid"] != os.getpid()
        assert w.ping() < 5


def test_02_exception_inside_specialist():
    with iso("raises") as w:
        with pytest.raises(RemoteError, match="falha injetada"):
            w.solve(T)
        assert w.status()["alive"]  # exceção não mata o processo


def test_03_unexpected_process_exit():
    with iso("crashes") as w:
        with pytest.raises(ProcessCrashed, match="exitcode=13"):
            w.solve(T)
        assert_dead(w)


def test_04_infinite_loop_is_killed_within_limit():
    with iso("hang", timeout=0.5) as w:
        t0 = time.monotonic()
        with pytest.raises(ExecutionTimeout):
            w.solve(T)
        assert time.monotonic() - t0 < 0.5 + 0.5 + MARGIN
        assert_dead(w)


def test_05_unresponsive_specialist():
    with iso("sleeps", timeout=0.5) as w:
        with pytest.raises(ExecutionTimeout):
            w.solve(T)
        assert_dead(w)


@pytest.mark.skipif(os.name != "posix", reason="SIGTERM ignorável só existe no POSIX")
def test_06_process_ignoring_cancellation_is_force_killed():
    with iso("ignores_sigterm", timeout=0.5, grace=0.3) as w:
        t0 = time.monotonic()
        with pytest.raises(ExecutionTimeout):
            w.solve(T)
        assert time.monotonic() - t0 < 0.5 + 0.3 + MARGIN
        assert w.status()["kills"] == 1  # precisou escalar para SIGKILL
        assert_dead(w)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="RLIMIT_AS só é confiável no Linux")
def test_07_excessive_memory_is_contained():
    with iso("memory_hog", memory_limit_mb=300, factory_kwargs={"mb": 2048}) as w:
        with pytest.raises((RemoteError, ProcessCrashed)):
            w.solve(T)
    with iso("exact") as other:  # o núcleo segue funcional
        assert other.solve(T).value == 42


def test_08_restart_after_failure_and_restart_budget():
    with iso("flaky_crash", factory_kwargs={"every": 2}, max_restarts=2, restart_window=60) as w:
        assert w.solve(T).value == 42
        with pytest.raises(ProcessCrashed):
            w.solve(T)  # 2ª chamada mata o processo
        assert w.solve(T).value == 42  # reiniciado automaticamente (contador do filho zera)
        with pytest.raises(ProcessCrashed):
            w.solve(T)
        assert w.solve(T).value == 42  # 2º reinício
        with pytest.raises(ProcessCrashed):
            w.solve(T)
        with pytest.raises(WorkerUnavailable):
            w.solve(T)  # orçamento de reinícios esgotado
        assert not w.available()
        w.reset()
        assert w.solve(T).value == 42


def test_09_broken_channel_while_idle_recovers_transparently():
    with iso("exact") as w:
        old = w.status()["pid"]
        w._proc.kill()  # comunicação interrompida por fora, com o especialista ocioso
        w._proc.join(5)
        assert w.solve(T).value == 42  # morte detectada antes do envio: reinício transparente
        assert w.status()["restarts"] == 1 and w.status()["pid"] != old
        assert any(e["type"] == "restarting" for e in w.events)
    # interrupção DURANTE a chamada é coberta por test_03 (ProcessCrashed)


def test_10_invalid_messages():
    with iso("unserializable") as w:
        with pytest.raises(ProtocolError, match="JSON"):
            w.solve(T)
    with iso("exact") as w:
        with pytest.raises(ProtocolError, match="serializável"):
            w.solve(Task("x", "math.arith", object(), None))
        assert w.solve(T).value == 42


def test_11_startup_failures():
    with pytest.raises(Exception, match="falha ao criar"):
        IsolatedSpecialist("maestro.faults:nao_existe", timeout=1)
    with pytest.raises(ValueError):
        IsolatedSpecialist("sem_dois_pontos", timeout=1)
    with pytest.raises(StartupTimeout):
        IsolatedSpecialist("maestro.faults:exact", start_timeout=0.0001)


def test_12_many_specialists_in_parallel_and_simultaneous_timeouts():
    workers = [iso("exact", name=f"ok{i}") for i in range(4)] + [iso("hang", name=f"h{i}", timeout=0.5) for i in range(3)]
    results, errors = {}, {}

    def call(w):
        try:
            results[w.name] = w.solve(T).value
        except Exception as e:
            errors[w.name] = type(e).__name__

    t0 = time.monotonic()
    ths = [threading.Thread(target=call, args=(w,)) for w in workers]
    for t in ths:
        t.start()
    for t in ths:
        t.join(30)
    elapsed = time.monotonic() - t0
    try:
        assert results == {f"ok{i}": 42 for i in range(4)}
        assert errors == {f"h{i}": "ExecutionTimeout" for i in range(3)}
        assert elapsed < 0.5 + 0.5 + MARGIN  # os 3 timeouts correram em paralelo, não em série
    finally:
        for w in workers:
            w.close()


def test_13_core_stays_available_when_specialist_fails():
    """Sistema: núcleo + roteador adaptativo + especialistas isolados que travam e morrem."""
    hang = iso("hang", timeout=0.3)
    crash = iso("crashes")
    good = iso("exact")
    try:
        c = Coordinator([hang, crash, good], RuleBasedRouter({"math": hang.name}, default=good.name),
                        max_attempts=3, breaker_threshold=2)
        out = c.run(T)
        assert out.success and out.specialist == good.name and out.attempts >= 2
        kinds = []
        for i in range(4):
            c2 = Coordinator([crash, good], RuleBasedRouter({"math": crash.name}, default=good.name), max_attempts=2)
            o = c2.run(Task(f"x{i}", "math.arith", "1 + 1", 2))
            kinds.append(o.success)
        assert all(kinds)
        # regra fixa FORÇA o especialista travado: o circuito precisa abrir e isolá-lo
        c3 = Coordinator([hang, good], RuleBasedRouter({"math": hang.name}, default=good.name),
                         max_attempts=2, breaker_threshold=2, breaker_reset=1e9)
        outs = [c3.run(Task(f"y{i}", "math.arith", "2 + 2", 4)) for i in range(6)]
        assert all(o.success for o in outs)
        assert c3.breaker(hang.name).state == "open"
        assert hang.status()["timeouts"] == 3  # 1 (c) + 2 (c3) e nunca mais chamado após abrir
        # o roteador adaptativo, por sua vez, aprende a evitar o especialista travado
        r = AdaptiveRouter(seed=0)
        c4 = Coordinator([hang, good], r, max_attempts=2, breaker_threshold=None)
        outs = [c4.run(Task(f"z{i}", "math.arith", "3 + 3", 6)) for i in range(15)]
        assert all(o.success for o in outs)
        assert r.expected_utility("math.arith", good) > r.expected_utility("math.arith", hang)
    finally:
        for w in (hang, crash, good):
            w.close()


def test_14_no_orphans_after_close():
    w = iso("sleeps", timeout=5)
    pid = w.status()["pid"]
    w.close()
    time.sleep(0.2)
    if os.name == "posix":
        with pytest.raises(OSError):
            os.kill(pid, 0)  # processo não existe mais
    assert_dead(w)


def test_15_queued_callers_respect_their_own_deadline():
    """Regressão (auditoria v0.5): três chamadas simultâneas ao MESMO processo travado levavam 0,5/1,1/1,7 s
    com prazo de 0,5 s, porque esperavam na fila sem prazo. Agora quem espera desiste no prazo (WorkerBusy)."""
    from maestro.isolation import WorkerBusy
    with iso("hang", timeout=0.5, grace=0.3) as w:
        res = []
        gate = threading.Barrier(3)

        def call():
            gate.wait(10)  # os três chegam juntos: dois precisam esperar na fila
            t0 = time.monotonic()
            try:
                w.solve(T)
            except Exception as e:
                res.append((type(e), time.monotonic() - t0))

        ths = [threading.Thread(target=call) for _ in range(3)]
        for t in ths:
            t.start()
        for t in ths:
            t.join(30)
        kinds = [k.__name__ for k, _ in res]
        assert set(kinds) <= {"ExecutionTimeout", "WorkerBusy"} and "ExecutionTimeout" in kinds, kinds
        assert "WorkerBusy" in kinds, kinds  # sem prazo na fila, todos esperariam e estourariam em série
        assert all(d < 0.5 + 1.0 for k, d in res if k.__name__ == "WorkerBusy"), res  # desiste no próprio prazo
        assert all(d < 0.5 + 0.3 + MARGIN for _, d in res)
        assert issubclass(WorkerBusy, WorkerUnavailable)


@pytest.mark.skipif(os.name != "posix", reason="SIGKILL do pai e verificação de PID via os.kill(pid, 0)")
def test_16_child_dies_when_parent_is_killed_mid_call(tmp_path):
    """Regressão (auditoria v0.5): pai morto por SIGKILL durante uma chamada travada deixava o filho
    órfão a 100% de CPU para sempre. O filho agora vigia o pai e sai."""
    import subprocess
    script = tmp_path / "pai.py"
    script.write_text(
        "import os, sys, threading, time\n"
        f"sys.path.insert(0, {os.path.abspath('src')!r})\n"
        "from maestro.isolation import IsolatedSpecialist\n"
        "from maestro.types import Task\n"
        "if __name__ == '__main__':\n"
        "    w = IsolatedSpecialist('maestro.faults:hang', timeout=60)\n"
        "    print(w.status()['pid'], flush=True)\n"
        "    threading.Thread(target=lambda: w.solve(Task('t', 'math.arith', '1+1', 2)), daemon=True).start()\n"
        "    time.sleep(0.5)\n"
        "    os.kill(os.getpid(), 9)\n")
    out = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=60)
    child = int(out.stdout.split()[0])
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            os.kill(child, 0)
        except OSError:
            return
        time.sleep(0.1)
    os.kill(child, 9)
    pytest.fail("processo filho continuou vivo após a morte do pai")


def test_17_busy_is_not_a_defect_for_breaker_or_learning():
    from maestro.coordinator import classify_error
    from maestro.isolation import WorkerBusy
    assert classify_error(WorkerBusy("x")) == "busy"
    from maestro.coordinator import TECHNICAL_FAILURES
    assert "busy" not in TECHNICAL_FAILURES
