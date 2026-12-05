"""O benchmark sintético do roteador roda sem rede e a estratégia 'cheapest' escolhe, em média, o mais barato."""
import json
import runpy
import sys
from pathlib import Path


def test_bench_router_is_local_and_coherent(capsys, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["bench", "--rounds", "50"])
    mod = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts" / "bench_router.py"))
    assert mod["main"](["--rounds", "50"]) == 0
    out = json.loads(capsys.readouterr().out)
    s = out["strategies"]
    assert out["synthetic"] is True
    assert s["cheapest"]["mean_cost_chosen"] == min(v["mean_cost_chosen"] for v in s.values())
    assert all(v["p50_us"] <= v["p95_us"] <= v["p99_us"] for v in s.values())
