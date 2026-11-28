"""Adaptadores oficiais de provedores (somente HTTP das APIs públicas documentadas; nada de cookies ou sessões web).

Cada provedor tem protocolo próprio; três famílias cobrem os cinco iniciais:

* ``openai``    — OpenAI, DeepSeek e xAI (API compatível com ``/chat/completions`` e ``/models``);
* ``anthropic`` — Messages API (``/v1/messages``, ``/v1/models``);
* ``gemini``    — Google Generative Language API (``:generateContent``, ``/models``).

A chave chega por argumento (vinda do cofre), é usada só no cabeçalho da requisição e nunca
aparece em mensagens de erro (``redact`` com o valor literal).

ESTADO DE VALIDAÇÃO: testados contra servidores locais que imitam os protocolos
(``tests/test_platform_*.py``). Chamadas a provedores reais dependem de chaves do usuário;
ver docs/PLATAFORMA.md §Validação.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from ..redact import redact

MAX_RESPONSE_BYTES = 4_000_000
# Provedores ecoam a chave recebida em mensagens de erro (ex.: OpenAI "Incorrect API key provided: <chave>").
# A redação pelo valor literal não basta quando a chave é injetada por um proxy ou tem formato desconhecido.
_ECHOED_KEY = re.compile(r"(?i)((?:api[ _-]?key|key|token)(?: provided)?\s*[:=]\s*)([^\s\"',.]{3,})")
_MODEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@-]{0,199}")


class ProviderError(RuntimeError):
    kind = "error"


class AuthError(ProviderError):
    kind = "auth"


class RateLimited(ProviderError):
    kind = "rate_limited"


class ProviderTimeout(ProviderError):
    kind = "timeout"


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    name: str
    family: str
    base_url: str
    docs: str
    key_hint: str


PROVIDERS: dict[str, ProviderSpec] = {p.id: p for p in [
    ProviderSpec("openai", "OpenAI", "openai", "https://api.openai.com/v1",
                 "https://platform.openai.com/docs/api-reference", "chave de API da OpenAI Platform"),
    ProviderSpec("anthropic", "Anthropic", "anthropic", "https://api.anthropic.com",
                 "https://docs.anthropic.com/en/api", "chave de API do Anthropic Console"),
    ProviderSpec("gemini", "Google Gemini", "gemini", "https://generativelanguage.googleapis.com/v1beta",
                 "https://ai.google.dev/api", "chave de API do Google AI Studio"),
    ProviderSpec("deepseek", "DeepSeek", "openai", "https://api.deepseek.com",
                 "https://api-docs.deepseek.com", "chave de API da DeepSeek Platform"),
    ProviderSpec("xai", "xAI", "openai", "https://api.x.ai/v1", "https://docs.x.ai", "chave de API do xAI Console"),
]}


@dataclass
class ModelInfo:
    id: str
    provider: str
    display_name: str | None = None
    context_tokens: int | None = None
    max_output_tokens: int | None = None
    modalities_in: list[str] | None = None
    capabilities: list[str] = field(default_factory=list)
    source: str = "listado pela API do provedor"


@dataclass
class Reply:
    text: str
    tokens_in: int | None
    tokens_out: int | None
    model: str
    latency: float
    raw_finish: str | None = None


def _request(method: str, url: str, headers: dict[str, str], body: dict | None, timeout: float, secret: str) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"content-type": "application/json", "user-agent": "maestro-platform", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read(4000).decode("utf-8", "replace")
        except Exception:
            pass
        raw_detail = detail
        detail = _ECHOED_KEY.sub(lambda m: m.group(1) + "***", redact(detail, (secret,)))[:300]
        host = urllib.parse.urlsplit(url).netloc
        # Gemini responde chave inválida com HTTP 400 + reason API_KEY_INVALID (verificado na API real em 2026-11-28)
        if exc.code in (401, 403) or (exc.code == 400 and ("API_KEY_INVALID" in raw_detail or "API key not valid" in raw_detail)):
            raise AuthError(f"{host} recusou a credencial (HTTP {exc.code}). {detail}") from None
        if exc.code == 429:
            raise RateLimited(f"{host} limitou as requisições (HTTP 429). {detail}") from None
        raise ProviderError(f"{host} respondeu HTTP {exc.code}. {detail}") from None
    except TimeoutError:
        raise ProviderTimeout(f"sem resposta em {timeout:.0f}s") from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise ProviderTimeout(f"sem resposta em {timeout:.0f}s") from None
        raise ProviderError(f"falha de rede: {redact(str(exc.reason), (secret,))[:200]}") from None
    except OSError as exc:
        raise ProviderError(f"falha de rede: {type(exc).__name__}") from None
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ProviderError("resposta grande demais")
    try:
        return json.loads(raw)
    except ValueError:
        raise ProviderError("resposta não é JSON") from None


class Provider:
    """Cliente de um provedor para UMA credencial."""

    def __init__(self, spec: ProviderSpec, api_key: str, base_url: str | None = None):
        if not api_key or len(api_key) > 500 or any(c in api_key for c in "\r\n"):
            raise ProviderError("chave de API vazia ou malformada")
        self.spec = spec
        self.key = api_key
        self.base = (base_url or spec.base_url).rstrip("/")

    def _h(self) -> dict[str, str]:
        f = self.spec.family
        if f == "anthropic":
            return {"x-api-key": self.key, "anthropic-version": "2023-06-01"}
        if f == "gemini":
            return {"x-goog-api-key": self.key}
        return {"authorization": f"Bearer {self.key}"}

    def list_models(self, timeout: float = 20.0) -> list[ModelInfo]:
        f, out = self.spec.family, []
        if f == "openai":
            r = _request("GET", f"{self.base}/models", self._h(), None, timeout, self.key)
            for m in r.get("data", []):
                if isinstance(m, dict) and isinstance(m.get("id"), str):
                    out.append(ModelInfo(m["id"], self.spec.id))
        elif f == "anthropic":
            url = f"{self.base}/v1/models?limit=100"
            for _ in range(20):
                r = _request("GET", url, self._h(), None, timeout, self.key)
                for m in r.get("data", []):
                    if isinstance(m, dict) and isinstance(m.get("id"), str):
                        out.append(ModelInfo(m["id"], self.spec.id, m.get("display_name"), capabilities=["texto"]))
                if not r.get("has_more") or not r.get("last_id"):
                    break
                url = f"{self.base}/v1/models?limit=100&after_id={urllib.parse.quote(str(r['last_id']))}"
        else:
            url = f"{self.base}/models?pageSize=200"
            for _ in range(20):
                r = _request("GET", url, self._h(), None, timeout, self.key)
                for m in r.get("models", []):
                    name = m.get("name", "") if isinstance(m, dict) else ""
                    if "generateContent" not in (m.get("supportedGenerationMethods") or []):
                        continue
                    out.append(ModelInfo(name.removeprefix("models/"), self.spec.id, m.get("displayName"),
                                         m.get("inputTokenLimit"), m.get("outputTokenLimit"), capabilities=["texto"]))
                tok = r.get("nextPageToken")
                if not tok:
                    break
                url = f"{self.base}/models?pageSize=200&pageToken={urllib.parse.quote(tok)}"
        return sorted(out, key=lambda m: m.id)

    def chat(self, model: str, system: str, prompt: str, max_tokens: int = 1024, timeout: float = 60.0,
             temperature: float | None = None) -> Reply:
        if not isinstance(model, str) or not _MODEL_RE.fullmatch(model) or ".." in model:
            raise ProviderError("identificador de modelo inválido")
        t0, f = time.monotonic(), self.spec.family
        if f == "openai":
            body: dict[str, Any] = {"model": model, "max_tokens": max_tokens,
                                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
            if temperature is not None:
                body["temperature"] = temperature
            r = _request("POST", f"{self.base}/chat/completions", self._h(), body, timeout, self.key)
            try:
                ch = r["choices"][0]
                text = ch["message"].get("content") or ""
                u = r.get("usage") or {}
                return Reply(text, u.get("prompt_tokens"), u.get("completion_tokens"), r.get("model", model),
                             time.monotonic() - t0, ch.get("finish_reason"))
            except (KeyError, IndexError, TypeError, AttributeError):
                raise ProviderError("formato inesperado em chat/completions") from None
        if f == "anthropic":
            body = {"model": model, "max_tokens": max_tokens, "system": system,
                    "messages": [{"role": "user", "content": prompt}]}
            if temperature is not None:
                body["temperature"] = temperature
            r = _request("POST", f"{self.base}/v1/messages", self._h(), body, timeout, self.key)
            try:
                text = "".join(b.get("text", "") for b in r["content"] if b.get("type") == "text")
                u = r.get("usage") or {}
                return Reply(text, u.get("input_tokens"), u.get("output_tokens"), r.get("model", model),
                             time.monotonic() - t0, r.get("stop_reason"))
            except (KeyError, TypeError, AttributeError):
                raise ProviderError("formato inesperado em messages") from None
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "systemInstruction": {"parts": [{"text": system}]},
                "generationConfig": {"maxOutputTokens": max_tokens, **({"temperature": temperature} if temperature is not None else {})}}
        r = _request("POST", f"{self.base}/models/{urllib.parse.quote(model, safe='-._')}:generateContent",
                     self._h(), body, timeout, self.key)
        try:
            cand = (r.get("candidates") or [{}])[0]
            parts = (cand.get("content") or {}).get("parts") or []
            text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
            u = r.get("usageMetadata") or {}
            if not text and not cand:
                raise ProviderError("resposta vazia (possível bloqueio de segurança do provedor)")
            return Reply(text, u.get("promptTokenCount"), u.get("candidatesTokenCount"), model,
                         time.monotonic() - t0, cand.get("finishReason"))
        except (KeyError, TypeError, AttributeError, IndexError):
            raise ProviderError("formato inesperado em generateContent") from None
