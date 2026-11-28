"""Testes de carga: limites folgados para detectar regressões grosseiras de desempenho."""
import time

from maestro import AdaptiveRouter, Coordinator, Episode, ExperienceStore
from maestro.benchmark import SCENARIOS, default_roster, task_stream


def test_coordinator_throughput():
    tasks = task_stream(SCENARIOS["drift"], 0) * 10  # 9000 tarefas
    c = Coordinator(default_roster(0), AdaptiveRouter(change_detection=True))
    t0 = time.perf_counter()
    c.run_many(tasks)
    rate = len(tasks) / (time.perf_counter() - t0)
    print(f"\n{rate:.0f} tarefas/s")
    assert rate > 1000


def test_memory_write_throughput_and_integrity(tmp_path):
    m = ExperienceStore(str(tmp_path / "load.sqlite3"))
    t0 = time.perf_counter()
    for i in range(3000):
        m.record(Episode(f"t{i}", "math.a", "s", 0, True, 1.0, 1.0, 0.1, None, {"s": 0.5}))
    rate = 3000 / (time.perf_counter() - t0)
    print(f"\n{rate:.0f} episódios/s")
    # Limite folgado: no Windows (GitHub Actions) foram medidos ~284/s; no Linux ~3600/s.
    assert rate > 100 and m.verify_chain() == (True, None)
    m.close()
