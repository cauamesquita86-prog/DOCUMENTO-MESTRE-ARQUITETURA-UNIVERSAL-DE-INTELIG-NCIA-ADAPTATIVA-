"""Bateria A–E, ``reconnect`` e ``diagnostics`` do AI_EXTERNAL_BRIDGE.

Tudo reaproveita ``core`` (configuração, preço, trava, cliente oficial). Regras:

* Uma etapa só passa com comunicação comprovada: resposta autêntica (host oficial, ``chatcmpl-…``, ``x-request-id``,
  modelo compatível) que resolve um desafio criado NESTA execução. Envio sem resposta válida não conta.
* Modo real: o custo máximo de TODAS as chamadas da bateria é calculado antes; acima de ``--max-usd`` ou sem
  ``--confirm-paid`` nada é enviado. Uma única trava/cooldown cobre a bateria inteira.
* ``--simulate`` usa o simulador local e rotula tudo SIMULADO; nunca é contado como comunicação real.
* O celular: o aplicativo da IA externa (ChatGPT) não expõe API local, intents de conversa nem automação oficial.
  Automatizar a tela (ADB/acessibilidade) seria frágil e contrário aos termos do serviço; o canal oficial e
  automatizável é a API (ver docs/AI_EXTERNAL_BRIDGE.md, seção "Celular").
"""

from __future__ import annotations

import os
import re
import secrets
import shutil
import statistics
import time
from dataclasses import asdict, dataclass, field

from ..platform.providers import AuthError, ProviderError
from . import core

MAX_STABILITY = 10


@dataclass
class Step:
    test: str
    name: str
    ok: bool | None = None  # None = não executado
    latency_s: float | None = None
    response_id: str | None = None
    request_id: str | None = None
    detail: str = ""


@dataclass
class Battery:
    simulated: bool
    model: str
    endpoint_host: str
    started_at: str
    label: str
    steps: list = field(default_factory=list)
    calls: int = 0
    reconnections: int = 0
    cost_ceiling_usd: float | None = None
    cost_estimate_usd: float = 0.0
    error: str | None = None

    def summary(self) -> dict:
        by: dict[str, list] = {}
        for s in self.steps:
            by.setdefault(s.test, []).append(s.ok)
        tests = {t: (None if any(v is None for v in vs) else all(vs)) for t, vs in sorted(by.items())}
        lat = [s.latency_s for s in self.steps if s.latency_s is not None and s.ok]
        done = [s for s in self.steps if s.ok is not None and s.test in "BCDE"]
        return {"tests": tests,
                "operational": bool(tests) and all(v is True for v in tests.values()) and set(tests) == set("ABCDE"),
                "reliability": round(sum(1 for s in done if s.ok) / len(done), 3) if done else None,
                "latency_median_s": round(statistics.median(lat), 3) if lat else None,
                "latency_max_s": max(lat) if lat else None}

    def as_dict(self) -> dict:
        return asdict(self) | {"summary": self.summary()}


def _calls_needed(stability: int) -> int:
    return 1 + stability + 2  # B/C + D + E (duas etapas)


def _guard_paid(cfg: core.Config, calls: int, confirm_paid: bool) -> float:
    """Mesmas regras do roundtrip real, mas com o teto somando todas as chamadas. Recusa antes de enviar."""
    if cfg.max_usd is None:
        raise core.BridgeError("limite monetário obrigatório: informe --max-usd")
    if not 0 < cfg.max_usd <= core.HARD_MAX_USD:
        raise core.BridgeError(f"--max-usd deve estar entre 0 e {core.HARD_MAX_USD:.2f}")
    if cfg.price_in is None or cfg.price_out is None:
        raise core.BridgeError("teste real exige --price-in e --price-out (USD por 1M tokens) conferidos na página oficial")
    ref = core.PRICES.get(cfg.model)
    if ref and (cfg.price_in < ref[0] or cfg.price_out < ref[1]):
        raise core.BridgeError(f"preço informado abaixo do oficial de {core.PRICES_CHECKED_AT} para {cfg.model}")
    ceiling = core.cost_ceiling(cfg, core.Challenge.new()) * calls * 1.5  # folga: prompts da etapa E são maiores
    if ceiling > cfg.max_usd:
        raise core.BridgeError(f"custo máximo estimado da bateria US$ {ceiling:.6f} excede --max-usd {cfg.max_usd}")
    if not confirm_paid:
        raise core.BridgeError("chamadas pagas não confirmadas: repita com --confirm-paid (nada foi enviado)")
    return ceiling


