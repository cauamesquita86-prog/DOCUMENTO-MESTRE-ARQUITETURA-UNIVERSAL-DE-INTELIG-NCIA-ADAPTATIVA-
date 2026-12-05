"""Memória v2 (migração, integridade, concorrência, backup, expiração,
namespaces), portão de políticas e base de conhecimento epistêmica."""

import sqlite3
import threading

import pytest

from maestro import AdaptiveRouter, Coordinator, Episode, ExperienceStore, KnowledgeBase, PolicyGate
from maestro.benchmark import default_roster
from maestro.knowledge import probe_accuracy
from maestro.memory import SCHEMA_VERSION
from maestro.tasks import make_task
import random


def ep(i, cat="math.a", spec="s", q=1.0):
    return Episode(f"t{i}", cat, spec, 0, q >= 1, q, 1.0, 0.1, None, {"s": 0.5})


V1_SQL = """
CREATE TABLE episodes (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, run_id TEXT, task_id TEXT NOT NULL,
 category TEXT NOT NULL, specialist TEXT NOT NULL, attempt INTEGER NOT NULL, success INTEGER, quality REAL,
 cost REAL NOT NULL, latency REAL NOT NULL, error TEXT, scores TEXT);
CREATE TABLE snapshots (version INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, router TEXT NOT NULL,
 state TEXT NOT NULL, note TEXT, validated INTEGER NOT NULL DEFAULT 0);
INSERT INTO episodes (ts, run_id, task_id, category, specialist, attempt, success, quality, cost, latency, error, scores)
 VALUES (1.0, 'r', 't0', 'math.a', 's', 0, 1, 1.0, 1.0, 0.1, NULL, '{}');
"""


def test_migration_from_v01_database(tmp_path):
    path = str(tmp_path / "old.sqlite3")
    db = sqlite3.connect(path)
    db.executescript(V1_SQL)
    db.close()
    with ExperienceStore(path) as m:
        assert m.schema_version == SCHEMA_VERSION
        assert len(m.episodes()) == 1
        assert m.verify_chain() == (True, None)
        m.record(ep(1))
        assert m.check_integrity()["chain"]


def test_hash_chain_detects_tampering(tmp_path):
    path = str(tmp_path / "m.sqlite3")
    with ExperienceStore(path) as m:
        for i in range(5):
            m.record(ep(i))
        assert m.verify_chain() == (True, None)
    db = sqlite3.connect(path)
    db.execute("UPDATE episodes SET quality = 0.0 WHERE task_id = 't2'")
    db.commit()
    db.close()
    with ExperienceStore(path) as m:
        ok, bad = m.verify_chain()
        assert not ok and bad == 3


def test_namespaces_are_isolated(tmp_path):
    path = str(tmp_path / "m.sqlite3")
    a, b = ExperienceStore(path, namespace="app_a"), ExperienceStore(path, namespace="app_b")
    a.record(ep(1))
    b.record(ep(2))
    b.record(ep(3))
    assert len(a.episodes()) == 1 and len(b.episodes()) == 2
    r = AdaptiveRouter()
    a.save_snapshot(r, validated=True)
    with pytest.raises(LookupError):
        b.load_snapshot(AdaptiveRouter(), validated_only=True)
    assert a.verify_chain()[0] and b.verify_chain()[0]
    a.close()
    b.close()


