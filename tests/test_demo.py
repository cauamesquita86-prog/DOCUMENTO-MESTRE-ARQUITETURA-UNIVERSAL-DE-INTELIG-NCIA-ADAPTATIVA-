"""A API do site é parte do pacote e é testada como qualquer outro módulo."""

import json

from maestro import demo


def test_catalog():
    c = demo.catalog()
    assert c["ok"] and len(c["scenarios"]) >= 10 and all(r["kind"] == "simulated" for r in c["roster"])


def test_run_experiment_matches_benchmark():
    from maestro.benchmark import SCENARIOS, run_once
    r = demo.run_experiment("drift", ["rule_based", "adaptive"], seed=1)
    assert r["ok"] and r["simulated"]
    for st in ("rule_based", "adaptive"):
        ref = run_once(SCENARIOS["drift"], st, 1)["overall"]
        assert abs(r["runs"][st]["summary"]["accuracy"] - ref["accuracy"]) < 1e-9
        assert r["runs"][st]["memory"]["integrity"]["chain"]
    assert len(r["runs"]["adaptive"]["timeline"]) == 900


def test_run_experiment_validation():
    for kwargs in ({"scenario": "x", "strategies": ["adaptive"]}, {"scenario": "drift", "strategies": []},
                   {"scenario": "drift", "strategies": ["rm -rf"]}, {"scenario": "drift", "strategies": ["adaptive"], "seed": -1},
                   {"scenario": "drift", "strategies": ["adaptive"], "n_tasks": 10**6},
                   {"scenario": "drift", "strategies": ["adaptive"], "seed": True}):
        assert not demo.run_experiment(**kwargs)["ok"]


def test_run_single_user_task():
    r = demo.run_single("math.arith", "12 * (3 - 5)", seed=0, warmup=200)
    assert r["ok"] and r["expected"] == -24
    by = {x["strategy"]: x for x in r["results"]}
    assert by["single_model"]["chosen"] == "generalist"
    assert by["adaptive"]["explain"] and by["oracle"]["chosen"] == "math_expert"
    for bad in (("math.arith", "__import__('os').system('ls')"), ("math.arith", "9" * 5000),
                ("math.sort", "[1, 'a']"), ("nope", "1"), ("logic.bool", "1 +")):
        assert not demo.run_single(*bad)["ok"]


def test_policy_demo():
    r = demo.policy_demo(0)
    actions = [s.get("action") for s in r["steps"]]
    assert actions[1] == "promoted" and actions[2] == "rejected"
    assert r["integrity"]["chain"]


def test_call_entrypoint_rejects_unknown():
    assert json.loads(demo.call("eval", "{}"))["ok"] is False
    assert json.loads(demo.call("catalog", "[]"))["ok"] is False
    assert json.loads(demo.call("catalog", "{\"x\": 1}"))["ok"] is False
    assert json.loads(demo.call("catalog", "{}"))["ok"] is True