def _authentic(cfg: core.Config, reply) -> bool:
    served = core._clean_id(reply.model)
    ok = (bool(reply.response_id and core._RESPONSE_ID.fullmatch(reply.response_id)) and bool(reply.request_id)
          and served is not None and (served == cfg.model or served.startswith(cfg.model + "-")))
    return ok and (cfg.simulated or core._host(cfg) == core.OFFICIAL_HOST)


def _ask(b: Battery, cfg: core.Config, prov, step: Step, ch: core.Challenge, sleep) -> str | None:
    """Uma pergunta com o desafio ``ch``. Repete só erro transitório. Devolve o texto se autêntico e correto."""
    for attempt in range(1 + cfg.retries):
        b.calls += 1
        try:
            reply = prov.chat(cfg.model, core.SYSTEM, ch.prompt(), max_tokens=cfg.max_tokens, timeout=cfg.timeout,
                              **core.chat_kwargs(cfg.model))
        except AuthError as exc:
            step.ok, step.detail = False, f"AuthError: {core._safe(str(exc), cfg)}"
            return None
        except ProviderError as exc:
            step.detail = f"{type(exc).__name__}: {core._safe(str(exc), cfg)}"
            if not core._transient(exc) or attempt == cfg.retries:
                step.ok = False
                return None
            sleep(min(8.0, 1.5 * 2 ** attempt))
            continue
        step.latency_s, step.response_id, step.request_id = round(reply.latency, 3), reply.response_id, reply.request_id
        if reply.tokens_in is not None and reply.tokens_out is not None:
            try:
                pin, pout = core.price(cfg)
                b.cost_estimate_usd = round(b.cost_estimate_usd + (reply.tokens_in * pin + reply.tokens_out * pout) / 1e6, 8)
            except core.BridgeError:
                pass
        if not _authentic(cfg, reply):
            step.ok, step.detail = False, "resposta sem identificadores esperados (response_id/x-request-id/modelo)"
            return None
        if not ch.check(reply.text):
            step.ok, step.detail = False, f"não resolveu o desafio: {core._safe(reply.text, cfg)[:80]!r}"
            return None
        step.ok, step.detail = True, "desafio resolvido"
        return reply.text
    return None


