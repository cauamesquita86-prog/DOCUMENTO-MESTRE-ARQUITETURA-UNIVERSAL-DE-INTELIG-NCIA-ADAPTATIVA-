"""MULTI_AI_BRIDGE — conecta, testa e compara várias IAs pelas APIs OFICIAIS.

O coordenador é o MAESTRO (este código), que pode ser acionado pelo Claude Code. Claude (Anthropic) também é um
participante, pela API. Os aplicativos do celular não expõem interface programável (ver docs/MULTI_AI_BRIDGE.md).

Regras, iguais às do AI_EXTERNAL_BRIDGE:
* uma IA só "responde" quando devolve resposta autêntica (host oficial, identificadores do provedor, modelo
  compatível) que resolve um desafio criado nesta execução — envio sem resposta válida nunca conta;
* modo real: custo máximo de TODAS as chamadas calculado antes; acima de ``max_usd`` ou sem confirmação, nada sai;
* ``simulate=True`` usa o simulador local e rotula tudo SIMULADO; nunca vale como comunicação real;
* chaves só do ambiente; nunca entram em resultado, log ou evidência.

Nova IA: ``register(AI(...))``. Se for compatível com a API da OpenAI, basta um ``ProviderSpec`` com family "openai".
"""

from __future__ import annotations

import json
import os
import re
import secrets
import statistics
import time
from dataclasses import asdict, dataclass, field
from urllib.parse import urlparse

from ..platform.providers import reached_provider, usage_tokens
from ..platform.providers import PROVIDERS, AuthError, Provider, ProviderError, ProviderSpec
from . import core

HARD_MAX_USD = 1.00
MAX_STABILITY = 5


@dataclass(frozen=True)
class AI:
    id: str
    name: str
    vendor: str
    spec: ProviderSpec
    default_model: str             # sugestão; confira o catálogo atual do provedor (MAESTRO_MULTI_<ID>_MODEL)
    key_env: tuple[str, ...]
    id_pattern: str                # formato do id de resposta no provedor
    needs_request_id: bool         # o provedor envia um id de requisição no cabeçalho
    android_app: str               # situação do aplicativo móvel


_APP = "aplicativo sem API local, intents de conversa ou automação oficial; deep links só abrem o app"
REGISTRY: dict[str, AI] = {}


def register(ai: AI) -> None:
    if not re.fullmatch(r"[a-z][a-z0-9-]{1,30}", ai.id):
        raise ValueError("id inválido")
    REGISTRY[ai.id] = ai


for _ai in (
    AI("claude", "Claude", "Anthropic", PROVIDERS["anthropic"], "claude-haiku-4-5", ("ANTHROPIC_API_KEY",),
       r"msg_[A-Za-z0-9]{8,}", True, _APP),
    AI("chatgpt", "ChatGPT", "OpenAI", PROVIDERS["openai"], core.DEFAULT_MODEL, ("MAESTRO_BRIDGE_OPENAI_KEY", "OPENAI_API_KEY"),
       r"chatcmpl-[A-Za-z0-9]{8,}", True, _APP),
    AI("gemini", "Gemini", "Google", PROVIDERS["gemini"], "gemini-2.5-flash", ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
       r"[A-Za-z0-9_-]{8,}", False, _APP),
    AI("grok", "Grok", "xAI", PROVIDERS["xai"], "grok-3-mini", ("XAI_API_KEY",), r"[A-Za-z0-9_-]{8,}", False, _APP),
    AI("deepseek", "DeepSeek", "DeepSeek", PROVIDERS["deepseek"], "deepseek-chat", ("DEEPSEEK_API_KEY",),
       r"[A-Za-z0-9_-]{8,}", False, _APP),
):
    register(_ai)


class MultiError(core.BridgeError):
    """Recusa antes de qualquer envio (mensagem segura)."""


@dataclass
class Target:
    ai: AI
    model: str
    key: str | None
    base_url: str
    simulated: bool

    @property
    def host(self) -> str:
        return urlparse(self.base_url).netloc

    def problems(self) -> list[str]:
        out = []
        if not self.key:
            out.append(f"chave ausente ({' ou '.join(self.ai.key_env)} no ambiente; nunca no chat)")
        if not self.simulated and self.base_url.rstrip("/") != self.ai.spec.base_url:
            out.append("endpoint não oficial")
        return out


def targets(ids: list[str] | None = None, simulator=None) -> list[Target]:
    out = []
    for i in ids or list(REGISTRY):
        if i not in REGISTRY:
            raise MultiError(f"IA desconhecida: {i} (conhecidas: {', '.join(REGISTRY)})")
        ai = REGISTRY[i]
        model = os.environ.get(f"MAESTRO_MULTI_{ai.id.upper().replace('-', '_')}_MODEL") or ai.default_model
        if simulator is not None:
            fam = {"anthropic": "anthropic", "gemini": "gemini"}.get(ai.spec.family, "openai")
            from ..platform.simulator import MODELS
            out.append(Target(ai, MODELS[fam][0], "sim-multi", simulator.base_url(fam), True))
        else:
            key = next((os.environ[k] for k in ai.key_env if os.environ.get(k)), None)
            out.append(Target(ai, model, key, ai.spec.base_url, False))
    return out


