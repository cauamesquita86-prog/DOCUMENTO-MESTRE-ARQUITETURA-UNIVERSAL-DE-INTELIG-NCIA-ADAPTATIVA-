"""AI_EXTERNAL_BRIDGE — ponte verificável entre o MAESTRO e a API oficial da OpenAI.

Reaproveita o cliente de ``maestro.platform.providers`` (nenhum segundo cliente HTTP). Cada execução gera um
desafio aleatório único; a resposta só é aceita se resolver ESSE desafio. Quatro estados, em ordem:

1. CONFIGURADO         — há chave, o endpoint é o oficial (https://api.openai.com/v1) e os limites são válidos;
2. CONECTADO           — GET /models respondeu 200 pelo endpoint oficial (gratuito; só com --network);
3. RESPOSTA AUTÊNTICA  — /chat/completions respondeu pelo endpoint oficial com id de resposta e x-request-id;
4. ROUNDTRIP VALIDADO  — o texto devolvido resolve o desafio único desta execução.

Execuções contra o simulador local recebem ``simulated=True`` e o rótulo SIMULADO: nunca valem como comunicação
real, e os estados 2–4 nunca são atribuídos a elas como reais.
"""

from __future__ import annotations

import json
import math
import os
import re
import secrets
import time
import urllib.parse
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .. import openai_contract as _contract

from ..platform.providers import reached_provider, usage_tokens
from ..platform.providers import (
    PROVIDERS,
    _clean_id,
    AuthError,
    Provider,
    ProviderError,
    ProviderTimeout,
    RateLimited,
)
from .. import __version__
from ..redact import redact

OFFICIAL_BASE = "https://api.openai.com/v1"
OFFICIAL_HOST = "api.openai.com"
DEFAULT_MODEL = "gpt-6.1-terra"

# Limites rígidos: nenhum argumento os ultrapassa.
HARD_MAX_TOKENS = 64
HARD_MAX_TIMEOUT = 30.0
HARD_MAX_RETRIES = 2
HARD_MAX_USD = 1.00
COOLDOWN_S = 60.0
STALE_LOCK_S = 900.0  # trava mais velha que isto é de processo morto (uma execução dura no máximo ~95 s)
EVIDENCE_SCHEMA = 1

# Preços OFICIAIS em USD por 1 milhão de tokens (entrada, saída), tarifa Standard, contexto curto.
# Fonte: https://developers.openai.com/api/docs/pricing.md e páginas de cada modelo
# (https://developers.openai.com/api/docs/models/<modelo>.md), consultadas em PRICES_CHECKED_AT.
# Preços mudam: um teste REAL continua exigindo --price-in/--price-out conferidos por quem autoriza, e a tabela
# serve de PISO: preço informado abaixo do oficial é recusado, porque subestimaria o teto de custo.
PRICES_CHECKED_AT = "2026-12-04"
PRICES = {
    "gpt-6.1-terra": (1.00, 5.00),  # contexto curto (≤272K de entrada); a ponte envia poucas centenas de tokens
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4.1-mini": (0.40, 1.60),
}
# Situação na documentação oficial na mesma data. "shut down" = desligado: recusado em modo real.
MODEL_STATUS = {
    "gpt-6.1-terra": "latest",
    "gpt-4o-mini": "deprecated",
    "gpt-4.1-mini": "deprecated",
    "gpt-4.1-nano": "shut down",
}

# Contrato compartilhado (fonte única em ``maestro.openai_contract``); nomes mantidos por compatibilidade.
REASONING_NONE = _contract.REASONING_NONE


def chat_kwargs(model: str) -> dict:
    """Parâmetros de geração por modelo, usados por roundtrip, bateria e multi-IA."""
    return _contract.generation_kwargs(model)


STATES = ("CONFIGURADO", "CONECTADO", "RESPOSTA AUTÊNTICA", "ROUNDTRIP VALIDADO")
_RESPONSE_ID = re.compile(r"chatcmpl-[A-Za-z0-9]{8,}")


