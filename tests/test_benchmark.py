from maestro.benchmark import SCENARIOS, run_challenge, run_once, task_stream, to_markdown


def test_benchmark_is_reproducible():
    a = run_once(SCENARIOS["drift"], "adaptive", seed=3)
    b = run_once(SCENARIOS["drift"], "adaptive", seed=3)
    for section in a:
        for k, v in a[section].items():
            if k != "routing_overhead_us":  # tempo de parede real, não determinístico
                assert v == b[section][k], (section, k)


def test_all_strategies_receive_identical_tasks():
    s1 = task_stream(SCENARIOS["novel"], 7)
    s2 = task_stream(SCENARIOS["novel"], 7)
    assert [(t.id, t.payload, t.expected) for t in s1] == [(t.id, t.payload, t.expected) for t in s2]
    assert any(t.category == "text.vowels" for t in s1[400:])
    assert not any(t.category == "text.vowels" for t in s1[:400])


def test_oracle_is_an_upper_bound_on_utility():
    res = run_challenge([0, 1], scenarios=["drift"])
    agg = {k: v["aggregate"]["overall"]["utility"]["mean"]
           for k, v in res["results"]["drift"].items() if "aggregate" in v}
    assert agg["oracle"] >= max(agg[k] for k in ("single_model", "rule_based", "adaptive")) - 1e-9
    assert "Cenário `drift`" in to_markdown(res)
