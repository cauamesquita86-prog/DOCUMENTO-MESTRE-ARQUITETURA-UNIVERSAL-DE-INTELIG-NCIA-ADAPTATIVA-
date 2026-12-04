"""Contrato do que vai no corpo de /chat/completions (verificado no simulador, que registra cada requisição).

Fonte: referência oficial da OpenAI (consultada em 2026-12-04): ``max_tokens`` está obsoleto em favor de
``max_completion_tokens`` e é incompatível com modelos de raciocínio. DeepSeek e xAI continuam com ``max_tokens``.
Tudo aqui é SIMULADO: não comprova comunicação real.
"""
from __future__ import annotations

import pytest

from maestro.bridge import core
from maestro.platform.providers import PROVIDERS, Provider, ProviderError
from maestro.platform.simulator import Simulator


@pytest.fixture()
def sim():
    s = Simulator()
    yield s
    s.close()


def _prov(sim, pid):
    return Provider(PROVIDERS[pid], "sim-wire", base_url=sim.base_url(pid))


def _last_chat(sim):
    return [r for r in sim.requests if r["path"].endswith("/chat/completions")][-1]["body"]


def test_openai_sends_max_completion_tokens_not_max_tokens(sim):
    _prov(sim, "openai").chat("sim-gpt-a", "s", "2+2", max_tokens=16, timeout=5)
    body = _last_chat(sim)
    assert body["max_completion_tokens"] == 16
    assert "max_tokens" not in body


def test_openai_stream_sends_max_completion_tokens(sim):
    _prov(sim, "openai").chat_stream("sim-gpt-a", "s", "2+2", lambda t: None, max_tokens=8, timeout=5)
    body = _last_chat(sim)
    assert body["max_completion_tokens"] == 8 and "max_tokens" not in body and body["stream"] is True


@pytest.mark.parametrize("pid", ["deepseek", "xai"])
def test_openai_compatible_vendors_keep_max_tokens(sim, pid):
    _prov(sim, pid).chat("sim-gpt-a", "s", "2+2", max_tokens=16, timeout=5, reasoning_effort="none")
    body = _last_chat(sim)
    assert body["max_tokens"] == 16
    assert "max_completion_tokens" not in body and "reasoning_effort" not in body


def test_reasoning_model_turns_reasoning_off_and_omits_temperature(sim):
    kw = core.chat_kwargs("gpt-6.1-terra")
    assert kw == {"reasoning_effort": "none"}
    _prov(sim, "openai").chat("sim-gpt-a", "s", "2+2", max_tokens=16, timeout=5, **kw)
    body = _last_chat(sim)
    assert body["reasoning_effort"] == "none" and "temperature" not in body


def test_non_reasoning_model_keeps_deterministic_temperature():
    assert core.chat_kwargs("gpt-4o-mini") == {"temperature": 0}


def test_simulator_rejects_both_limit_fields_like_the_api(sim):
    import json
    import urllib.request
    req = urllib.request.Request(sim.base_url("openai") + "/chat/completions", method="POST",
                                 data=json.dumps({"model": "sim-gpt-a", "max_tokens": 1, "max_completion_tokens": 1,
                                                  "messages": [{"role": "user", "content": "x"}]}).encode(),
                                 headers={"Authorization": "Bearer sim-wire", "Content-Type": "application/json"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req, timeout=5)
    assert e.value.code == 400


def test_default_model_has_price_and_is_not_refused():
    cfg = core.Config(api_key="sk-test-NAO-REAL-0123456789abcdef")
    assert cfg.model == "gpt-6.1-terra"
    assert not core.check_config(cfg)
    assert core.PRICES[cfg.model] == (1.00, 5.00)


def test_unknown_vendor_error_is_not_masked(sim):
    with pytest.raises(ProviderError):
        _prov(sim, "openai").chat("modelo inválido!", "s", "x", max_tokens=4, timeout=5)
