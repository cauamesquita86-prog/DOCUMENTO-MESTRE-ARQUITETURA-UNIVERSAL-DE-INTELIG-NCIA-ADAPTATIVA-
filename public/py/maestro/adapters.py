"""Adaptadores para especialistas reais (modelos de linguagem e serviços HTTP).

O núcleo não conhece nenhum fornecedor: ele vê apenas ``Specialist``. Esta
camada traduz uma tarefa em uma chamada a um *backend* e a resposta em um
valor tipado.

Backends incluídos (somente biblioteca padrão, ``urllib``):

* ``OpenAICompatibleBackend`` — qualquer servidor que implemente
  ``POST {base_url}/chat/completions`` (OpenAI, vLLM, llama.cpp server,
  Ollama em modo compatível, LM Studio…);
* ``AnthropicBackend`` — ``POST {base_url}/v1/messages``.

Credenciais são lidas de variáveis de ambiente no momento da chamada e nunca
são gravadas em logs, memória ou ``describe()``.

ESTADO DE VALIDAÇÃO: os adaptadores são testados contra um servidor HTTP
local que imita os protocolos (``tests/test_adapters.py``). A integração com
provedores reais **não foi validada** neste repositório por falta de
credenciais; ver ``docs/AUDITORIA.md``.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request

from .openai_contract import generation_kwargs, limit_field
from .netsafe import OPENER
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from .specialists import InvalidInput, Specialist, SpecialistError, UnsupportedTask
from .types import SpecialistOutput, Task


class BackendError(SpecialistError):
    """Falha técnica no backend (rede, HTTP, formato)."""


class RateLimited(BackendError):
    pass


class BackendTimeout(BackendError, TimeoutError):
    """Tempo de rede esgotado: o núcleo classifica como ``timeout`` (não ``error``)."""


@dataclass
class Completion:
    text: str
    input_tokens: int
    output_tokens: int
    model: str


class ChatBackend(Protocol):
    model: str

    def complete(self, system: str, prompt: str, max_tokens: int, timeout: float) -> Completion: ...


def _post_json(url: str, headers: dict[str, str], body: dict[str, Any], timeout: float) -> dict[str, Any]:
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method="POST", headers={"content-type": "application/json", **headers})
    try:
        with OPENER.open(req, timeout=timeout) as resp:  # 3xx não é seguido: a chave não vaza
            raw = resp.read(2_000_000)
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise RateLimited(f"HTTP 429 de {url}") from None
        raise BackendError(f"HTTP {exc.code} de {url}") from None
    except TimeoutError:
        raise BackendTimeout(f"tempo de rede esgotado ({timeout}s)") from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise BackendTimeout(f"tempo de rede esgotado ({timeout}s)") from None
        raise BackendError(f"falha de rede: {type(exc).__name__}") from None
    except OSError as exc:
        raise BackendError(f"falha de rede: {type(exc).__name__}") from None
    try:
        return json.loads(raw)
    except ValueError:
        raise BackendError("resposta não é JSON") from None


def _api_key(env: str | None) -> str | None:
    if env is None:
        return None
    key = os.environ.get(env)
    if not key:
        raise BackendError(f"variável de ambiente {env} não definida")
    return key


class OpenAICompatibleBackend:
    """``dialect`` decide o contrato do corpo:

    * ``"openai"`` — API oficial: ``max_completion_tokens`` (``max_tokens`` é obsoleto e recusado por modelos de
      raciocínio); nos modelos de ``REASONING_NONE`` envia ``reasoning_effort: "none"`` e omite ``temperature``;
    * ``"compatible"`` — servidores compatíveis (vLLM, llama.cpp, Ollama…): ``max_tokens`` e ``temperature: 0``;
    * ``"auto"`` (padrão) — ``"openai"`` quando o host é ``api.openai.com``, senão ``"compatible"``.
    """

    def __init__(self, model: str, base_url: str = "https://api.openai.com/v1", api_key_env: str | None = "OPENAI_API_KEY",
                 dialect: str = "auto"):
        if dialect not in ("auto", "openai", "compatible"):
            raise ValueError("dialect deve ser auto, openai ou compatible")
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env
        if dialect == "auto":
            from urllib.parse import urlsplit
            dialect = "openai" if (urlsplit(self.base_url).hostname or "").lower() == "api.openai.com" else "compatible"
        self.dialect = dialect

    def body(self, system: str, prompt: str, max_tokens: int) -> dict[str, Any]:
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
        if self.dialect == "compatible":
            return {"model": self.model, **limit_field(False, max_tokens), "temperature": 0, "messages": msgs}
        return {"model": self.model, **limit_field(True, max_tokens), **generation_kwargs(self.model), "messages": msgs}

    def complete(self, system: str, prompt: str, max_tokens: int, timeout: float) -> Completion:
        key = _api_key(self.api_key_env)
        headers = {"authorization": f"Bearer {key}"} if key else {}
        body = self.body(system, prompt, max_tokens)
        r = _post_json(f"{self.base_url}/chat/completions", headers, body, timeout)
        try:
            text = r["choices"][0]["message"]["content"] or ""
            usage = r.get("usage", {})
            return Completion(text, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0)),
                              r.get("model", self.model))
        except (KeyError, IndexError, TypeError):
            raise BackendError("formato inesperado (chat/completions)") from None


class AnthropicBackend:
    def __init__(self, model: str, base_url: str = "https://api.anthropic.com", api_key_env: str | None = "ANTHROPIC_API_KEY",
                 api_version: str = "2023-06-01"):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env
        self.api_version = api_version

    def complete(self, system: str, prompt: str, max_tokens: int, timeout: float) -> Completion:
        key = _api_key(self.api_key_env)
        headers = {"anthropic-version": self.api_version}
        if key:
            headers["x-api-key"] = key
        body = {"model": self.model, "max_tokens": max_tokens, "system": system,
                "messages": [{"role": "user", "content": prompt}]}
        r = _post_json(f"{self.base_url}/v1/messages", headers, body, timeout)
        try:
            text = "".join(b.get("text", "") for b in r["content"] if b.get("type") == "text")
            usage = r.get("usage", {})
            return Completion(text, int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0)),
                              r.get("model", self.model))
        except (KeyError, TypeError):
            raise BackendError("formato inesperado (messages)") from None


# ---------------------------------------------------------------------------
# Tradução tarefa <-> texto
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = ("You are a precise solver. Reply with ONLY the final answer, on a single line, "
                 "with no explanation, no units and no code fences.")

PROMPTS: dict[str, Callable[[Any], str]] = {
    "math.arith": lambda p: f"Compute the integer value of: {p}",
    "math.sort": lambda p: f"Sort ascending and reply as a JSON list of integers: {json.dumps(p)}",
    "text.reverse": lambda p: f"Reverse the characters of this string exactly: {p}",
    "text.upper": lambda p: f"Convert to uppercase exactly: {p}",
    "text.vowels": lambda p: f"How many vowels (a, e, i, o, u) are in: {p}",
    "logic.bool": lambda p: f"Evaluate this Python boolean expression and reply True or False: {p}",
}


def _first_line(text: str) -> str:
    text = text.strip().strip("`").strip()
    return text.splitlines()[0].strip() if text else ""


def _parse_int(text: str) -> int:
    m = re.search(r"-?\d+", _first_line(text).replace(",", ""))
    if not m:
        raise InvalidInput("resposta sem inteiro")
    return int(m.group())


def _parse_bool(text: str) -> bool:
    t = _first_line(text).lower()
    if t.startswith("true"):
        return True
    if t.startswith("false"):
        return False
    raise InvalidInput("resposta não é booleana")


def _parse_list(text: str) -> list[int]:
    m = re.search(r"\[.*?\]", text, re.S)
    if not m:
        raise InvalidInput("resposta sem lista")
    try:
        v = json.loads(m.group())
    except ValueError:
        raise InvalidInput("lista malformada") from None
    if not isinstance(v, list) or not all(isinstance(x, int) for x in v):
        raise InvalidInput("lista não contém apenas inteiros")
    return v


PARSERS: dict[str, Callable[[str], Any]] = {
    "math.arith": _parse_int,
    "math.sort": _parse_list,
    "text.reverse": _first_line,
    "text.upper": _first_line,
    "text.vowels": _parse_int,
    "logic.bool": _parse_bool,
}


class LLMSpecialist(Specialist):
    """Especialista apoiado em um modelo de linguagem via ``ChatBackend``.

    Custo real: ``input_tokens/1000·price_in + output_tokens/1000·price_out``.
    O custo *nominal* (usado antes da 1ª chamada, para orçamento e roteamento)
    é uma estimativa grosseira que supõe ~100 tokens de entrada e ``max_tokens``
    de saída; ele é substituído pelo custo observado assim que houver chamadas.
    (preços informados pelo operador — não embutimos tabelas de preço que
    mudam com o tempo). Latência: tempo de parede medido.
    Respostas que não seguem o formato pedido viram ``InvalidInput`` (falha
    de formato), distinta de "resposta errada", que só o avaliador/verificador detecta.
    """

    kind = "llm"

    def __init__(self, name: str, domains: tuple[str, ...], backend: ChatBackend, price_in_per_1k: float = 0.0,
                 price_out_per_1k: float = 0.0, max_tokens: int = 64, timeout: float = 30.0,
                 expected_latency: float = 1.0, prompts: dict[str, Callable[[Any], str]] | None = None,
                 parsers: dict[str, Callable[[str], Any]] | None = None, version: str | None = None):
        super().__init__(name, domains, nominal_cost=price_in_per_1k * 0.1 + price_out_per_1k * max_tokens / 1000,
                         nominal_latency=expected_latency, version=version or backend.model, timeout=timeout,
                         limits={"max_tokens": max_tokens})
        self.backend = backend
        self.price_in = price_in_per_1k
        self.price_out = price_out_per_1k
        self.max_tokens = max_tokens
        self.prompts = {**PROMPTS, **(prompts or {})}
        self.parsers = {**PARSERS, **(parsers or {})}

    def describe(self) -> dict[str, Any]:
        d = super().describe()
        d["backend"] = type(self.backend).__name__
        d["model"] = self.backend.model
        return d

    def solve(self, task: Task, attempt: int = 0) -> SpecialistOutput:
        if not self.can_handle(task.category):
            raise UnsupportedTask(f"{self.name} não cobre {task.category}")
        prompt_fn, parser = self.prompts.get(task.category), self.parsers.get(task.category)
        if prompt_fn is None or parser is None:
            raise UnsupportedTask(f"sem prompt/parser para {task.category}")
        prompt = prompt_fn(task.payload)
        if len(prompt) > 20_000:
            raise InvalidInput("prompt excede 20 000 caracteres")
        t0 = time.perf_counter()
        c = self.backend.complete(SYSTEM_PROMPT, prompt, self.max_tokens, self.timeout or 30.0)
        latency = time.perf_counter() - t0
        cost = c.input_tokens / 1000 * self.price_in + c.output_tokens / 1000 * self.price_out
        return SpecialistOutput(value=parser(c.text), cost=cost, latency=latency)