def run_battery(cfg: core.Config, stability: int = 3, confirm_paid: bool = False, probes: int = 3,
                sleep=time.sleep) -> Battery:
    stability = max(1, min(int(stability), MAX_STABILITY))
    b = Battery(cfg.simulated, cfg.model, core._host(cfg), core._now(), core._label(cfg.simulated))
    errs = core.check_config(cfg)
    if errs:
        b.error = "; ".join(errs)
        return b
    if not cfg.simulated:
        b.cost_ceiling_usd = round(_guard_paid(cfg, _calls_needed(stability), confirm_paid), 6)
    # A — conectividade (GET /models: sem tokens). Mede latência e interrupções.
    for i in range(max(1, min(probes, 5))):
        st = Step("A", f"alcance #{i + 1}")
        r = core.connect_test(cfg, network=True)
        st.ok, st.latency_s, st.detail = bool(r.states.get("CONECTADO")), r.latency_s, r.error or r.reply_excerpt or ""
        b.steps.append(st)
    if not all(s.ok for s in b.steps):
        b.error = "sem conectividade: testes B–E não executados"
        for t, n in (("B", "pergunta e resposta"), ("C", "execução"), ("D", "estabilidade"), ("E", "tarefa conjunta")):
            b.steps.append(Step(t, n, None, detail="não executado (A falhou)"))
        return b
    with core._Lock(0 if cfg.simulated else core.COOLDOWN_S) as lock:
        if not cfg.simulated:
            lock.mark_paid()
        prov = core._provider(cfg)
        # B+C — comunicação e execução: a IA externa precisa CALCULAR a resposta de um desafio novo.
        st = Step("B", "pergunta com desafio único e resposta íntegra")
        _ask(b, cfg, prov, st, core.Challenge.new(), sleep)
        b.steps.append(st)
        b.steps.append(Step("C", "processou a solicitação (soma correta)", st.ok, st.latency_s, st.response_id,
                            st.request_id, st.detail))
        # D — estabilidade: interações consecutivas; na metade, a sessão é descartada e reaberta (reconexão).
        for i in range(stability):
            if i == stability // 2:
                prov = core._provider(cfg)
                b.reconnections += 1
            sd = Step("D", f"interação consecutiva #{i + 1}" + (" (após reconexão)" if i == stability // 2 else ""))
            _ask(b, cfg, prov, sd, core.Challenge.new(), sleep)
            b.steps.append(sd)
        # E — tarefa conjunta: a saída da IA externa (etapa 1) volta como entrada da etapa 2 (transferência de contexto).
        e1 = Step("E", "etapa 1: IA externa produz um valor")
        ch1 = core.Challenge.new()
        t1 = _ask(b, cfg, prov, e1, ch1, sleep)
        b.steps.append(e1)
        e2 = Step("E", "etapa 2: o valor produzido volta como contexto")
        m = re.search(r"BRIDGE-[0-9a-f]{16}-(\d{1,6})", t1 or "")
        if m:
            ch2 = core.Challenge(core.Challenge.new().nonce, int(m.group(1)), 100 + secrets.randbelow(900))
            _ask(b, cfg, prov, e2, ch2, sleep)
        else:
            e2.ok, e2.detail = False, "etapa 1 não devolveu valor utilizável"
        b.steps.append(e2)
    return b


def save(b: Battery):
    """Grava a evidência da bateria (sem chave: a configuração nunca entra no registro)."""
    import json
    d = core.home() / "batteries"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{b.started_at.replace(':', '').replace('-', '')}-{os.urandom(3).hex()}.json"
    path.write_text(json.dumps(b.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def reconnect(cfg: core.Config, attempts: int = 3, sleep=time.sleep) -> core.RunResult:
    """Tenta restabelecer a conexão (GET /models, gratuito) com espera crescente. Não faz chamada paga."""
    attempts = max(1, min(int(attempts), 5))
    r = core.connect_test(cfg, network=True)
    n = 1
    while not r.states.get("CONECTADO") and r.states.get("CONFIGURADO") and n < attempts:
        sleep(min(8.0, 1.5 * 2 ** (n - 1)))
        r = core.connect_test(cfg, network=True)
        n += 1
    r.kind, r.attempts = "reconnect", n
    return r


def diagnostics(cfg: core.Config, network: bool = False) -> dict:
    """Levantamento completo e honesto. Nunca mostra o valor da chave."""
    st = core.status(cfg)
    d = {"simulated": cfg.simulated, "model": cfg.model, "endpoint_host": core._host(cfg),
         "configuration_ok": bool(st.states.get("CONFIGURADO")), "configuration_errors": st.error,
         "api_key_present": bool(cfg.api_key), "official_endpoint": cfg.simulated or core._host(cfg) == core.OFFICIAL_HOST,
         "model_status": core.MODEL_STATUS.get(cfg.model, "desconhecido na tabela local"),
         "official_prices": core.PRICES.get(cfg.model), "prices_checked_at": core.PRICES_CHECKED_AT,
         "https_proxy_configured": bool(os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")),
         "mechanisms": {
             "api_oficial": "disponível — canal usado pela ponte (https://api.openai.com/v1)",
             "sdk": "não necessário — o cliente HTTP existente (platform/providers.py) fala a API oficial",
             "app_android_api_local": "inexistente — o app ChatGPT não expõe API local nem intents de conversa",
             "deep_links": "só abrem o app; não enviam pergunta nem devolvem resposta (não automatizável)",
             "adb_acessibilidade": ("adb encontrado" if shutil.which("adb") else "adb ausente neste ambiente")
                                   + " — automação de tela não usada: frágil e contrária aos termos do serviço",
         },
         "connectivity": None}
    if network:
        r = core.connect_test(cfg, network=True)
        d["connectivity"] = {"connected": bool(r.states.get("CONECTADO")), "latency_s": r.latency_s, "error": r.error}
    runs = core.load_runs(200)
    d["evidence"] = {"runs": len(runs),
                     "real_roundtrips_validated": sum(1 for x in runs if not x.get("simulated")
                                                      and x.get("reached") == "ROUNDTRIP VALIDADO")}
    return d
