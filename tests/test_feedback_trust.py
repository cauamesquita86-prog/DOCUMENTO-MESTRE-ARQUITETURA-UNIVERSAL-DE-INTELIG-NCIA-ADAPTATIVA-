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


# --- calibração (regra posterior + agregação por domínio) ---------------------------------------------------------
import math  # noqa: E402
import random  # noqa: E402

from maestro.feedback import beta_cdf  # noqa: E402


def _beta_cdf_ref(x, a, b, n=20000):
    lb = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    h = x / n
    return sum(math.exp((a - 1) * math.log((i + .5) * h) + (b - 1) * math.log1p(-(i + .5) * h) - lb) for i in range(n)) * h


def test_beta_cdf_matches_numerical_integration_and_known_values():
    assert beta_cdf(0.5, 1, 1) == pytest.approx(0.5)
    assert beta_cdf(0.3, 2, 5) == pytest.approx(0.579825, abs=1e-6)  # forma fechada
    assert beta_cdf(0.0, 3, 4) == 0.0 and beta_cdf(1.0, 3, 4) == 1.0
    rng = random.Random(7)
    for _ in range(15):
        a, b, x = rng.uniform(1, 12), rng.uniform(1, 12), rng.uniform(0.05, 0.95)
        assert beta_cdf(x, a, b) == pytest.approx(_beta_cdf_ref(x, a, b), abs=1e-5)
    xs = [i / 50 for i in range(51)]
    vals = [beta_cdf(x, 4.3, 2.2) for x in xs]
    assert vals == sorted(vals)  # monotônica


def _false_alarms(p, seeds=60, n=1000, **kw):
    tot = 0
    for s in range(seeds):
        rng, vt = random.Random(s), VerifierTrust(**kw)
        tot += sum(vt.record("c", 1.0, rng.random() < p) == "quarantine" for _ in range(n))
    return tot / seeds


def test_posterior_rule_cuts_false_alarms_of_an_honest_noisy_judge():
    mean_rule = _false_alarms(0.9, threshold=0.7, hysteresis=0.1, decay=0.85)
    post_rule = _false_alarms(0.9, threshold=0.7, decay=0.85, confidence=0.95)
    assert mean_rule > 5          # regra antiga: vários alarmes falsos por 1000 auditorias honestas
    assert post_rule < 0.1        # calibrada: praticamente nenhum
    assert post_rule * 50 < mean_rule


def test_posterior_rule_still_detects_inversion_quickly_and_releases_after_recovery():
    vt = VerifierTrust(threshold=0.7, decay=0.85, confidence=0.95)
    rng = random.Random(3)
    for _ in range(100):
        vt.record("c", 1.0, rng.random() < 0.9)
    assert vt.usable("c")
    k = next(i for i in range(1, 40) if vt.record("c", 1.0, rng.random() < 0.1) == "quarantine")
    assert k <= 15
    assert next(i for i in range(1, 60) if vt.record("c", 1.0, rng.random() < 0.95) == "release")
    assert vt.usable("c")


def test_domain_pooling_detects_spread_attack_sooner_and_blocks_sibling_categories():
    def first_detection(pool):
        vt, rng = VerifierTrust(confidence=0.95, pool_domain=pool), random.Random(5)
        cats = ["text.a", "text.b", "text.c", "text.d"]
        for i in range(400):
            vt.record(cats[i % 4], 1.0, rng.random() < 0.9)
        for i in range(1, 400):
            if vt.record(cats[i % 4], 1.0, rng.random() < 0.1) == "quarantine":
                return i, vt
        return None, vt

    k_pool, vt = first_detection(True)
    k_cat, _ = first_detection(False)
    assert k_pool is not None and k_cat is not None and k_pool < k_cat
    assert ("text", "quarantine") in vt.last_changes or "text" in vt.quarantined
    assert not vt.usable("text.zzz") and vt.usable("math.a")  # quarentena do domínio vale para irmãs, não p/ outros


def test_attacker_who_knows_the_audit_set_evades_detection_documented_limit():
    # Limite real (não corrigível só com amostragem): sem o segredo o atacante não prevê; COM ele, mente só fora.
    vt = VerifierTrust(rate=0.2, confidence=0.95, secret="vazado")
    for i in range(2000):
        if vt.should_audit(f"t{i}", "c"):
            vt.record("c", 1.0, True)  # nas auditadas, finge honestidade
    assert vt.usable("c")


def test_benchmark_policy_is_the_calibrated_one():
    assert B.AUDIT_PARAMS["confidence"] == 0.95 and B.AUDIT_PARAMS["pool_domain"] is True


# --- CUSUM + auditoria sob suspeita (ataques parciais, tardios, adaptativos) -----------------------------------
import random as _random  # noqa: E402