class BridgeError(Exception):
    """Recusa ou falha da ponte; a mensagem já vem redigida."""


@dataclass
class Config:
    api_key: str | None
    model: str = DEFAULT_MODEL
    base_url: str = OFFICIAL_BASE
    max_tokens: int = 32
    timeout: float = 20.0
    retries: int = 0
    max_usd: float | None = None
    price_in: float | None = None
    price_out: float | None = None
    simulated: bool = False

    @classmethod
    def from_env(cls, **over) -> Config:
        key = os.environ.get("MAESTRO_BRIDGE_OPENAI_KEY") or os.environ.get("OPENAI_API_KEY") or None
        cfg = cls(api_key=key, model=os.environ.get("MAESTRO_BRIDGE_MODEL", DEFAULT_MODEL))
        for k, v in over.items():
            if v is not None:
                setattr(cfg, k, v)
        return cfg


def home() -> Path:
    return Path(os.environ.get("MAESTRO_BRIDGE_HOME") or Path.home() / ".maestro" / "bridge")


def check_config(cfg: Config) -> list[str]:
    """Problemas que impedem o estado CONFIGURADO (lista vazia = configurado)."""
    errs = []
    if not cfg.api_key:
        errs.append("chave ausente: defina MAESTRO_BRIDGE_OPENAI_KEY (ou OPENAI_API_KEY) no ambiente; nunca no chat")
    elif len(cfg.api_key) > 500 or any(c.isspace() or ord(c) < 32 for c in cfg.api_key):
        errs.append("chave malformada (espaço, quebra de linha ou tamanho > 500); corrija a variável de ambiente")
    u = urllib.parse.urlsplit(cfg.base_url)
    if not cfg.simulated:
        if u.scheme != "https":
            errs.append("TLS obrigatório: o endpoint precisa ser https")
        if cfg.base_url.rstrip("/") != OFFICIAL_BASE:
            errs.append(f"endpoint não oficial ({u.netloc or cfg.base_url}); só {OFFICIAL_BASE} conta como real")
    elif u.hostname not in ("127.0.0.1", "localhost"):
        errs.append("modo simulado só aceita o simulador local (127.0.0.1)")
    if not cfg.simulated and MODEL_STATUS.get(cfg.model) == "shut down":
        errs.append(f"modelo {cfg.model!r} está desligado (shut down) na documentação oficial; escolha outro")
    if not 1 <= cfg.max_tokens <= HARD_MAX_TOKENS:
        errs.append(f"max_tokens deve estar entre 1 e {HARD_MAX_TOKENS}")
    if not 1 <= cfg.timeout <= HARD_MAX_TIMEOUT:
        errs.append(f"timeout deve estar entre 1 e {HARD_MAX_TIMEOUT:.0f} s")
    if not 0 <= cfg.retries <= HARD_MAX_RETRIES:
        errs.append(f"retries deve estar entre 0 e {HARD_MAX_RETRIES}")
    return errs


def price(cfg: Config) -> tuple[float, float]:
    if cfg.price_in is not None and cfg.price_out is not None:
        return cfg.price_in, cfg.price_out
    if cfg.model in PRICES:
        return PRICES[cfg.model]
    raise BridgeError(f"modelo {cfg.model!r} sem preço conhecido: informe --price-in e --price-out (USD por 1M tokens)")


@dataclass
class Challenge:
    nonce: str
    a: int
    b: int

    @classmethod
    def new(cls) -> Challenge:
        return cls(secrets.token_hex(8), 100 + secrets.randbelow(900), 100 + secrets.randbelow(900))

    @property
    def expected(self) -> str:
        return f"BRIDGE-{self.nonce}-{self.a + self.b}"

    def prompt(self) -> str:
        return (f"BRIDGE-CHALLENGE nonce={self.nonce} a={self.a} b={self.b}\n"
                f"Responda SOMENTE com o texto BRIDGE-{self.nonce}-S, trocando S pela soma de a e b. Nada mais.")

    def check(self, text: str) -> bool:
        return re.search(rf"(?<![0-9A-Za-z-]){re.escape(self.expected)}(?![0-9A-Za-z])", text or "") is not None


