"""MULTI_AI_BRIDGE. Integração SIMULADA (127.0.0.1) nunca prova comunicação real."""

from __future__ import annotations

import json

import pytest

from maestro.__main__ import main
from maestro.bridge import multi
from maestro.platform import providers
from maestro.platform.providers import PROVIDERS, Provider, Reply, ProviderSpec
from maestro.platform.simulator import Simulator

pytestmark = pytest.mark.platform
KEY = "sk-test-NAO-REAL-0123456789abcdef"


@pytest.fixture(autouse=True)
def _iso(tmp_path, monkeypatch):
    monkeypatch.setenv("MAESTRO_BRIDGE_HOME", str(tmp_path / "bridge"))
    for ai in multi.REGISTRY.values():
        for k in ai.key_env:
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


def test_all_ais_against_simulator_with_cross_ai_chain(sim):
    r = multi.run_tests(multi.targets(None, sim), stability=2, sleep=lambda s: None)
    sm = r.summary()
    assert set(sm["operational"]) == {"claude", "chatgpt", "gemini", "grok", "deepseek"} and sm["cross_ai_chain"] is True
    assert r.simulated and "SIMULADO" in r.label
    assert all(s.response_id for s in r.steps if s.test != "A")  # ids do provedor capturados em todas as famílias
    assert all(s.request_id for s in r.steps if s.test != "A" and s.ai in ("claude", "chatgpt"))
    chain = [s for s in r.steps if s.test == "E"]
    assert len(chain) == 5 and [s.ai for s in chain] == r.ais


def test_wrong_answers_are_not_operational_and_break_the_chain(sim):
    ts = multi.targets(["claude", "chatgpt"], sim)
    ts[1].model = "sim-gpt-b"  # variante que erra a soma de propósito
    r = multi.run_tests(ts, stability=1, sleep=lambda s: None)
    sm = r.summary()
    assert sm["operational"] == ["claude"] and sm["per_ai"]["chatgpt"]["connected"]
    assert sm["per_ai"]["chatgpt"]["roundtrip"] is False and sm["cross_ai_chain"] is None  # só 1 IA válida: sem cadeia


def test_unconfigured_ai_is_reported_and_never_called(no_network):
    r = multi.run_tests(multi.targets(["grok"]))
    assert r.error == "nenhuma IA configurada" and r.calls == 0
    assert "XAI_API_KEY" in r.steps[0].detail and r.summary()["operational"] == []


def test_real_run_refuses_before_sending(monkeypatch, no_network):
    monkeypatch.setenv("XAI_API_KEY", KEY)
    ts = multi.targets(["grok"])
    with pytest.raises(multi.MultiError, match="max-usd"):
        multi.run_tests(ts)
    with pytest.raises(multi.MultiError, match="preço oficial"):
        multi.run_tests(ts, max_usd=0.05)
    with pytest.raises(multi.MultiError, match="excede"):
        multi.run_tests(ts, max_usd=0.0000001, prices={"grok": (0.3, 0.5)}, confirm_paid=True)
    with pytest.raises(multi.MultiError, match="confirm-paid"):
        multi.run_tests(ts, max_usd=0.05, prices={"grok": (0.3, 0.5)})


def test_mixing_simulated_and_real_is_refused(sim, monkeypatch, no_network):
    monkeypatch.setenv("XAI_API_KEY", KEY)
    with pytest.raises(multi.MultiError, match="misture"):
        multi.run_tests(multi.targets(["claude"], sim) + multi.targets(["grok"]))


