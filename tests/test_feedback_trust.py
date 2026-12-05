"""VerifierTrust: defesa genérica contra juiz comprometido (auditoria por amostragem + quarentena)."""
import pytest

from maestro import benchmark as B
from maestro.feedback import VerifierTrust


def test_validation_rejects_bad_parameters():
    for kw in ({"rate": -0.1}, {"rate": 1.5}, {"threshold": 0.5}, {"threshold": 0.95, "hysteresis": 0.1},
               {"decay": 0.0}):
        with pytest.raises(ValueError):
            VerifierTrust(**kw)


def test_sampling_is_deterministic_secret_dependent_and_near_rate():
    a, b, c = VerifierTrust(rate=0.2, secret="s1"), VerifierTrust(rate=0.2, secret="s1"), VerifierTrust(rate=0.2, secret="s2")
    ids = [f"t{i}" for i in range(4000)]
    sa = [a.should_audit(i) for i in ids]
    assert sa == [b.should_audit(i) for i in ids]
    assert sa != [c.should_audit(i) for i in ids]  # o atacante não prevê o sorteio sem o segredo
    assert 0.17 < sum(sa) / len(ids) < 0.23
    assert not any(VerifierTrust(rate=0.0).should_audit(i) for i in ids)


def test_honest_judge_never_quarantined_liar_is_and_recovers():
    vt = VerifierTrust(min_audits=4)
    for _ in range(50):
        assert vt.record("x", 1.0, True) is None and vt.record("x", 0.0, False) is None
    assert vt.usable("x") and vt.trust("x") > 0.9
    events = [vt.record("x", 1.0, False) for _ in range(10)]  # passa a mentir
    assert "quarantine" in events and not vt.usable("x")
    assert vt.usable("y")  # quarentena é por categoria
    events = [vt.record("x", 1.0, True) for _ in range(20)]
    assert "release" in events and vt.usable("x")


def test_quarantine_needs_min_audits():
    vt = VerifierTrust(min_audits=5)
    assert [vt.record("x", 1.0, False) for _ in range(4)] == [None] * 4
    assert vt.record("x", 1.0, False) == "quarantine"


def test_quarantine_boosts_audit_rate_only_for_that_category():
    vt = VerifierTrust(rate=0.1, boost=4.0)
    vt.quarantined.add("q")
    ids = [f"t{i}" for i in range(4000)]
    rq = sum(vt.should_audit(i, "q") for i in ids) / len(ids)
    rn = sum(vt.should_audit(i, "n") for i in ids) / len(ids)
    assert 0.35 < rq < 0.45 and 0.07 < rn < 0.13


def test_without_attack_audit_does_not_change_routing_in_stationary():
    # sem verificador (aprende do avaliador) o mecanismo não é instalado: idêntico ao adaptive_cd
    sc = B.SCENARIOS["stationary"]
    a = B.run_once(sc, "adaptive_audit", 3, keep_outcomes=True)["_outcomes"]
    b = B.run_once(sc, "adaptive_cd", 3, keep_outcomes=True)["_outcomes"]
    assert [o.specialist for o in a] == [o.specialist for o in b]


def test_coordinator_quarantines_the_attacked_category_after_attack_start():
    r = B.run_once(B.SCENARIOS["adversarial_feedback"], "adaptive_audit", 0)
    q = [(c, t) for typ, c, t in r["_verifier_events"] if typ == "verifier_quarantine"]
    assert any(c.startswith("text") and t >= 300 for c, t in q)
    assert r["events"]["verifier_quarantines"] == len(q)


def test_defense_beats_undefended_learner_under_attack():
    sc = B.SCENARIOS["attack_all_categories"]
    seeds = range(3)
    audit = sum(B.run_once(sc, "adaptive_audit", s)["overall"]["utility"] for s in seeds)
    plain = sum(B.run_once(sc, "adaptive_cd", s)["overall"]["utility"] for s in seeds)
    assert audit > plain


def test_quarantined_judge_never_teaches_the_router():
    class Spy:
        def __init__(self, inner):
            self.inner, self.updates = inner, []

        def __getattr__(self, k):
            return getattr(self.inner, k)

        def update(self, cat, name, q, *a):
            self.updates.append((cat, q))
            return self.inner.update(cat, name, q, *a)

    sc = B.SCENARIOS["adversarial_feedback"]
    roster = B.default_roster(0)
    spy = Spy(B.STRATEGIES["adaptive_audit"](0, roster))
    c = B.build_coordinator(sc, "adaptive_audit", 0, roster, router=spy, clock=lambda: 0.0)
    c.verifier_trust.rate = 0.0  # sem auditoria: só o juiz poderia ensinar
    c.verifier_trust.quarantined.update(B.KNOWN_CATEGORIES)
    for t in B.task_stream(sc, 0)[:60]:
        c.run(t)
    assert spy.updates == []
