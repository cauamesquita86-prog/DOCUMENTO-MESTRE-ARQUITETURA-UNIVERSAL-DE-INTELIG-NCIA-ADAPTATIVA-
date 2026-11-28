#!/usr/bin/env python3
"""Medições de desempenho reproduzíveis (latência, vazão, overhead de isolamento, recuperação).

    python scripts/perf.py
"""
import statistics
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from maestro import AdaptiveRouter, Coordinator, ExperienceStore, Episode, IsolatedSpecialist, Task, ToolSpecialist  # noqa: E402
from maestro.benchmark import SCENARIOS, default_roster, task_stream  # noqa: E402


def best(fn, reps=5):
    return min(fn() for _ in range(reps))


def core_throughput():
    tasks = task_stream(SCENARIOS["drift"], 0) * 5
    def once():
        c = Coordinator(default_roster(0), AdaptiveRouter(change_detection=True))
        t0 = time.perf_counter(); c.run_many(tasks); return time.perf_counter() - t0
    return len(tasks) / best(once)


def core_threads(n=8):
    tasks = task_stream(SCENARIOS["drift"], 0)
    c = Coordinator(default_roster(0), AdaptiveRouter(change_detection=True))
    ths = [threading.Thread(target=c.run_many, args=(tasks,)) for _ in range(n)]
    t0 = time.perf_counter()
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    return n * len(tasks) / (time.perf_counter() - t0)


def memory_rate(path):
    m = ExperienceStore(path)
    t0 = time.perf_counter()
    for i in range(3000):
        m.record(Episode(f"t{i}", "c", "s", 0, True, 1.0, 1.0, 0.1, None, {}))
    r = 3000 / (time.perf_counter() - t0); m.close(); return r


def call_latency():
    t = Task("t", "math.arith", "17 * 23", 391)
    tool = ToolSpecialist()
    tool.solve(t)  # aquecimento
    lat_in, lat_iso = [], []
    for _ in range(2000):
        t0 = time.perf_counter(); tool.solve(t); lat_in.append(time.perf_counter() - t0)
    with IsolatedSpecialist("maestro.faults:exact", timeout=10) as w:
        for _ in range(50):
            w.solve(t)  # aquecimento
        for _ in range(2000):
            t0 = time.perf_counter(); w.solve(t); lat_iso.append(time.perf_counter() - t0)
    return statistics.median(lat_in), statistics.median(lat_iso), sorted(lat_iso)[int(.99*len(lat_iso))]


def startup_and_recovery():
    t0 = time.perf_counter(); w = IsolatedSpecialist("maestro.faults:flaky_crash", factory_kwargs={"every": 2}, timeout=10)
    start = time.perf_counter() - t0
    t = Task("t", "math.arith", "1 + 1", 2)
    w.solve(t)
    try:
        w.solve(t)
    except Exception:
        pass
    t0 = time.perf_counter(); w.solve(t); recover = time.perf_counter() - t0
    hang = IsolatedSpecialist("maestro.faults:hang", timeout=0.5, grace=0.5)
    t0 = time.perf_counter()
    try:
        hang.solve(t)
    except Exception:
        pass
    kill = time.perf_counter() - t0
    w.close(); hang.close()
    return start, recover, kill


if __name__ == "__main__":
    import os
    import tempfile
    print(f"núcleo, 1 thread: {core_throughput():,.0f} tarefas/s")
    print(f"núcleo, 8 threads (mesma instância): {core_threads():,.0f} tarefas/s")
    print(f"memória em arquivo: {memory_rate(os.path.join(tempfile.mkdtemp(), 'p.sqlite3')):,.0f} episódios/s")
    a, b, c = call_latency()
    print(f"latência por chamada — em processo: {a*1e6:.1f} µs · isolado: {b*1e6:.0f} µs (p99 {c*1e6:.0f} µs)")
    s, r, k = startup_and_recovery()
    print(f"inicialização de processo isolado: {s:.3f}s · recuperação após queda: {r:.3f}s · timeout 0,5s + encerramento: {k:.3f}s")