def test_unofficial_endpoint_is_never_ready(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", KEY)
    t = multi.targets(["grok"])[0]
    t.base_url = "https://api.x.ai.evil.example/v1"
    assert "endpoint não oficial" in t.problems()


def test_authenticity_rules_per_provider():
    monkey = multi.Target(multi.REGISTRY["claude"], "claude-haiku-4-5", KEY, PROVIDERS["anthropic"].base_url, False)
    good = Reply("x", 1, 1, "claude-haiku-4-5-20251001", 0.1, None, "msg_01ABCDEFGHIJ", "req_123")
    assert multi._authentic(monkey, good) is None
    assert "requisição" in multi._authentic(monkey, Reply("x", 1, 1, "claude-haiku-4-5", 0.1, None, "msg_01ABCDEFGHIJ"))
    assert "id de resposta" in multi._authentic(monkey, Reply("x", 1, 1, "claude-haiku-4-5", 0.1, None, "chatcmpl-x", "r"))
    assert "modelo" in multi._authentic(monkey, Reply("x", 1, 1, "outro", 0.1, None, "msg_01ABCDEFGHIJ", "r"))


def test_new_ai_can_be_registered_without_changing_the_bridge(sim):
    spec = ProviderSpec("nova", "Nova IA", "openai", "https://api.nova.example/v1", "https://docs", "chave")
    multi.register(multi.AI("nova", "Nova", "Exemplo", spec, "nova-1", ("NOVA_API_KEY",), r"chatcmpl-\w{8,}", True, "-"))
    try:
        r = multi.run_tests(multi.targets(["nova"], sim), stability=1, sleep=lambda s: None)
        assert r.summary()["operational"] == ["nova"]
    finally:
        multi.REGISTRY.pop("nova")


def test_anthropic_and_gemini_ids_are_captured_by_the_shared_client(sim):
    a = Provider(PROVIDERS["anthropic"], "sim-k", sim.base_url("anthropic")).chat("sim-claude-a", "s", "oi")
    g = Provider(PROVIDERS["gemini"], "sim-k", sim.base_url("gemini")).chat("sim-gemini-a", "s", "oi")
    assert a.response_id.startswith("msg_sim") and a.request_id.startswith("req_sim")
    assert g.response_id and g.model == "sim-gemini-a"


def test_cli_discover_test_report_and_no_key_in_evidence(sim, capsys, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", KEY)
    assert main(["multi-ai", "discover", "--json"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert KEY not in json.dumps(d) and {x["id"]: x["ready"] for x in d}["grok"] is True
    assert main(["multi-ai", "test", "--simulate", "--json", "--ai", "claude", "--ai", "gemini"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["summary"]["cross_ai_chain"] is True and "sim-multi" not in open(out["evidence"]).read()
    assert main(["multi-ai", "test", "--ai", "grok", "--max-usd", "0.05", "--price", "grok=0.3/0.5"]) == 2
    assert "nada foi enviado" in capsys.readouterr().out
    assert main(["multi-ai", "report"]) == 0 and "SIMULADO" in capsys.readouterr().out


def test_multi_steps_record_cost_state(sim):
    from maestro.bridge.multi import Run, Step, _ask, targets
    from maestro.bridge import core
    from maestro.platform.providers import ProviderTimeout, Reply

    class P:
        def __init__(self, out):
            self.out = out

        def chat(self, *a, **k):
            if isinstance(self.out, Exception):
                raise self.out
            return self.out
    t = targets(None, sim)[0]
    ch = core.Challenge.new()
    real = Run(simulated=False, started_at="", label="")
    st = Step("ia", "B", "x")
    _ask(real, t, P(ProviderTimeout("t")), st, ch, 1, 16, 0, lambda s: None)
    assert st.cost_state == "possibly_billed"
    st = Step("ia", "B", "x")
    _ask(real, t, P(Reply(ch.expected, float("nan"), 3, t.model, 0.1, "stop", "r", "q")), st, ch, 1, 16, 0,
         lambda s: None)
    assert st.cost_state == "possibly_billed"
    sim_run = Run(simulated=True, started_at="", label="")
    st = Step("ia", "B", "x")
    _ask(sim_run, t, P(Reply(ch.expected, 5, 3, t.model, 0.1, "stop", "r", "q")), st, ch, 1, 16, 0, lambda s: None)
    assert st.cost_state == "simulated"
