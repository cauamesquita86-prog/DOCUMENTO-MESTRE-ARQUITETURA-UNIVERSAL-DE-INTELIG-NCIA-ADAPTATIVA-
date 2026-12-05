"""N-02: o roteador adaptativo do núcleo (Thompson sampling descontado + Page-Hinkley) aplicado à plataforma.

Provedores SIMULADOS (maestro.platform.simulator): valida que o aprendizado usa só sinais legítimos (notas explícitas
em respostas independentes), respeita elegibilidade/limites e MACS, é rastreável e reversível. NÃO mede a qualidade
de IAs reais."""
import time

import pytest

pytest.importorskip("cryptography")
from maestro.platform import adaptive  # noqa: E402
from maestro.platform.orchestrator import PlatformError  # noqa: E402
from maestro.platform.services import Maestro  # noqa: E402
from maestro.platform.simulator import Simulator  # noqa: E402

GOOD, BAD = "sim-claude-a", "sim-gpt-b"


@pytest.fixture(scope="module")
def sim():
    s = Simulator()
    yield s
    s.close()


@pytest.fixture()
def m(tmp_path, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    return Maestro(str(tmp_path))


@pytest.fixture()
def ready(m, sim):
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    o = m.connect(uid, "openai", "oa", "sim-key-aaaaaa", sim.base_url("openai"), trusted_base=True)
    a = m.connect(uid, "anthropic", "an", "sim-key-bbbbbb", sim.base_url("anthropic"), trusted_base=True)
    m.set_budget(uid, None, None, None, confirm_unknown=False)
    for prov, model in (("openai", "sim-gpt-a"), ("openai", "sim-gpt-b"), ("anthropic", "sim-claude-b")):
        if model != BAD:
            m.set_model_prefs(uid, prov, model, [], excluded=True)  # deixa só GOOD e BAD em disputa
    return uid, o, a


def _teach(m, uid, n, category="math"):
    """n execuções adaptativas em paralelo; o usuário dá 1 ao GOOD e 0 ao BAD."""
    for _ in range(n):
        run = m.run(uid, {"mode": "auto", "prompt": "17 * 23 + 4",
                          "auto": {"strategy": "adaptive", "category": category, "n": 2, "then": "parallel"}})
        assert run["routing"]["strategy"] == "adaptive" and run["routing"]["category"] == category
        for s in run["steps"]:
            m.rate(uid, s["call_id"], 1.0 if s["model"] == GOOD else 0.0)


def _models(r):
    return [x["model"] for x in r["ranking"]]


def test_learns_from_explicit_ratings_per_category(m, ready):
    uid, *_ = ready
    _teach(m, uid, 6)
    r = m._route_any(uid, {"strategy": "adaptive", "category": "math"})
    assert _models(r)[0] == GOOD
    top = r["ranking"][0]["adaptive"]
    assert top["mean_quality"] > 0.8 and r["ranking"][1]["adaptive"]["mean_quality"] < 0.2
    assert r["learning"]["observations"] == 12
    # outra categoria não herda o aprendizado de "math": posterior ainda uniforme
    other = m._route_any(uid, {"strategy": "adaptive", "category": "texto"})
    assert {round(x["adaptive"]["mean_quality"], 2) for x in other["ranking"]} == {0.5}


def test_unrated_answers_teach_nothing(m, ready):
    uid, *_ = ready
    for _ in range(3):
        m.run(uid, {"mode": "auto", "prompt": "1+1", "auto": {"strategy": "adaptive", "category": "math", "n": 2}})
    r = m._route_any(uid, {"strategy": "adaptive", "category": "math"})
    assert r["learning"]["observations"] == 0


def test_contaminated_steps_do_not_teach(m, ready):
    uid, o, a = ready
    run = m.run(uid, {"mode": "auto", "prompt": "17 * 23 + 4",
                      "auto": {"strategy": "adaptive", "category": "math", "n": 2, "then": "consolidate"}})
    steps = run["steps"] + ([run["consolidated"]] if run.get("consolidated") else [])
    cons = [s for s in steps if s.get("step") == "consolidação"]
    assert cons, "a execução consolidada deve ter a etapa de consolidação"
    m.rate(uid, cons[0]["call_id"], 1.0)
    r = m._route_any(uid, {"strategy": "adaptive", "category": "math"})
    assert r["learning"]["observations"] == 0


def test_never_adds_candidates_that_rank_excluded(m, ready):
    uid, *_ = ready
    _teach(m, uid, 3)
    m.set_model_prefs(uid, "anthropic", GOOD, [], excluded=True)
    r = m._route_any(uid, {"strategy": "adaptive", "category": "math"})
    assert GOOD not in _models(r)
    assert any(e["model"] == GOOD and e["reason"] == "excluído por você" for e in r["excluded"])


def test_state_is_reproducible_and_rollback_by_time(m, ready):
    uid, *_ = ready
    t0 = time.time()
    time.sleep(0.01)
    _teach(m, uid, 4)
    a1, meta1 = adaptive.build(m.store, uid)
    a2, meta2 = adaptive.build(m.store, uid)
    assert meta1["state_hash"] == meta2["state_hash"] and meta1["observations"] == 8
    past = m._route_any(uid, {"strategy": "adaptive", "category": "math", "until": t0})
    assert past["learning"]["observations"] == 0
    assert past["learning"]["state_hash"] == adaptive.build(m.store, uid, until=t0)[1]["state_hash"]
    assert past["learning"]["state_hash"] != meta1["state_hash"]


def test_technical_failures_open_circuit_without_counting_as_low_quality(m, ready):
    uid, *_ = ready
    _teach(m, uid, 4)  # GOOD é o melhor em qualidade...
    now = time.time()
    for _ in range(5):  # ...mas passa a falhar tecnicamente
        m.store.x("INSERT INTO calls(run_id, user_id, step, provider, model, status, error, latency, tokens_in, "
                  "tokens_out, cost_est, created, attempts, cost_known) VALUES (0,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (uid, "resposta", "anthropic", GOOD, "error", "timeout", 1.0, None, None, 0.0, now, 1, 1))
    r = m._route_any(uid, {"strategy": "adaptive", "category": "math"})
    assert _models(r)[-1] == GOOD and r["ranking"][-1]["adaptive"]["circuit_open"]
    # a qualidade aprendida NÃO caiu: falha técnica não é nota
    assert r["ranking"][-1]["adaptive"]["mean_quality"] > 0.8


def test_kill_switch_blocks_adaptive_runs(m, ready):
    uid, *_ = ready
    m.macs.halt(uid, "teste")
    with pytest.raises(PlatformError):
        m.run(uid, {"mode": "auto", "prompt": "1+1", "auto": {"strategy": "adaptive", "category": "math"}})


def test_invalid_category_and_until_are_refused(m, ready):
    uid, *_ = ready
    for bad in ({"category": "../x"}, {"category": "A B"}, {"until": "ontem"}):
        with pytest.raises(PlatformError):
            m._route_any(uid, dict({"strategy": "adaptive"}, **bad))


def test_internal_error_falls_back_to_balanced_order(m, ready, monkeypatch):
    uid, *_ = ready
    base = m.route(uid, {"strategy": "balanced"})
    monkeypatch.setattr(adaptive, "build", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    r = m._route_any(uid, {"strategy": "adaptive", "category": "math"})
    assert r["fallback"] and _models(r) == _models(base)


def test_delete_user_removes_categories(m, ready):
    uid, *_ = ready
    _teach(m, uid, 1)
    assert m.store.q("SELECT COUNT(*) AS n FROM run_categories WHERE user_id=?", (uid,))[0]["n"] == 1
    m.store.delete_user(uid)
    assert m.store.q("SELECT COUNT(*) AS n FROM run_categories WHERE user_id=?", (uid,))[0]["n"] == 0


def test_replay_cost_is_bounded(m, ready, monkeypatch):
    uid, *_ = ready
    _teach(m, uid, 3)  # 6 notas
    monkeypatch.setattr(adaptive, "REPLAY_MAX", 4)
    _, meta = adaptive.build(m.store, uid)
    assert meta["observations"] == 4 and meta["truncated"]
    monkeypatch.setattr(adaptive, "REPLAY_MAX", 100)
    _, meta = adaptive.build(m.store, uid)
    assert meta["observations"] == 6 and not meta["truncated"]