SYSTEM = "Você é um verificador de conectividade. Siga a instrução literalmente."


def cost_ceiling(cfg: Config, ch: Challenge) -> float:
    """Pior caso em USD para TODAS as tentativas (entrada estimada com folga + saída no teto de max_tokens)."""
    pin, pout = price(cfg)
    tokens_in = (len(SYSTEM) + len(ch.prompt())) // 2 + 32  # ~2 caracteres/token: superestima de propósito
    per_call = (tokens_in * pin + cfg.max_tokens * pout) / 1_000_000
    return per_call * (1 + cfg.retries)


@dataclass
class RunResult:
    kind: str
    simulated: bool
    model: str
    endpoint_host: str
    states: dict = field(default_factory=dict)
    challenge_nonce: str | None = None
    response_id: str | None = None
    request_id: str | None = None
    served_model: str | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    cost_ceiling_usd: float | None = None
    cost_estimate_usd: float | None = None
    # not_executed | confirmed (uso válido devolvido) | possibly_billed (enviado, resultado desconhecido: timeout,
    # 5xx, corte, resposta inválida ou uso ausente/inválido — nunca tratado como custo zero) | simulated
    cost_state: str = "not_executed"
    attempts: int = 0
    latency_s: float | None = None
    reply_excerpt: str | None = None
    error: str | None = None
    started_at: str = ""
    label: str = ""

    def reached(self) -> str:
        best = "NENHUM"
        for s in STATES:
            if self.states.get(s):
                best = s
        return best


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _host(cfg: Config) -> str:
    return urllib.parse.urlsplit(cfg.base_url).netloc


def _provider(cfg: Config) -> Provider:
    return Provider(PROVIDERS["openai"], cfg.api_key or "", base_url=cfg.base_url)


def _printable(s: str) -> str:
    """Remove caracteres de controle (ESC, BEL, CR...): texto externo não comanda o terminal nem a evidência."""
    return "".join(c if c.isprintable() else " " for c in s)


def _safe(msg: str, cfg: Config) -> str:
    return _printable(redact(msg, (cfg.api_key,) if cfg.api_key else ())[:300])


def _label(simulated: bool) -> str:
    return "SIMULADO — não é comunicação real" if simulated else "REAL — endpoint oficial"


def status(cfg: Config) -> RunResult:
    """Sem rede. Diz apenas se está CONFIGURADO."""
    r = RunResult("status", cfg.simulated, cfg.model, _host(cfg), started_at=_now(), label=_label(cfg.simulated))
    errs = check_config(cfg)
    r.states["CONFIGURADO"] = not errs
    r.error = "; ".join(errs) or None
    return r


def connect_test(cfg: Config, network: bool = False) -> RunResult:
    """Sem --network: só configuração. Com --network: GET /models (gratuito, nenhum token gerado)."""
    r = status(cfg)
    r.kind = "connect-test"
    if not r.states["CONFIGURADO"] or not network:
        return r
    t0 = time.monotonic()
    r.attempts = 1
    try:
        models = _provider(cfg).list_models(timeout=cfg.timeout)
        r.states["CONECTADO"] = True
        r.reply_excerpt = f"{len(models)} modelos listados"
    except ProviderError as exc:
        r.error = f"{type(exc).__name__}: {_safe(str(exc), cfg)}"
    r.latency_s = round(time.monotonic() - t0, 3)
    return r


_TRANSIENT = (RateLimited, ProviderTimeout)


def _transient(exc: ProviderError) -> bool:
    """Só repete o que o provedor certamente NÃO processou: 429 e 503. Timeout, 502 e 504 podem ter sido processados
    (e cobrados) — repetir duplicaria a cobrança, então nunca são repetidos automaticamente."""
    status = getattr(exc, "status", None) or 0
    if isinstance(exc, ProviderTimeout) or status in (502, 504):
        return False
    return isinstance(exc, _TRANSIENT) or status == 503