def discover(ts: list[Target]) -> list[dict]:
    """Sem rede. O que existe para cada IA e o que falta."""
    return [{"id": t.ai.id, "name": t.ai.name, "vendor": t.ai.vendor, "api": t.ai.spec.base_url,
             "docs": t.ai.spec.docs, "model": t.model, "key_present": bool(t.key), "ready": not t.problems(),
             "problems": t.problems(), "android_app": t.ai.android_app, "simulated": t.simulated} for t in ts]


# -- execução ------------------------------------------------------------------------------------------------------
@dataclass
class Step:
    ai: str
    test: str
    name: str
    ok: bool | None = None
    latency_s: float | None = None
    response_id: str | None = None
    request_id: str | None = None
    detail: str = ""
    # not_executed | confirmed | possibly_billed | simulated — mesma semântica de core.RunResult.cost_state
    cost_state: str = "not_executed"


@dataclass
class Run:
    simulated: bool
    started_at: str
    label: str
    ais: list = field(default_factory=list)
    steps: list = field(default_factory=list)
    calls: int = 0
    cost_ceiling_usd: float | None = None
    error: str | None = None

    def summary(self) -> dict:
        per = {}
        for a in self.ais:
            ss = [s for s in self.steps if s.ai == a]
            done = [s for s in ss if s.ok is not None and s.test != "A"]
            lat = [s.latency_s for s in ss if s.ok and s.test != "A" and s.latency_s is not None]
            per[a] = {"connected": any(s.ok for s in ss if s.test == "A"),
                      "roundtrip": bool(done) and all(s.ok for s in done),
                      "reliability": round(sum(1 for s in done if s.ok) / len(done), 3) if done else None,
                      "latency_median_s": round(statistics.median(lat), 3) if lat else None}
        chain = [s for s in self.steps if s.test == "E"]
        return {"per_ai": per, "operational": [a for a, v in per.items() if v["roundtrip"]],
                "cross_ai_chain": (all(s.ok for s in chain) if chain else None)}

    def as_dict(self) -> dict:
        return asdict(self) | {"summary": self.summary()}


def _authentic(t: Target, reply) -> str | None:
    """Motivo da recusa, ou None se a resposta tem as marcas do provedor."""
    if not reply.response_id or not re.fullmatch(t.ai.id_pattern if not t.simulated else r"[A-Za-z0-9_-]{8,}",
                                                 reply.response_id):
        return "sem id de resposta do provedor"
    if t.ai.needs_request_id and not reply.request_id:
        return "sem id de requisição no cabeçalho"
    served = core._clean_id(reply.model) or ""
    served = served.removeprefix("models/")
    if not (served == t.model or served.startswith(t.model + "-") or served.startswith(t.model + "@")):
        return f"modelo servido incompatível ({served[:60]})"
    return None


def _prices(t: Target, prices: dict) -> tuple[float, float]:
    p = prices.get(t.ai.id)
    if not p or len(p) != 2 or not all(0 < v <= 1000 for v in p):
        raise MultiError(f"{t.ai.id}: informe o preço oficial (USD por 1M tokens) com --price {t.ai.id}=ENTRADA/SAÍDA")
    return p


