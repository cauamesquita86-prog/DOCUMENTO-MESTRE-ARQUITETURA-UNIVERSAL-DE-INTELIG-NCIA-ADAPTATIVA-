import random

from maestro.routing import AdaptiveRouter, FixedRouter, RuleBasedRouter
from maestro.specialists import SimulatedSpecialist
from maestro.types import Task


def roster():
    return [
        SimulatedSpecialist("good", ("math",), {"math": 0.95}, 1.0, 0.2),
        SimulatedSpecialist("bad", ("math",), {"math": 0.40}, 1.0, 0.2),
        SimulatedSpecialist("gen", ("*",), {"*": 0.80}, 3.0, 0.8),
    ]


def t(cat="math.arith", i=0):
    return Task(f"t{i}", cat, None)


def test_fixed_router():
    r = FixedRouter("gen")
    assert r.select(t(), roster())[0] == "gen"
    assert r.select(t(), roster()[:2])[0] is None


def test_rule_based_exact_then_domain_then_default():
    r = RuleBasedRouter({"math.sort": "bad", "math": "good"}, default="gen")
    assert r.select(t("math.sort"), roster())[0] == "bad"
    assert r.select(t("math.arith"), roster())[0] == "good"
    assert r.select(t("text.upper"), roster())[0] == "gen"
    assert r.select(t("text.upper"), roster()[:2])[0] is None


def simulate(router, specs, steps, cat="math.arith", seed=0, start=0):
    rng = random.Random(seed)
    picks = []
    for i in range(start, start + steps):
        name, _ = router.select(t(cat, i), specs)
        spec = next(s for s in specs if s.name == name)
        q = 1.0 if rng.random() < spec.reliability_for(cat) else 0.0
        router.update(cat, name, q, spec.nominal_cost, spec.nominal_latency)
        picks.append(name)
    return picks


def test_adaptive_converges_to_best_arm():
    r = AdaptiveRouter(seed=1)
    picks = simulate(r, roster(), 400)
    assert picks[-100:].count("good") >= 90
    exp = {s.name: r.expected_utility("math.arith", s) for s in roster()}
    assert max(exp, key=exp.get) == "good"


def test_adaptive_reacts_to_drift():
    specs = roster()
    r = AdaptiveRouter(seed=2)
    simulate(r, specs, 300)
    specs[0].set_reliability("math", 0.2)  # o melhor especialista degrada
    picks = simulate(r, specs, 300, start=300)
    assert picks[-100:].count("good") <= 15
    assert picks[-100:].count("gen") >= 70


def test_without_discount_reaction_is_slower():
    def late_good_share(discount):
        specs = roster()
        r = AdaptiveRouter(seed=3, discount=discount)
        simulate(r, specs, 600)
        specs[0].set_reliability("math", 0.2)
        return simulate(r, specs, 150, start=600).count("good")

    assert late_good_share(0.95) < late_good_share(1.0)


def test_hierarchical_backoff_for_unseen_category():
    specs = roster()
    r = AdaptiveRouter(seed=4, greedy=True)
    simulate(r, specs, 300, cat="math.arith")
    # categoria inédita do mesmo domínio: deve herdar a preferência do domínio
    name, _ = r.select(t("math.new_op"), specs)
    assert name == "good"


def test_cost_penalty_prefers_cheaper_equal_quality():
    specs = [
        SimulatedSpecialist("cheap", ("math",), {"math": 0.9}, 0.5, 0.2),
        SimulatedSpecialist("pricey", ("math",), {"math": 0.9}, 5.0, 0.2),
    ]
    r = AdaptiveRouter(seed=5)
    picks = simulate(r, specs, 300)
    assert picks[-100:].count("cheap") >= 90


def test_state_roundtrip():
    r = AdaptiveRouter(seed=6)
    simulate(r, roster(), 50)
    r2 = AdaptiveRouter(seed=99)
    r2.load_state_dict(r.state_dict())
    assert r2.stats() == r.stats()
    assert r2.posterior("math.arith", "good") == r.posterior("math.arith", "good")