def test_concurrent_writes_are_safe(tmp_path):
    m = ExperienceStore(str(tmp_path / "c.sqlite3"))
    errors = []

    def worker(k):
        try:
            for i in range(50):
                m.record(ep(k * 1000 + i))
        except Exception as e:  # pragma: no cover
            errors.append(e)

    ths = [threading.Thread(target=worker, args=(k,)) for k in range(8)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    assert not errors and len(m.episodes()) == 400
    assert m.verify_chain() == (True, None)
    m.close()


def test_backup_and_restore(tmp_path):
    src, dst = str(tmp_path / "a.sqlite3"), str(tmp_path / "b.sqlite3")
    with ExperienceStore(src) as m:
        for i in range(3):
            m.record(ep(i))
        m.save_snapshot(AdaptiveRouter(), "v", validated=True)
        m.backup(dst)
    with ExperienceStore(dst) as r:
        assert len(r.episodes()) == 3 and r.list_snapshots()[0]["validated"]
        assert r.check_integrity() == {"sqlite": True, "chain": True, "first_bad_row": None, "schema_version": SCHEMA_VERSION}


def test_expiry_keeps_chain_verifiable():
    now = [0.0]
    m = ExperienceStore(clock=lambda: now[0], retention_seconds=100)
    for i in range(10):
        now[0] = i * 30.0
        m.record(ep(i))
    now[0] = 300.0
    removed = m.purge_expired()
    assert removed == 7 and len(m.episodes()) == 3
    assert m.verify_chain() == (True, None)
    m.record(ep(99))
    assert m.verify_chain() == (True, None)
    assert m.events("purge")[0]["removed"] == 7


def test_events_failures_and_policy_audit():
    m = ExperienceStore()
    m.record(ep(1, q=0.0))
    m.record(Episode("t2", "x", "s", 0, False, 0.0, 1, 1, "RuntimeError: x", {}))
    assert len(m.failures()) == 2
    v = m.save_snapshot(AdaptiveRouter(), "n")
    m.mark_validated(v)
    m.load_snapshot(AdaptiveRouter())
    assert [a["action"] for a in m.policy_audit()] == ["saved", "validated", "restored"]
    with pytest.raises(LookupError):
        m.mark_validated(999)


def test_newer_schema_refused(tmp_path):
    path = str(tmp_path / "f.sqlite3")
    db = sqlite3.connect(path)
    db.execute("PRAGMA user_version = 99")
    db.close()
    with pytest.raises(RuntimeError):
        ExperienceStore(path)


# -- portão de validação -----------------------------------------------------------

def _val_tasks(n=200, seed=123):
    rng = random.Random(seed)
    cats = ["math.arith", "math.sort", "text.reverse", "text.upper", "logic.bool"]
    return [make_task(rng.choice(cats), rng, f"val-{i}") for i in range(n)]


def _trained(roster, tasks):
    r = AdaptiveRouter(seed=1)
    Coordinator(roster, r).run_many(tasks)
    return r


def test_policy_gate_promotes_good_and_rejects_degraded():
    roster = default_roster(0)
    rng = random.Random(5)
    cats = ["math.arith", "math.sort", "text.reverse", "text.upper", "logic.bool"]
    train = [make_task(rng.choice(cats), rng, f"tr-{i}") for i in range(400)]
    with ExperienceStore() as store:
        gate = PolicyGate(store, lambda: AdaptiveRouter(), roster, _val_tasks())
        good = _trained(roster, train)
        d1 = gate.propose(good, "treinada")
        assert d1["action"] == "promoted"  # bootstrap
        # política degradada: evidência falsa de que o generalista é ótimo e os especialistas, ruins
        bad = AdaptiveRouter()
        bad.load_state_dict(good.state_dict())
        for c in cats:
            for _ in range(200):
                bad.update(c, "generalist", 1.0, 0.0, 0.0)
                for s in ("math_expert", "text_expert", "logic_expert"):
                    bad.update(c, s, 0.0, 1.0, 0.2)
        d2 = gate.propose(bad, "degradada")
        assert d2["action"] == "rejected" and d2["mean_diff"] < 0
        restored = AdaptiveRouter()
        assert gate.rollback(restored) == d1["version"]
        actions = [a["action"] for a in store.policy_audit()]
        assert "rejected" in actions and "rollback" in actions
        d3 = gate.propose(_trained(roster, train), "equivalente")
        assert d3["action"] == "promoted"


# -- conhecimento epistêmico ---------------------------------------------------------

def test_knowledge_epistemic_rules():
    kb = KnowledgeBase()
    assert kb.ask("a", "b", "c")["status"] == "unknown"
    with pytest.raises(ValueError):
        kb.observe("a", "b", "c", evidence=[])
    f = kb.observe("text_expert", "degraded_on", "text", evidence=[{"episodes": [1, 2]}])
    assert f.status == "hypothesis" and "intervencional" in f.note  # correlação não vira causa
    g = kb.observe("text_expert", "degraded_on", "text", evidence=[{"probe": 1}], evidence_kind="interventional")
    assert g.status == "observed"
    o = kb.observe("s", "answered", "t1", evidence=[{"episode": 1}])
    h = kb.hypothesize("s", "good_at", "math", 0.6)
    i = kb.infer("s", "useful_for", "math", [o.id, h.id], rule="r1")
    assert i.status == "inferred" and i.confidence == 0.6 and "hipótese" in i.note
    kb.test_hypothesis(h.id, effect=0.0, ci_halfwidth=0.05, margin=0.1, evidence={})
    assert kb.query(status="refuted")[0].id == h.id
    with pytest.raises(ValueError):
        kb.infer("s", "x", "y", [h.id], rule="r2")


def test_interventional_probe_distinguishes_real_degradation():
    roster = {s.name: s for s in default_roster(0)}
    rng = random.Random(3)
    probe = [make_task("text.reverse", rng, f"p{i}") for i in range(100)]
    base, _ = probe_accuracy(lambda t: roster["text_expert"].solve(t).value, probe)
    roster["text_expert"].set_reliability("text", 0.3)
    now, _ = probe_accuracy(lambda t: roster["text_expert"].solve(t).value, probe)
    assert base > 0.85 and now < 0.5


def test_coordinator_records_regime_change_as_hypothesis():
    kb = KnowledgeBase()
    roster = default_roster(0)
    r = AdaptiveRouter(seed=0, change_detection=True)
    mem = ExperienceStore()
    c = Coordinator(roster, r, knowledge=kb, memory=mem)
    rng = random.Random(0)
    for i in range(600):
        if i == 200:
            roster[1].set_reliability("text", 0.1)
        c.run(make_task(rng.choice(["text.reverse", "text.upper"]), rng, f"t{i}"))
    hyps = kb.query(p="performance_changed_on")
    assert hyps and all(h.status == "hypothesis" for h in hyps)
    assert mem.events("regime_change")
