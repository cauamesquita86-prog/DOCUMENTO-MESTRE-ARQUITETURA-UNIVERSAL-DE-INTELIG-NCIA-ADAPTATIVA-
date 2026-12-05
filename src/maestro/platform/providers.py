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
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from ..openai_contract import limit_field
from ..netsafe import OPENER as _OPENER  # 3xx nunca é seguido (ver maestro/netsafe.py)
from ..netsafe import NoRedirect as _NoRedirect  # noqa: F401  (nome mantido por compatibilidade)
from dataclasses import dataclass, field
from typing import Any

from ..redact import redact

MAX_RESPONSE_BYTES = 4_000_000
# Provedores ecoam a chave recebida em mensagens de erro (ex.: OpenAI "Incorrect API key provided: <chave>").
# A redação pelo valor literal não basta quando a chave é injetada por um proxy ou tem formato desconhecido.
_ECHOED_KEY = re.compile(r"(?i)((?:api[ _-]?key|key|token)(?: provided)?\s*[:=]\s*)([^\s\"',.]{3,})")
_MODEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@-]{0,199}")


MAX_USAGE_TOKENS = 10**8  # contagem de tokens acima disso numa chamada é tratada como inválida (custo desconhecido)


def usage_tokens(v: Any) -> int | None:
    """Contagem de tokens vinda do provedor, validada: inteiro (ou float integral) finito em [0, MAX_USAGE_TOKENS].
    Qualquer outra coisa (negativo, NaN, inf, texto, bool, enorme) -> None = custo DESCONHECIDO. Antes um valor
    negativo virava custo negativo e reduzia o gasto registrado (orçamento e teto global contornáveis)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    if isinstance(v, float) and not (math.isfinite(v) and v.is_integer()):
        return None
    v = int(v)
    return v if 0 <= v <= MAX_USAGE_TOKENS else None


class ProviderError(RuntimeError):
    kind = "error"
    status: int | None = None  # código HTTP, quando a falha veio de uma resposta HTTP


# Erros que só acontecem DEPOIS de o pedido chegar ao provedor (resposta parcial, inválida, corte no meio, 500):
# o provedor pode ter processado e cobrado. Falhas antes do envio (DNS, conexão recusada) não entram aqui.
_AFTER_SEND_MARKERS = ("fluxo interrompido", "fluxo parado", "resposta não é JSON", "resposta grande demais",
                       "formato inesperado", "resposta vazia", "erro no fluxo")
_AFTER_SEND_NET = ("ConnectionResetError", "RemoteDisconnected", "IncompleteRead", "BrokenPipeError",
                   "ConnectionAbortedError")


def reached_provider(exc: BaseException) -> bool:
    """True se o erro implica que o pedido chegou ao provedor e PODE ter sido cobrado (custo nunca zero)."""
    if isinstance(exc, ProviderTimeout):
        return True
    msg = str(exc)
    m = re.search(r"HTTP (\d{3})", msg)
    code = getattr(exc, "status", None) or (int(m.group(1)) if m else None)
    if code in (500, 502, 504):
        return True
    if any(k in msg for k in _AFTER_SEND_MARKERS):
        return True
    return msg.startswith("falha de rede") and any(k in msg for k in _AFTER_SEND_NET)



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
    # Azure: o endereço é o do SEU recurso (nome.openai.azure.com / nome.services.ai.azure.com); nunca IP.
    ProviderSpec("azure-openai", "Microsoft Azure OpenAI", "azure_openai", "",
                 "https://learn.microsoft.com/azure/ai-services/openai/reference",
                 "chave do recurso Azure OpenAI (Portal Azure → recurso → Chaves e Ponto de Extremidade)"),
    ProviderSpec("azure-foundry", "Microsoft Azure AI Foundry", "azure_foundry", "",
                 "https://learn.microsoft.com/azure/ai-foundry/model-inference/reference/reference-model-inference-api",
                 "chave do recurso Azure AI Foundry / AI Services (Portal Azure → recurso → Chaves e Ponto de Extremidade)"),
]}

# Versões estáveis das APIs de dados do Azure (documentação oficial da Microsoft)
AZURE_OPENAI_API = "2024-10-21"            # chat/completions por implantação
AZURE_OPENAI_LIST_API = "2023-03-15-preview"  # listagem de implantações no plano de dados (alguns recursos não oferecem)
AZURE_FOUNDRY_API = "2024-05-01-preview"   # Azure AI Model Inference API
_AZURE_MCT: set[tuple[str, str]] = set()  # implantações Azure que exigem max_completion_tokens (aprendido)
_AZURE_HOST = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}\.(openai\.azure\.com|cognitiveservices\.azure\.com|services\.ai\.azure\.com)$")


def azure_endpoint(url: str) -> str:
    """Normaliza o endereço do recurso Azure e recusa qualquer outra coisa (IP, porta, http, domínio de terceiros):
    o usuário cola o "Ponto de extremidade" do Portal Azure e o MAESTRO monta as rotas. Também evita SSRF."""
    if not isinstance(url, str):
        raise ProviderError("informe o ponto de extremidade do recurso Azure")
    u = urllib.parse.urlsplit(url.strip())
    host = (u.hostname or "").lower()
    if u.scheme != "https" or u.port is not None or u.username or not _AZURE_HOST.match(host):
        raise ProviderError("ponto de extremidade Azure inválido: use o endereço https://<recurso>.openai.azure.com, "
                            "https://<recurso>.cognitiveservices.azure.com ou https://<recurso>.services.ai.azure.com "
                            "mostrado no Portal Azure (sem IP, sem porta)")
    return f"https://{host}"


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
    response_id: str | None = None  # id da resposta no provedor (ex.: "chatcmpl-..."), quando o provedor o envia
    request_id: str | None = None   # cabeçalho x-request-id (ou request-id, Anthropic) da resposta HTTP, quando presente




def _open(method: str, url: str, headers: dict[str, str], body: dict | None, timeout: float, secret: str):
    """Abre a requisição e traduz erros HTTP/rede; devolve a resposta aberta (quem chama fecha)."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"content-type": "application/json", "user-agent": "maestro-platform", **headers})
    try:
        return _OPENER.open(req, timeout=timeout)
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
        err = ProviderError(f"{host} respondeu HTTP {exc.code}. {detail}")
        err.status = exc.code
        raise err from None
    except TimeoutError:
        raise ProviderTimeout(f"sem resposta em {timeout:.0f}s") from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise ProviderTimeout(f"sem resposta em {timeout:.0f}s") from None
        raise ProviderError(f"falha de rede: {redact(str(exc.reason), (secret,))[:200]}") from None
    except OSError as exc:
        raise ProviderError(f"falha de rede: {type(exc).__name__}") from None