class _Lock:
    """Impede duas execuções simultâneas e repetições acidentais em sequência (cooldown)."""

    def __init__(self, cooldown: float):
        self.dir = home()
        self.path = self.dir / "roundtrip.lock"
        self.last = self.dir / "last_paid_roundtrip"
        self.cooldown = cooldown
        self.fd = None

    def __enter__(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        try:
            self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            try:
                stale = time.time() - self.path.stat().st_mtime > STALE_LOCK_S
            except OSError:
                stale = False
            if stale:  # processo morto deixou a trava: recupera uma vez, com O_EXCL de novo (sem corrida)
                self.path.unlink(missing_ok=True)
                return self.__enter__()
            raise BridgeError(f"outra execução em andamento (trava em {self.path}); se não houver, apague o arquivo") from None
        if self.cooldown > 0 and self.last.exists():
            try:
                ago = time.time() - float(self.last.read_text().strip() or 0)
            except ValueError:
                ago = self.cooldown
            if ago < self.cooldown:
                self.__exit__()
                raise BridgeError(f"proteção contra duplicidade: último roundtrip pago há {ago:.0f} s "
                                  f"(mínimo {self.cooldown:.0f} s)")
        return self

    def mark_paid(self):
        self.last.write_text(str(time.time()))

    def __exit__(self, *a):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
            self.path.unlink(missing_ok=True)


def roundtrip_test(cfg: Config, confirm_paid: bool = False, sleep=time.sleep) -> RunResult:
    """Uma chamada /chat/completions com desafio único. Real só com --confirm-paid e --max-usd."""
    r = status(cfg)
    r.kind = "roundtrip-test"
    if not r.states["CONFIGURADO"]:
        return r
    ch = Challenge.new()
    r.challenge_nonce = ch.nonce
    if not cfg.simulated:
        if cfg.max_usd is None:
            raise BridgeError("limite monetário obrigatório: informe --max-usd")
        if not 0 < cfg.max_usd <= HARD_MAX_USD:
            raise BridgeError(f"--max-usd deve estar entre 0 e {HARD_MAX_USD:.2f}")
        if cfg.price_in is None or cfg.price_out is None:
            ref = PRICES.get(cfg.model)
            raise BridgeError("teste real exige --price-in e --price-out (USD por 1M tokens) conferidos na página oficial"
                              + (f"; tabela oficial de {PRICES_CHECKED_AT} para {cfg.model}: {ref[0]}/{ref[1]}" if ref else ""))
        if not all(math.isfinite(v) and 0 < v <= 1000 for v in (cfg.price_in, cfg.price_out)):
            raise BridgeError("preço inválido: --price-in e --price-out devem estar entre 0 e 1000")
        ref = PRICES.get(cfg.model)
        if ref and (cfg.price_in < ref[0] or cfg.price_out < ref[1]):
            raise BridgeError(f"preço informado abaixo do oficial de {PRICES_CHECKED_AT} para {cfg.model} "
                              f"({ref[0]}/{ref[1]} USD por 1M): o teto de custo seria subestimado")
        ceiling = cost_ceiling(cfg, ch)
        r.cost_ceiling_usd = round(ceiling, 6)
        if ceiling > cfg.max_usd:
            raise BridgeError(f"custo máximo estimado US$ {ceiling:.6f} excede --max-usd {cfg.max_usd}")
        if not confirm_paid:
            raise BridgeError("chamada paga não confirmada: repita com --confirm-paid (nada foi enviado)")
    with _Lock(0 if cfg.simulated else COOLDOWN_S) as lock:
        if not cfg.simulated:
            lock.mark_paid()  # ANTES de enviar: qualquer saída (erro, exceção, interrupção) conta para o cooldown
        prov = _provider(cfg)
        reply = None
        last_exc: Exception | None = None
        for attempt in range(1 + cfg.retries):
            r.attempts = attempt + 1
            try:
                reply = prov.chat(cfg.model, SYSTEM, ch.prompt(), max_tokens=cfg.max_tokens, timeout=cfg.timeout,
                                  **chat_kwargs(cfg.model))
                break
            except AuthError as exc:
                r.error = f"AuthError: {_safe(str(exc), cfg)}"
                break
            except ProviderError as exc:
                last_exc = exc
                r.error = f"{type(exc).__name__}: {_safe(str(exc), cfg)}"
                if not _transient(exc) or attempt == cfg.retries:
                    break
                sleep(min(8.0, 1.5 * 2 ** attempt))
    if reply is None:
        if not cfg.simulated and last_exc is not None and reached_provider(last_exc):
            r.cost_state = "possibly_billed"  # o pedido saiu; sem resposta válida não há como provar custo zero
            r.cost_estimate_usd = r.cost_ceiling_usd  # teto conservador, nunca zero
        elif cfg.simulated:
            r.cost_state = "simulated"
        return r
    r.error = None
    r.response_id, r.request_id = reply.response_id, reply.request_id
    served = _clean_id(reply.model)
    r.served_model = served if served is not None else _printable(str(reply.model))[:80]
    r.tokens_in, r.tokens_out = usage_tokens(reply.tokens_in), usage_tokens(reply.tokens_out)  # NaN/negativo -> None
    r.latency_s = round(reply.latency, 3)
    r.reply_excerpt = _safe(reply.text, cfg)[:120]
    r.states["CONECTADO"] = True
    authentic = (bool(reply.response_id and _RESPONSE_ID.fullmatch(reply.response_id)) and bool(reply.request_id)
                 and served is not None and (served == cfg.model or served.startswith(cfg.model + "-")))
    if not cfg.simulated:
        authentic = authentic and _host(cfg) == OFFICIAL_HOST
    r.states["RESPOSTA AUTÊNTICA"] = authentic
    r.states["ROUNDTRIP VALIDADO"] = authentic and ch.check(reply.text)
    if authentic and not r.states["ROUNDTRIP VALIDADO"]:
        r.error = "a resposta não resolve o desafio desta execução"
    elif not authentic:
        r.error = "resposta sem identificadores esperados (response_id/x-request-id/modelo)"
    if cfg.simulated:
        r.cost_state = "simulated"
    else:
        r.cost_state = "possibly_billed"  # até prova em contrário (uso válido + preço)
        r.cost_estimate_usd = r.cost_ceiling_usd
    if r.tokens_in is not None and r.tokens_out is not None:
        try:
            pin, pout = price(cfg)
            r.cost_estimate_usd = round((r.tokens_in * pin + r.tokens_out * pout) / 1_000_000, 8)
            if not cfg.simulated:
                r.cost_state = "confirmed"
        except BridgeError:
            pass
    return r


def save(r: RunResult) -> Path:
    d = home() / "runs"
    d.mkdir(parents=True, exist_ok=True)
    name = f"{r.started_at.replace(':', '')}-{r.kind}-{'sim' if r.simulated else 'real'}-{secrets.token_hex(8)}.json"
    p = d / name
    doc = {"schema": EVIDENCE_SCHEMA, "maestro_version": __version__} | asdict(r) | {"reached": r.reached()}
    with open(p, "x", encoding="utf-8") as fh:  # "x": nunca sobrescreve uma evidência existente
        fh.write(json.dumps(doc, ensure_ascii=False, indent=2))
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    return p


def load_runs(limit: int = 20) -> list[dict]:
    d = home() / "runs"
    if not d.is_dir():
        return []
    out = []
    for p in sorted(d.glob("*.json"))[-limit:]:
        try:
            out.append(json.loads(p.read_text()) | {"file": p.name})
        except (OSError, ValueError):
            continue
    return out
