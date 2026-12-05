"""Integração dos adaptadores com um servidor HTTP local que imita os
protocolos OpenAI-compatível e Anthropic Messages. Exercita rede real
(localhost), serialização, cabeçalhos, erros HTTP, timeout e parsing.

NÃO valida os provedores reais (requer credenciais)."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from maestro import AdaptiveRouter, Coordinator, Task
from maestro.adapters import (AnthropicBackend, BackendError, LLMSpecialist, OpenAICompatibleBackend, RateLimited,
                              _parse_bool, _parse_int, _parse_list)
from maestro.specialists import SOLVERS, InvalidInput


class FakeLLM(BaseHTTPRequestHandler):
    mode = "ok"
    seen: list = []

    def log_message(self, *a):
        pass

    def _answer(self, prompt: str) -> str:
        # resolve de verdade a tarefa contida no prompt (modelo "perfeito")
        if prompt.startswith("Compute the integer value of: "):
            return str(SOLVERS["math.arith"](prompt.split(": ", 1)[1]))
        if prompt.startswith("Evaluate this Python boolean"):
            return str(SOLVERS["logic.bool"](prompt.split(": ", 1)[1]))
        if prompt.startswith("Sort ascending"):
            return json.dumps(sorted(json.loads(prompt.split(": ", 1)[1])))
        return "???"

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        FakeLLM.seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
        if FakeLLM.mode == "429":
            self.send_response(429); self.end_headers(); return
        if FakeLLM.mode == "500":
            self.send_response(500); self.end_headers(); return
        if FakeLLM.mode == "slow":
            time.sleep(1.0)
        if FakeLLM.mode == "garbage":
            self.send_response(200); self.end_headers(); self.wfile.write(b"not json"); return
        if self.path.endswith("/chat/completions"):
            prompt = body["messages"][-1]["content"]
            out = {"model": body["model"], "choices": [{"message": {"content": self._answer(prompt)}}],
                   "usage": {"prompt_tokens": 40, "completion_tokens": 5}}
        else:
            prompt = body["messages"][-1]["content"]
            out = {"model": body["model"], "content": [{"type": "text", "text": self._answer(prompt)}],
                   "usage": {"input_tokens": 40, "output_tokens": 5}}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture(scope="module")
def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeLLM)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture(autouse=True)
def reset(monkeypatch):
    FakeLLM.mode = "ok"
    FakeLLM.seen = []
    monkeypatch.setenv("FAKE_KEY", "sk-test-123")


def test_openai_compatible_roundtrip_and_cost(server):
    llm = LLMSpecialist("gpt", ("math", "logic"), OpenAICompatibleBackend("m1", server, "FAKE_KEY"),
                        price_in_per_1k=1.0, price_out_per_1k=2.0)
    out = llm.solve(Task("1", "math.arith", "2 + 3 * 4", 14))
    assert out.value == 14
    assert out.cost == pytest.approx(40 / 1000 * 1.0 + 5 / 1000 * 2.0)
    path, headers, body = FakeLLM.seen[-1]
    assert path == "/chat/completions" and headers["authorization"] == "Bearer sk-test-123"
    assert body["temperature"] == 0 and body["messages"][0]["role"] == "system"
    assert llm.solve(Task("2", "logic.bool", "(True and False) or True", True)).value is True
    assert llm.solve(Task("3", "math.sort", [3, 1, 2], [1, 2, 3])).value == [1, 2, 3]
    assert "sk-test" not in json.dumps(llm.describe())  # segredo nunca aparece nos metadados


def test_anthropic_roundtrip(server):
    llm = LLMSpecialist("claude", ("math",), AnthropicBackend("m2", server, "FAKE_KEY"))
    assert llm.solve(Task("1", "math.arith", "7 - 10", -3)).value == -3
    path, headers, body = FakeLLM.seen[-1]
    assert path == "/v1/messages" and headers["x-api-key"] == "sk-test-123"
    assert headers["anthropic-version"] == "2023-06-01" and "system" in body


@pytest.mark.parametrize("mode,exc", [("429", RateLimited), ("500", BackendError), ("garbage", BackendError)])
def test_http_errors_are_technical_failures(server, mode, exc):
    FakeLLM.mode = mode
    llm = LLMSpecialist("gpt", ("math",), OpenAICompatibleBackend("m", server, "FAKE_KEY"))
    with pytest.raises(exc):
        llm.solve(Task("1", "math.arith", "1 + 1", 2))


def test_missing_credential_is_explicit(server, monkeypatch):
    monkeypatch.delenv("FAKE_KEY")
    llm = LLMSpecialist("gpt", ("math",), OpenAICompatibleBackend("m", server, "FAKE_KEY"))
    with pytest.raises(BackendError, match="FAKE_KEY"):
        llm.solve(Task("1", "math.arith", "1 + 1", 2))


def test_wrong_format_is_invalid_input_not_wrong_answer(server):
    llm = LLMSpecialist("gpt", ("text",), OpenAICompatibleBackend("m", server, "FAKE_KEY"),
                        parsers={"text.upper": _parse_int})
    with pytest.raises(InvalidInput):
        llm.solve(Task("1", "text.upper", "abc", "ABC"))  # servidor responde "???"


def test_coordinator_with_real_http_specialists(server):
    """Sistema: núcleo + roteador adaptativo + dois adaptadores HTTP, timeout e circuito."""
    FakeLLM.mode = "ok"
    fast = LLMSpecialist("a", ("math",), OpenAICompatibleBackend("m", server, "FAKE_KEY"), price_in_per_1k=0.1)
    other = LLMSpecialist("b", ("math",), AnthropicBackend("m", server, "FAKE_KEY"), price_in_per_1k=1.0)
    c = Coordinator([fast, other], AdaptiveRouter(seed=0), max_attempts=2)
    outs = [c.run(Task(f"t{i}", "math.arith", f"{i} + {i}", 2 * i)) for i in range(20)]
    assert all(o.success for o in outs)
    FakeLLM.mode = "slow"
    slow = LLMSpecialist("s", ("math",), OpenAICompatibleBackend("m", server, "FAKE_KEY"), timeout=0.2)
    c2 = Coordinator([slow], AdaptiveRouter(), breaker_threshold=2)
    o = c2.run(Task("x", "math.arith", "1 + 1", 2))
    assert o.error_kind in ("timeout", "error") and not o.success


def test_parsers():
    assert _parse_int("The answer is -42.") == -42
    assert _parse_int("1,234") == 1234
    assert _parse_bool("True\n(because...)") is True
    assert _parse_list("Sure: [1, 2, 3]") == [1, 2, 3]
    for f, bad in ((_parse_int, "none"), (_parse_bool, "maybe"), (_parse_list, "[1, 'a']")):
        with pytest.raises(InvalidInput):
            f(bad)


# --- N-01: contrato do corpo para a API oficial da OpenAI (fonte única em maestro.openai_contract) ---

def test_official_openai_dialect_sends_max_completion_tokens_on_the_wire(server):
    llm = LLMSpecialist("gpt", ("math",), OpenAICompatibleBackend("gpt-6.1-terra", server, "FAKE_KEY", dialect="openai"))
    out = llm.solve(Task("t", "math.arith", "2+3"))
    assert out.value == 5
    body = FakeLLM.seen[-1][2]
    assert "max_tokens" not in body and isinstance(body["max_completion_tokens"], int)
    assert body["reasoning_effort"] == "none" and "temperature" not in body


def test_official_openai_conventional_model_keeps_temperature_but_not_max_tokens(server):
    b = OpenAICompatibleBackend("gpt-4o-mini", server, "FAKE_KEY", dialect="openai")
    b.complete("s", "Compute the integer value of: 1+1", 16, 5.0)
    body = FakeLLM.seen[-1][2]
    assert body["max_completion_tokens"] == 16 and body["temperature"] == 0
    assert "max_tokens" not in body and "reasoning_effort" not in body


def test_compatible_servers_keep_max_tokens(server):
    b = OpenAICompatibleBackend("local", server, "FAKE_KEY")
    assert b.dialect == "compatible"
    b.complete("s", "Compute the integer value of: 1+1", 16, 5.0)
    body = FakeLLM.seen[-1][2]
    assert body["max_tokens"] == 16 and "max_completion_tokens" not in body


@pytest.mark.parametrize("url,expected", [("https://api.openai.com/v1", "openai"),
                                          ("https://API.OPENAI.COM/v1/", "openai"),
                                          ("https://api.openai.com.evil.example/v1", "compatible"),
                                          ("http://127.0.0.1:8000/v1", "compatible")])
def test_dialect_auto_detects_only_the_official_host(url, expected):
    assert OpenAICompatibleBackend("m", url).dialect == expected


@pytest.mark.parametrize("bad", [0, -1, True, 1.5, "8"])
def test_invalid_token_limit_is_refused_before_any_request(bad, server):
    with pytest.raises(ValueError):
        OpenAICompatibleBackend("m", server, "FAKE_KEY", dialect="openai").complete("s", "p", bad, 5.0)
    assert FakeLLM.seen == []


def test_unknown_dialect_is_refused():
    with pytest.raises(ValueError):
        OpenAICompatibleBackend("m", dialect="anthropic")


def test_all_three_clients_share_one_contract():
    from maestro import openai_contract
    from maestro.bridge import core
    from maestro.platform.providers import PROVIDERS, Provider
    assert core.REASONING_NONE is openai_contract.REASONING_NONE
    p = Provider(PROVIDERS["openai"], "sk-x")
    assert p._limit(32, "none") == openai_contract.limit_field(True, 32, "none")
    for pid in ("deepseek", "xai"):
        assert Provider(PROVIDERS[pid], "k")._limit(32, None) == {"max_tokens": 32}