def _request_meta(method: str, url: str, headers: dict[str, str], body: dict | None, timeout: float,
                  secret: str) -> tuple[dict, str | None]:
    """Como ``_request``, mas devolve também o cabeçalho ``x-request-id`` (rastreabilidade no provedor)."""
    resp = _open(method, url, headers, body, timeout, secret)
    try:
        rid = _clean_id(resp.headers.get("x-request-id") or resp.headers.get("request-id")) if getattr(resp, "headers", None) is not None else None
        raw = resp.read(MAX_RESPONSE_BYTES + 1)
    except TimeoutError:
        raise ProviderTimeout(f"sem resposta em {timeout:.0f}s") from None
    except OSError as exc:
        raise ProviderError(f"falha de rede: {type(exc).__name__}") from None
    finally:
        resp.close()
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ProviderError("resposta grande demais")
    try:
        return json.loads(raw), rid
    except ValueError:
        raise ProviderError("resposta não é JSON") from None


def _request(method: str, url: str, headers: dict[str, str], body: dict | None, timeout: float, secret: str) -> dict:
    return _request_meta(method, url, headers, body, timeout, secret)[0]


_ID_RE = re.compile(r"[A-Za-z0-9_.:-]{1,200}")


def _clean_id(v) -> str | None:
    """Aceita só identificadores curtos e imprimíveis (um cabeçalho/campo hostil não injeta nada nos logs)."""
    return v if isinstance(v, str) and _ID_RE.fullmatch(v) else None