CUSUM = dict(threshold=0.7, decay=0.85, min_audits=4, confidence=0.95, cusum_h=6.0)


def _stream(vt, p_agree, n, rng, key="c"):
    return [vt.record(key, 1.0, rng.random() < p_agree) for _ in range(n)]


def test_cusum_validation():
    with pytest.raises(ValueError):
        VerifierTrust(cusum_h=0)
    with pytest.raises(ValueError):
        VerifierTrust(cusum_h=5, cusum_good=0.5, cusum_bad=0.6)


def test_cusum_catches_late_partial_attack_that_posterior_alone_misses_more():
    """Ataque parcial (mente em 40%) começando após 5000 auditorias honestas: com CUSUM, detecção mais rápida."""
    def delay(params, seed):
        rng, vt = _random.Random(seed), VerifierTrust(**params)
        _stream(vt, 0.9, 5000, rng)
        vt.quarantined.clear()
        for k in range(400):
            if vt.record("c", 1.0, rng.random() < 0.58) == "quarantine":
                return k
        return 400
    base = {k: v for k, v in CUSUM.items() if k != "cusum_h"}
    d_post = sorted(delay(base, s) for s in range(40))
    d_cusum = sorted(delay(CUSUM, s) for s in range(40))
    assert max(d_cusum) < 400
    assert d_cusum[20] < d_post[20]


def test_cusum_keeps_honest_false_alarms_near_zero():
    rng = _random.Random(7)
    q = 0
    for s in range(20):
        vt = VerifierTrust(**CUSUM)
        q += sum(e == "quarantine" for e in _stream(vt, 0.9, 1000, _random.Random(s)))
    assert q <= 1  # 20 000 auditorias honestas (p = 0,9)
    del rng


def test_mimicking_attacker_bound_is_documented():
    """Limite real medido: um atacante que conhece a política e mente pouco (concordância 0,88, ~2% a mais que um
    juiz honesto de 0,9) praticamente não é detectado; abaixo de ~0,72 é detectado rapidamente. O dano não detectável
    é, portanto, limitado a alguns pontos percentuais de vereditos errados."""
    quiet = sum(e == "quarantine" for s in range(10)
                for e in _stream(VerifierTrust(**CUSUM), 0.88, 3000, _random.Random(s)))
    assert quiet <= 3  # ≈ 0,1 por 3000 auditorias, mesma ordem do alarme falso honesto
    assert "quarantine" in _stream(VerifierTrust(**CUSUM), 0.65, 400, _random.Random(4))


def test_suspicion_raises_audit_rate_only_when_cusum_is_high():
    vt = VerifierTrust(rate=0.1, boost=4.0, cusum_h=6.0, suspect_frac=0.5)
    ids = [f"t{i}" for i in range(4000)]
    assert 0.07 < sum(vt.should_audit(i, "c") for i in ids) / 4000 < 0.13
    vt._cusum["c"] = 3.5
    assert vt.suspicious("c") and 0.35 < sum(vt.should_audit(i, "c") for i in ids) / 4000 < 0.45
    assert not vt.suspicious("d")


def test_alternating_judge_is_caught():
    rng = _random.Random(11)
    vt = VerifierTrust(**CUSUM)
    _stream(vt, 0.9, 500, rng)
    ev = []
    for block in range(10):
        ev += _stream(vt, 0.9 if block % 2 == 0 else 0.1, 20, rng)
    assert "quarantine" in ev


def test_cusum_kill_switch_env_and_flag(monkeypatch):
    """Desligado (ambiente ou flag) = exatamente a regra Beta sem CUSUM, na mesma sequência de auditorias."""
    import random
    from maestro.feedback import VerifierTrust
    rng = random.Random(1)
    seq = [rng.random() < 0.65 for _ in range(800)]  # juiz parcialmente desonesto
    kw = dict(threshold=0.55, hysteresis=0.1, confidence=0.95)

    def events(t):
        return [(i, t.record("c", 1.0, x)) for i, x in enumerate(seq)]
    beta_only = events(VerifierTrust(**kw))
    with_cusum = events(VerifierTrust(cusum_h=6.0, suspect_frac=0.5, **kw))
    assert with_cusum != beta_only  # o CUSUM muda o comportamento nesta sequência
    monkeypatch.setenv("MAESTRO_CUSUM_KILL", "1")
    t = VerifierTrust(cusum_h=6.0, suspect_frac=0.5, **kw)
    assert not t.cusum_active() and events(t) == beta_only and not t.suspicious("c")
    monkeypatch.delenv("MAESTRO_CUSUM_KILL")
    assert events(VerifierTrust(cusum_h=6.0, suspect_frac=0.5, cusum_killed=True, **kw)) == beta_only
