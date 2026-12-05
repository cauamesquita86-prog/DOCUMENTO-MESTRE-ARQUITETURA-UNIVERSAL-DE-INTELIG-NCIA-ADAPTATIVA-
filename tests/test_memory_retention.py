"""Retenção por volume da memória de experiência: limites, agregação, reinício, falha no meio, concorrência."""

import os
import sqlite3
import subprocess
import sys
import threading
import time

import pytest

from maestro.memory import Episode, ExperienceStore
from maestro.routing import AdaptiveRouter

SRC = os.path.join(os.path.dirname(__file__), "..", "src")


def ep(i, cat="text.upper", spec="a", q=None, err=None):
    return Episode(f"t{i}", cat, spec, 1, q is not None and q >= 0.5, q if q is not None else (i % 10) / 10,
                   0.01, 0.002, err, {})


def test_validation():
    for bad in (0, -1, True, 1.5):
        with pytest.raises(ValueError):
            ExperienceStore(max_episodes=bad)
    with pytest.raises(ValueError):
        ExperienceStore(compact_slack=2)


def test_bounded_and_statistics_preserved():
    full, cap = ExperienceStore(), ExperienceStore(max_episodes=100, compact_slack=0.1)
    for i in range(5000):
        e = ep(i, cat=f"d.c{i % 3}", spec="ab"[i % 2], err="x" if i % 17 == 0 else None)
        full.record(e)
        cap.record(e)
        assert cap.size()["episodes"] <= 110
    assert cap.size()["episodes"] >= 100
    a = {(r["category"], r["specialist"]): r for r in full.stats()}
    b = {(r["category"], r["specialist"]): r for r in cap.stats()}
    assert a.keys() == b.keys()
    for k in a:  # média, contagem e erros iguais ao armazenamento sem limite
        assert a[k]["n"] == b[k]["n"] and a[k]["errors"] == b[k]["errors"]
        for f in ("mean_quality", "mean_cost", "mean_latency"):
            assert a[k][f] == pytest.approx(b[k][f], rel=1e-9)
    assert cap.verify_chain() == (True, None)
    assert cap.check_integrity()["chain"]


def test_recent_episodes_and_failures_are_the_newest():
    s = ExperienceStore(max_episodes=50, compact_slack=0.0)
    for i in range(500):
        s.record(ep(i, err="boom" if i == 499 else None))
    ids = [e.task_id for e in s.episodes()]
    assert ids == [f"t{i}" for i in range(450, 500)]
    assert s.failures(1)[0].task_id == "t499"


def test_restart_keeps_limits_and_summary(tmp_path):
    p = str(tmp_path / "m.db")
    with ExperienceStore(p, max_episodes=20) as s:
        for i in range(300):
            s.record(ep(i))
        before = s.stats()
    with ExperienceStore(p, max_episodes=20) as s:
        assert s.stats() == before
        for i in range(300, 600):
            s.record(ep(i))
        assert s.size()["episodes"] <= 22
        assert sum(r["n"] for r in s.stats()) == 600
        assert s.verify_chain() == (True, None)


def test_replay_uses_summary_with_bounded_weight():
    s = ExperienceStore(max_episodes=10, compact_slack=0.0)
    for i in range(1000):
        s.record(ep(i, spec="good", q=0.9))
    r = AdaptiveRouter()
    assert s.replay_into(r, summary_weight=20) == 20 + 10


def test_events_bounded():
    s = ExperienceStore(max_events=30, compact_slack=0.0)
    for i in range(400):
        s.record_event("x", {"i": i})
    evs = s.events()
    assert len(evs) == 30 and evs[-1]["i"] == 399


def test_namespaces_isolated():
    s = ExperienceStore(max_episodes=10, compact_slack=0.0, namespace="a")
    for i in range(100):
        s.record(ep(i))
    other = ExperienceStore.__new__(ExperienceStore)
    other.__dict__.update(s.__dict__)
    other.namespace = "b"
    other._n_eps = None
    other.record(ep(1))
    assert other.size()["episodes"] == 1 and other.summaries() == []


def test_concurrent_write_read_compact():
    s = ExperienceStore(max_episodes=200, compact_slack=0.05)
    errors = []

    def writer(k):
        try:
            for i in range(1500):
                s.record(ep(k * 10000 + i))
        except Exception as e:  # pragma: no cover
            errors.append(e)

    def reader():
        try:
            for _ in range(300):
                s.stats()
                s.episodes(limit=50)
        except Exception as e:  # pragma: no cover
            errors.append(e)

    ts = [threading.Thread(target=writer, args=(k,)) for k in range(4)] + [threading.Thread(target=reader)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errors
    assert sum(r["n"] for r in s.stats()) == 6000
    assert s.verify_chain() == (True, None)


def test_crash_during_compaction_loses_nothing(tmp_path):
    """SIGKILL em processo que compacta sem parar: depois, contagem total = episódios confirmados."""
    p = str(tmp_path / "c.db")
    log = str(tmp_path / "ok.txt")
    code = (
        "import sys; sys.path.insert(0, %r)\n"
        "from maestro.memory import ExperienceStore, Episode\n"
        "s = ExperienceStore(%r, max_episodes=50, compact_slack=0.0)\n"
        "f = open(%r, 'a', buffering=1)\n"
        "i = 0\n"
        "while True:\n"
        "    s.record(Episode('t%%d' %% i, 'd.c', 'a', 1, True, 0.5, 0.0, 0.0, None, {}))\n"
        "    f.write('x\\n'); i += 1\n" % (SRC, p, log))
    for _ in range(4):
        proc = subprocess.Popen([sys.executable, "-c", code])
        time.sleep(1.2)
        proc.kill()  # SIGKILL (TerminateProcess no Windows)
        proc.wait()
    confirmed = sum(1 for _ in open(log))
    with ExperienceStore(p) as s:
        assert s.check_integrity()["sqlite"] and s.verify_chain() == (True, None)
        total = sum(r["n"] for r in s.stats())
    # cada linha do log foi escrita após o commit; no máximo 1 commit por processo sem linha no log
    assert confirmed <= total <= confirmed + 4
    assert sqlite3.connect(p).execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_router_events_bounded_and_coordinator_sees_all_new():
    from maestro.coordinator import Coordinator
    from maestro.specialists import FunctionSpecialist

    r = AdaptiveRouter()
    r.MAX_EVENTS = 10
    c = Coordinator([FunctionSpecialist("a", ("*",), lambda t: "x")], r, max_history=1000)
    for i in range(37):
        r.events.append({"type": "regime_change", "category": "c", "specialist": "a", "direction": "down", "update": i})
        if len(r.events) > r.MAX_EVENTS:
            k = len(r.events) - r.MAX_EVENTS // 2
            del r.events[:k]
            r.events_dropped += k
        c._collect_router_events()
    got = [e["update"] for e in c.events if e["type"] == "regime_change"]
    assert got == list(range(37)) and len(r.events) <= 10