class Cancelled(ProviderError):
    kind = "cancelled"


def _sse(resp, cancel, timeout: float):
    """Itera os objetos JSON de um fluxo SSE (linhas ``data: ...``). Verifica o cancelamento a cada linha
    e fecha a conexão ao cancelar (o provedor deixa de enviar; não há garantia de que parou de processar)."""
    total = 0
    try:
        while True:
            if cancel is not None and cancel.is_set():
                raise Cancelled("cancelado pelo usuário durante a resposta")
            try:
                line = resp.readline(1_000_000)
            except TimeoutError:
                raise ProviderTimeout(f"fluxo parado por mais de {timeout:.0f}s") from None
            except OSError as exc:
                raise ProviderError(f"fluxo interrompido: {type(exc).__name__}") from None
            if not line:
                return
            total += len(line)
            if total > MAX_RESPONSE_BYTES:
                raise ProviderError("resposta grande demais")
            line = line.strip()
            if not line.startswith(b"data:"):
                continue
            payload = line[5:].strip()
            if payload == b"[DONE]":
                return
            try:
                yield json.loads(payload)
            except ValueError:
                continue
    finally:
        resp.close()


class Provider:
    """Cliente de um provedor para UMA credencial."""

    def __init__(self, spec: ProviderSpec, api_key: str, base_url: str | None = None):
        limit = 8000 if api_key.startswith("entra:") else 500  # token do Entra ID (JWT) é maior que uma chave
        if not api_key or len(api_key) > limit or any(c in api_key for c in "\r\n"):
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
        if f in ("azure_openai", "azure_foundry"):
            # "entra:<token>" = token do Microsoft Entra ID (OIDC/identidade); senão, chave do recurso
            return ({"authorization": f"Bearer {self.key[6:]}"} if self.key.startswith("entra:") else {"api-key": self.key})
        return {"authorization": f"Bearer {self.key}"}

    def _chat_url(self, model: str) -> str:
        f = self.spec.family
        if f == "azure_openai":
            return (f"{self.base}/openai/deployments/{urllib.parse.quote(model, safe='-._')}/chat/completions"
                    f"?api-version={AZURE_OPENAI_API}")
        if f == "azure_foundry":
            return f"{self.base}/models/chat/completions?api-version={AZURE_FOUNDRY_API}"
        return f"{self.base}/chat/completions"

    def _chat_body(self, model: str, body: dict) -> dict:
        if self.spec.family == "azure_openai":
            body.pop("model", None)  # a implantação vai na URL
        if self.spec.family == "azure_foundry":
            body.pop("stream_options", None)  # não faz parte da Model Inference API
        return body

    def _send_chat(self, opener, model: str, body: dict, timeout: float):
        """Envia o chat; no Azure OpenAI, implantações de modelos de raciocínio (série o, GPT-5) RECUSAM
        ``max_tokens`` (HTTP 400, "use max_completion_tokens"). O nome da implantação é livre, então o modelo não é
        conhecido antes do envio: na recusa, refaz UMA vez com ``max_completion_tokens`` e memoriza por implantação.
        Uma recusa de validação (400) acontece antes da inferência (sem geração de tokens)."""
        key = (self.base, model)
        if self.spec.family == "azure_openai" and key in _AZURE_MCT and "max_tokens" in body:
            body["max_completion_tokens"] = body.pop("max_tokens")
        try:
            return opener("POST", self._chat_url(model), self._h(), self._chat_body(model, body), timeout, self.key)
        except ProviderError as exc:
            if not (self.spec.family == "azure_openai" and exc.status == 400 and "max_tokens" in body
                    and "max_completion_tokens" in str(exc)):
                raise
            body["max_completion_tokens"] = body.pop("max_tokens")
            _AZURE_MCT.add(key)
            return opener("POST", self._chat_url(model), self._h(), self._chat_body(model, body), timeout, self.key)

    def list_models(self, timeout: float = 20.0) -> list[ModelInfo]:
        f, out = self.spec.family, []
        if f == "azure_openai":
            try:
                r = _request("GET", f"{self.base}/openai/deployments?api-version={AZURE_OPENAI_LIST_API}", self._h(), None,
                             timeout, self.key)
            except AuthError:
                raise
            except ProviderError as exc:
                if exc.status in (400, 404):
                    raise ProviderError("este recurso não lista implantações por chave: use \"Conectar com a Microsoft\" "
                                        "(descoberta automática) ou informe o nome das implantações") from None
                raise
            for d in r.get("data", []):
                if isinstance(d, dict) and isinstance(d.get("id"), str):
                    st = d.get("status")
                    out.append(ModelInfo(d["id"], self.spec.id, f"{d.get('model') or '?'}" + (f" ({st})" if st and st != "succeeded" else ""),
                                         capabilities=["texto"], source="implantação listada pelo recurso Azure"))
            return sorted(out, key=lambda m: m.id)
        if f == "azure_foundry":
            try:
                r = _request("GET", f"{self.base}/models/info?api-version={AZURE_FOUNDRY_API}", self._h(), None, timeout, self.key)
                if isinstance(r.get("model_name"), str):
                    out.append(ModelInfo(r["model_name"], self.spec.id, r.get("model_provider_name"), capabilities=["texto"],
                                         source="implantação informada pelo endpoint Azure"))
            except AuthError:
                raise
            except ProviderError as exc:
                if exc.status is None:  # rede: não dá para afirmar que a chave vale
                    raise
                # recurso multi-modelo: credencial aceita, mas sem listagem no plano de dados → descoberta ou nomes informados
            return out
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

    def _limit(self, max_tokens: int, reasoning_effort: str | None) -> dict[str, Any]:
        """Campo de limite de saída (contrato em ``maestro.openai_contract``)."""
        return limit_field(self.spec.id == "openai", max_tokens, reasoning_effort)

    def chat(self, model: str, system: str, prompt: str, max_tokens: int = 1024, timeout: float = 60.0,
             temperature: float | None = None, reasoning_effort: str | None = None) -> Reply:
        if not isinstance(model, str) or not _MODEL_RE.fullmatch(model) or ".." in model:
            raise ProviderError("identificador de modelo inválido")
        t0, f = time.monotonic(), self.spec.family
        if f in ("openai", "azure_openai", "azure_foundry"):
            body: dict[str, Any] = {"model": model, **self._limit(max_tokens, reasoning_effort),
                                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
            if temperature is not None:
                body["temperature"] = temperature
            r, rid = self._send_chat(_request_meta, model, body, timeout)
            try:
                ch = r["choices"][0]
                text = ch["message"].get("content") or ""
                u = r.get("usage") or {}
                return Reply(text, u.get("prompt_tokens"), u.get("completion_tokens"), r.get("model", model),
                             time.monotonic() - t0, ch.get("finish_reason"), _clean_id(r.get("id")), rid)
            except (KeyError, IndexError, TypeError, AttributeError):
                raise ProviderError("formato inesperado em chat/completions") from None
        if f == "anthropic":
            body = {"model": model, "max_tokens": max_tokens, "system": system,
                    "messages": [{"role": "user", "content": prompt}]}
            if temperature is not None:
                body["temperature"] = temperature
            r, rid = _request_meta("POST", f"{self.base}/v1/messages", self._h(), body, timeout, self.key)
            try:
                text = "".join(b.get("text", "") for b in r["content"] if b.get("type") == "text")
                u = r.get("usage") or {}
                return Reply(text, u.get("input_tokens"), u.get("output_tokens"), r.get("model", model),
                             time.monotonic() - t0, r.get("stop_reason"), _clean_id(r.get("id")), rid)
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
            return Reply(text, u.get("promptTokenCount"), u.get("candidatesTokenCount"), r.get("modelVersion") or model,
                         time.monotonic() - t0, cand.get("finishReason"), _clean_id(r.get("responseId")))
        except (KeyError, TypeError, AttributeError, IndexError):
            raise ProviderError("formato inesperado em generateContent") from None

    def chat_stream(self, model: str, system: str, prompt: str, on_delta, max_tokens: int = 1024, timeout: float = 60.0,
                    cancel=None, temperature: float | None = None, reasoning_effort: str | None = None) -> Reply:
        """Como ``chat``, mas chama ``on_delta(texto_parcial_novo)`` à medida que o provedor envia (SSE).
        Em cancelamento levanta ``Cancelled`` com o texto já recebido em ``exc.partial``."""
        if not isinstance(model, str) or not _MODEL_RE.fullmatch(model) or ".." in model:
            raise ProviderError("identificador de modelo inválido")
        t0, f, parts = time.monotonic(), self.spec.family, []
        tin = tout = finish = None
        got = model

        def emit(txt):
            if txt:
                parts.append(txt)
                on_delta(txt)
        try:
            if f in ("openai", "azure_openai", "azure_foundry"):
                body: dict[str, Any] = {"model": model, **self._limit(max_tokens, reasoning_effort), "stream": True,
                                        "stream_options": {"include_usage": True},
                                        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
                if temperature is not None:
                    body["temperature"] = temperature
                resp = self._send_chat(_open, model, body, timeout)
                for ev in _sse(resp, cancel, timeout):
                    got = ev.get("model", got)
                    for ch in ev.get("choices") or []:
                        emit(((ch.get("delta") or {}).get("content")) or "")
                        finish = ch.get("finish_reason") or finish
                    u = ev.get("usage")
                    if u:
                        tin, tout = u.get("prompt_tokens"), u.get("completion_tokens")
            elif f == "anthropic":
                body = {"model": model, "max_tokens": max_tokens, "system": system, "stream": True,
                        "messages": [{"role": "user", "content": prompt}]}
                if temperature is not None:
                    body["temperature"] = temperature
                resp = _open("POST", f"{self.base}/v1/messages", self._h(), body, timeout, self.key)
                for ev in _sse(resp, cancel, timeout):
                    t = ev.get("type")
                    if t == "message_start":
                        m = ev.get("message") or {}
                        got, tin = m.get("model", got), (m.get("usage") or {}).get("input_tokens")
                    elif t == "content_block_delta":
                        emit((ev.get("delta") or {}).get("text") or "")
                    elif t == "message_delta":
                        tout = (ev.get("usage") or {}).get("output_tokens", tout)
                        finish = (ev.get("delta") or {}).get("stop_reason") or finish
                    elif t == "error":
                        raise ProviderError(f"erro no fluxo: {str((ev.get('error') or {}).get('type'))[:80]}")
            else:
                body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                        "systemInstruction": {"parts": [{"text": system}]},
                        "generationConfig": {"maxOutputTokens": max_tokens,
                                             **({"temperature": temperature} if temperature is not None else {})}}
                resp = _open("POST", f"{self.base}/models/{urllib.parse.quote(model, safe='-._')}:streamGenerateContent?alt=sse",
                             self._h(), body, timeout, self.key)
                for ev in _sse(resp, cancel, timeout):
                    for cand in ev.get("candidates") or []:
                        for p in ((cand.get("content") or {}).get("parts") or []):
                            if isinstance(p, dict):
                                emit(p.get("text") or "")
                        finish = cand.get("finishReason") or finish
                    u = ev.get("usageMetadata")
                    if u:
                        tin, tout = u.get("promptTokenCount", tin), u.get("candidatesTokenCount", tout)
        except Cancelled as exc:
            exc.partial = "".join(parts)
            raise
        return Reply("".join(parts), tin, tout, got, time.monotonic() - t0, finish)
