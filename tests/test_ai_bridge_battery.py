"""Bateria A–E, reconnect e diagnostics do AI_EXTERNAL_BRIDGE.

Integração aqui é SIMULADA (127.0.0.1) e nunca prova comunicação real. Os testes negativos garantem que
nada pago sai sem teto e confirmação e que falhas não viram "operacional".
"""

from __future__ import annotations

import json

import pytest

from maestro.__main__ import main
from maestro.bridge import battery, core
from maestro.platform import providers
from maestro.platform.simulator import Simulator

pytestmark = pytest.mark.platform
KEY = "sk-test-NAO-REAL-0123456789abcdef"


@pytest.fixture(autouse=True)
def _iso(tmp_path, monkeypatch):
    monkeypatch.setenv("MAESTRO_BRIDGE_HOME", str(tmp_path / "bridge"))
    for k in ("MAESTRO_BRIDGE_OPENAI_KEY", "OPENAI_API_KEY", "MAESTRO_BRIDGE_MODEL"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("chamada de rede inesperada")
    monkeypatch.setattr(providers, "_open", boom)


@pytest.fixture
def sim():
    s = Simulator()
    yield s
    s.close()


def cfg_for(s, model="sim-gpt-a", key="sim-bridge"):
    return core.Config(api_key=key, model=model, base_url=s.base_url("openai"), simulated=True)


def test_full_battery_against_simulator_is_operational_but_labelled(sim):
    b = battery.run_battery(cfg_for(sim), stability=4, sleep=lambda s: None)
    sm = b.summary()
    assert sm["tests"] == dict.fromkeys("ABCDE", True) and sm["operational"] and sm["reliability"] == 1.0
    assert b.simulated and "SIMULADO" in b.label and b.reconnections == 1
    assert b.calls == 1 + 4 + 2
    assert all(s.response_id and s.request_id for s in b.steps if s.test != "A")
    e2 = [s for s in b.steps if s.test == "E"][1]
    assert e2.ok and "contexto" in e2.name


def test_wrong_answers_never_count_as_operational(sim):
    b = battery.run_battery(cfg_for(sim, model="sim-gpt-b"), stability=2, sleep=lambda s: None)
    sm = b.summary()
    assert sm["tests"]["A"] is True  # alcança...
    assert sm["tests"]["B"] is False and sm["tests"]["C"] is False  # ...mas a resposta não resolve o desafio
    assert not sm["operational"] and sm["reliability"] == 0.0


def test_unreachable_stops_at_A_and_marks_rest_not_executed(sim):
    b = battery.run_battery(cfg_for(sim, key="sim-bad-key"), sleep=lambda s: None)
    sm = b.summary()
    assert sm["tests"]["A"] is False and all(sm["tests"][t] is None for t in "BCDE")
    assert not sm["operational"] and b.calls == 0


def test_real_battery_refuses_before_sending_without_ceiling_or_confirmation(no_network):
    base = dict(api_key=KEY, model="gpt-4o-mini")
    with pytest.raises(core.BridgeError, match="max-usd"):
        battery.run_battery(core.Config(**base))
    with pytest.raises(core.BridgeError, match="price-in"):
        battery.run_battery(core.Config(**base, max_usd=0.01))
    with pytest.raises(core.BridgeError, match="excede"):
        battery.run_battery(core.Config(**base, max_usd=0.000001, price_in=0.15, price_out=0.6), confirm_paid=True)
    with pytest.raises(core.BridgeError, match="abaixo do oficial"):
        battery.run_battery(core.Config(**base, max_usd=0.01, price_in=0.01, price_out=0.01), confirm_paid=True)
    with pytest.raises(core.BridgeError, match="confirm-paid"):
        battery.run_battery(core.Config(**base, max_usd=0.05, price_in=0.15, price_out=0.6))


def test_reconnect_retries_then_reports_failure(sim):
    waits = []
    r = battery.reconnect(cfg_for(sim, key="sim-429-x"), attempts=3, sleep=waits.append)
    assert r.kind == "reconnect" and r.attempts == 3 and not r.states.get("CONECTADO") and len(waits) == 2
    ok = battery.reconnect(cfg_for(sim), attempts=3, sleep=waits.append)
    assert ok.states.get("CONECTADO") and ok.attempts == 1


def test_diagnostics_never_leaks_key_and_is_honest_about_phone(monkeypatch, no_network):
    monkeypatch.setenv("MAESTRO_BRIDGE_OPENAI_KEY", KEY)
    d = battery.diagnostics(core.Config.from_env())
    assert KEY not in json.dumps(d) and d["api_key_present"] and d["configuration_ok"]
    assert "inexistente" in d["mechanisms"]["app_android_api_local"] and d["connectivity"] is None
    assert d["evidence"]["real_roundtrips_validated"] == 0


def test_cli_battery_and_evidence(sim, capsys, tmp_path):
    assert main(["ai-bridge", "connect-test", "--battery", "--simulate", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["summary"]["operational"] and out["simulated"] and out["evidence"]
    saved = json.loads(open(out["evidence"], encoding="utf-8").read())
    assert saved["simulated"] is True and "api_key" not in json.dumps(saved)
    assert main(["ai-bridge", "reconnect", "--simulate", "--no-save"]) == 0
    assert main(["ai-bridge", "diagnostics"]) == 1  # sem chave: não configurado, e diz isso
    assert "chave ausente" in capsys.readouterr().out


def test_cli_real_battery_refuses_without_confirmation(monkeypatch, no_network, capsys):
    monkeypatch.setenv("MAESTRO_BRIDGE_OPENAI_KEY", KEY)
    assert main(["ai-bridge", "connect-test", "--battery", "--max-usd", "0.05", "--price-in", "0.15",
                 "--price-out", "0.6"]) == 2
    assert "nada foi enviado" in capsys.readouterr().out
