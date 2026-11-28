"""Os 7 cenários da vitrine usam componentes reais; verificamos o que cada um afirma mostrar."""
import json
import os

import pytest

from maestro import showcase
from maestro.__main__ import main


def _ok(r):
    assert r["ok"] and r["steps"] and json.dumps(r, default=str)
    assert all(not w["alive"] for w in r["workers"]), "processos devem ser encerrados ao fim do cenário"
    return r


def test_normal_routes_and_solves():
    r = _ok(showcase.run("normal"))
    assert r["results"][0]["success"] and r["results"][0]["value"] == 42
    assert any(s["kind"] == "analysis" for s in r["steps"])
    assert r["workers"][0]["pid"] != os.getpid()


def test_concurrent_runs_in_parallel():
    r = _ok(showcase.run("concurrent"))
    m = r["metrics"]
    assert m["distinct_pids"] == 4 and all(x["success"] for x in r["results"])
    assert m["wall_s"] < m["sum_latency_s"] * 0.75  # 4 × 0,3 s em paralelo, não em série


def test_failure_core_keeps_serving():
    r = _ok(showcase.run("failure"))
    assert r["metrics"] == {"tasks_resolved": 2, "tasks": 2}
    assert all(x["attempts"] == 2 and x["specialist"] == "exato" for x in r["results"])
    crashed = {w["name"]: w for w in r["workers"]}["derruba"]
    assert crashed["crashes"] == 1


def test_timeout_kills_process():
    r = _ok(showcase.run("timeout"))
    m = r["metrics"]
    assert m["killed_process_alive"] is False and m["total_s"] < 0.5 + 0.3 + 3.0
    assert r["results"][0]["success"] and r["results"][0]["specialist"] == "exato"


def test_circuit_opens_and_stops_calls():
    r = _ok(showcase.run("circuit"))
    assert r["metrics"]["states_after_each_task"][-1] == "open"
    assert r["metrics"]["hang_calls"] == 2 and r["metrics"]["all_resolved"]


def test_recovery_restarts_process():
    r = _ok(showcase.run("recovery"))
    assert r["metrics"]["restarts"] >= 1 and len({p for p in r["metrics"]["pids"] if p}) >= 2
    assert r["circuits"]["instavel"]["state"] == "closed"


def test_memory_tamper_detected_and_restored():
    r = _ok(showcase.run("memory"))
    m = r["metrics"]
    assert m["before"]["chain"] and not m["after_tamper"]["chain"] and m["after_tamper"]["first_bad_row"] == 3
    assert m["after_restore"]["chain"] and m["episodes_after_restore"] == m["episodes"]
    assert "maestro-vitrine" not in json.dumps(r)  # caminho temporário não vaza


def test_unknown_scenario_and_cli(capsys):
    assert showcase.run("nao") == {"ok": False, "error": "cenário desconhecido"}
    assert main(["scenario", "nao"]) == 2
    assert main(["scenario", "failure", "--json"]) == 0
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1])["scenario"] == "failure"


@pytest.mark.parametrize("name", ["normal"])
def test_cli_human_output(capsys, name):
    assert main(["scenario", name]) == 0
    assert "Execução normal" in capsys.readouterr().out