def _ceiling(ts, prices, calls_per_ai: int, chain: bool, max_tokens: int, retries: int) -> float:
    total = 0.0
    for t in ts:
        pin, pout = _prices(t, prices)
        per = ((len(core.SYSTEM) + 400) // 2 * pin + max_tokens * pout) / 1e6 * (1 + retries)
        total += per * (calls_per_ai + (1 if chain else 0))
    return total * 1.5


def _ask(run: Run, t: Target, prov: Provider, step: Step, ch: core.Challenge, timeout, max_tokens, retries, sleep):
    for attempt in range(1 + retries):
        run.calls += 1
        try:
            reply = prov.chat(t.model, core.SYSTEM, ch.prompt(), max_tokens=max_tokens, timeout=timeout, **core.chat_kwargs(t.model))
        except AuthError as exc:
            step.ok, step.detail = False, f"AuthError: {_safe(str(exc), t)}"
            return None
        except ProviderError as exc:
            step.detail = f"{type(exc).__name__}: {_safe(str(exc), t)}"
            if reached_provider(exc) and step.cost_state != "confirmed":
                step.cost_state = "simulated" if run.simulated else "possibly_billed"
            if not core._transient(exc) or attempt == retries:
                step.ok = False
                return None
            sleep(min(8.0, 1.5 * 2 ** attempt))
            continue
        step.latency_s, step.response_id, step.request_id = round(reply.latency, 3), reply.response_id, reply.request_id
        if run.simulated:
            step.cost_state = "simulated"
        elif usage_tokens(reply.tokens_in) is None or usage_tokens(reply.tokens_out) is None:
            step.cost_state = "possibly_billed"  # respondeu, mas sem uso válido: custo desconhecido, nunca zero
        elif step.cost_state != "possibly_billed":
            step.cost_state = "confirmed"
        why = _authentic(t, reply)
        if why:
            step.ok, step.detail = False, why
            return None
        if not ch.check(reply.text):
            step.ok, step.detail = False, f"não resolveu o desafio: {_safe(reply.text, t)[:80]!r}"
            return None
        step.ok, step.detail = True, "desafio resolvido"
        return reply.text
    return None


def _safe(msg: str, t: Target) -> str:
    out = core._printable(msg)
    return out.replace(t.key, "[chave]") if t.key else out


def run_tests(ts: list[Target], stability: int = 2, chain: bool = True, confirm_paid: bool = False,
              max_usd: float | None = None, prices: dict | None = None, timeout: float = 30.0, max_tokens: int = 32,
              retries: int = 1, sleep=time.sleep) -> Run:
    """A conectividade · B/C pergunta com desafio · D estabilidade · E cadeia entre IAs (transferência de contexto)."""
    stability = max(1, min(int(stability), MAX_STABILITY))
    sim = all(t.simulated for t in ts)
    if any(t.simulated for t in ts) and not sim:
        raise MultiError("não misture IAs simuladas e reais na mesma execução")
    run = Run(sim, core._now(), core._label(sim), [t.ai.id for t in ts])
    ready = [t for t in ts if not t.problems()]
    for t in ts:
        if t.problems():
            run.steps.append(Step(t.ai.id, "A", "configuração", False, detail="; ".join(t.problems())))
    if not ready:
        run.error = "nenhuma IA configurada"
        return run
    if not sim:
        if max_usd is None or not 0 < max_usd <= HARD_MAX_USD:
            raise MultiError(f"teto monetário obrigatório: --max-usd entre 0 e {HARD_MAX_USD:.2f}")
        ceiling = _ceiling(ready, prices or {}, 1 + stability, chain and len(ready) > 1, max_tokens, retries)
        run.cost_ceiling_usd = round(ceiling, 6)
        if ceiling > max_usd:
            raise MultiError(f"custo máximo estimado US$ {ceiling:.6f} excede --max-usd {max_usd}")
        if not confirm_paid:
            raise MultiError("chamadas pagas não confirmadas: repita com --confirm-paid (nada foi enviado)")
    live = []
    for t in ready:  # A — conectividade (listagem de modelos: sem tokens)
        st = Step(t.ai.id, "A", "alcance (listagem de modelos)")
        t0 = time.monotonic()
        try:
            prov = Provider(t.ai.spec, t.key, t.base_url)
            n = len(prov.list_models(timeout=timeout))
            st.ok, st.detail = True, f"{n} modelos listados"
            live.append((t, prov))
        except ProviderError as exc:
            st.ok, st.detail = False, f"{type(exc).__name__}: {_safe(str(exc), t)}"
        st.latency_s = round(time.monotonic() - t0, 3)
        run.steps.append(st)
    ok_ais = []
    for t, prov in live:  # B/C e D
        st = Step(t.ai.id, "B", "pergunta com desafio único (resposta íntegra e calculada)")
        _ask(run, t, prov, st, core.Challenge.new(), timeout, max_tokens, retries, sleep)
        run.steps.append(st)
        for i in range(stability):
            sd = Step(t.ai.id, "D", f"interação consecutiva #{i + 1}")
            _ask(run, t, prov, sd, core.Challenge.new(), timeout, max_tokens, retries, sleep)
            run.steps.append(sd)
        if st.ok:
            ok_ais.append((t, prov))
    if chain and len(ok_ais) > 1:  # E — o resultado de uma IA é a entrada da próxima
        value = 100 + secrets.randbelow(900)
        for t, prov in ok_ais:
            ch = core.Challenge(secrets.token_hex(8), value, 100 + secrets.randbelow(900))
            se = Step(t.ai.id, "E", f"cadeia: recebe {value} da etapa anterior")
            text = _ask(run, t, prov, se, ch, timeout, max_tokens, retries, sleep)
            run.steps.append(se)
            m = re.search(r"BRIDGE-[0-9a-f]{16}-(\d{1,6})", text or "")
            if not m:
                break
            value = int(m.group(1))
    return run


def save(run: Run):
    d = core.home() / "multi"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{run.started_at.replace(':', '').replace('-', '')}-{secrets.token_hex(3)}.json"
    path.write_text(json.dumps(run.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_runs(limit: int = 20) -> list[dict]:
    d = core.home() / "multi"
    out = []
    for p in sorted(d.glob("*.json"), reverse=True)[:limit] if d.exists() else []:
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return out
