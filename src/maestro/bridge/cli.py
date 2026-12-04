"""``python -m maestro ai-bridge status|connect-test|roundtrip-test|reconnect|diagnostics|report``.

Nenhum subcomando faz chamada paga por padrão. ``roundtrip-test`` real exige ``--max-usd``, ``--price-in``/``--price-out`` E ``--confirm-paid``;
``--simulate`` usa o simulador local (127.0.0.1) e rotula tudo como SIMULADO.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict

from . import battery, core


def add_arguments(p: argparse.ArgumentParser) -> None:
    sub = p.add_subparsers(dest="bridge_cmd", required=True)

    def common(sp, net=True):
        sp.add_argument("--model", help=f"modelo (padrão {core.DEFAULT_MODEL} ou MAESTRO_BRIDGE_MODEL)")
        sp.add_argument("--json", action="store_true", help="saída em JSON")
        if net:
            sp.add_argument("--timeout", type=float, help=f"segundos (1–{core.HARD_MAX_TIMEOUT:.0f})")
            sp.add_argument("--simulate", action="store_true", help="usa o simulador local: SIMULADO, nunca real")
            sp.add_argument("--no-save", action="store_true", help="não grava evidência em ~/.maestro/bridge/runs")

    common(sub.add_parser("status", help="estado da configuração (sem rede)"), net=False)
    ct = sub.add_parser("connect-test", help="valida configuração; com --network lista modelos (gratuito)")
    common(ct)
    ct.add_argument("--network", action="store_true", help="faz GET /models no endpoint (sem custo de tokens)")
    ct.add_argument("--battery", action="store_true", help="bateria completa A–E (PAGA se real: exige --max-usd, preços e --confirm-paid)")
    ct.add_argument("--stability", type=int, default=3, help=f"interações consecutivas do teste D (1–{battery.MAX_STABILITY})")
    ct.add_argument("--max-usd", type=float, help="teto monetário da bateria real inteira")
    ct.add_argument("--confirm-paid", action="store_true", help="confirma que as chamadas reais podem ser cobradas")
    ct.add_argument("--price-in", type=float, help="USD por 1M tokens de entrada (oficial)")
    ct.add_argument("--price-out", type=float, help="USD por 1M tokens de saída (oficial)")
    rc = sub.add_parser("reconnect", help="tenta restabelecer a conexão (GET /models, gratuito)")
    common(rc)
    rc.add_argument("--attempts", type=int, default=3, help="tentativas (1–5)")
    dg = sub.add_parser("diagnostics", help="diagnóstico completo (sem rede; --network faz GET /models gratuito)")
    common(dg)
    dg.add_argument("--network", action="store_true", help="inclui teste de conectividade gratuito")
    rt = sub.add_parser("roundtrip-test", help="desafio único via /chat/completions (PAGO se real)")
    common(rt)
    rt.add_argument("--max-usd", type=float, help=f"teto monetário OBRIGATÓRIO para teste real (≤ {core.HARD_MAX_USD:.2f})")
    rt.add_argument("--confirm-paid", action="store_true", help="confirma que a chamada real pode ser cobrada")
    rt.add_argument("--max-tokens", type=int, help=f"tokens de saída (1–{core.HARD_MAX_TOKENS})")
    rt.add_argument("--retries", type=int, help=f"novas tentativas só em erro transitório (0–{core.HARD_MAX_RETRIES})")
    rt.add_argument("--price-in", type=float, help="USD por 1M tokens de entrada, conferido na página oficial (OBRIGATÓRIO em teste real)")
    rt.add_argument("--price-out", type=float, help="USD por 1M tokens de saída, conferido na página oficial (OBRIGATÓRIO em teste real)")
    rp = sub.add_parser("report", help="resume as evidências gravadas (sem rede)")
    rp.add_argument("--limit", type=int, default=20)
    rp.add_argument("--json", action="store_true")


def _print_result(r: core.RunResult, as_json: bool, saved) -> None:
    if as_json:
        print(json.dumps(asdict(r) | {"reached": r.reached(), "evidence": str(saved) if saved else None},
                         ensure_ascii=False, indent=2))
        return
    print(f"AI_EXTERNAL_BRIDGE · {r.kind} · {r.label}")
    print(f"  endpoint: {r.endpoint_host}   modelo: {r.model}")
    for s in core.STATES:
        v = r.states.get(s)
        mark = "OK " if v else ("--" if v is None else "NÃO")
        print(f"  [{mark}] {s}{' (SIMULADO)' if v and r.simulated and s != 'CONFIGURADO' else ''}")
    for k in ("challenge_nonce", "response_id", "request_id", "served_model", "tokens_in", "tokens_out",
              "cost_ceiling_usd", "cost_estimate_usd", "attempts", "latency_s", "reply_excerpt"):
        v = getattr(r, k)
        if v not in (None, 0, ""):
            print(f"  {k}: {v}")
    if r.error:
        print(f"  erro: {r.error}")
    print(f"  estado alcançado: {r.reached()}{' — SIMULADO, não é comunicação real' if r.simulated else ''}")
    if saved:
        print(f"  evidência: {saved}")


def run(a: argparse.Namespace) -> int:
    if a.bridge_cmd == "report":
        runs = core.load_runs(max(1, min(a.limit, 500)))
        if a.json:
            print(json.dumps(runs, ensure_ascii=False, indent=2))
            return 0
        if not runs:
            print("Nenhuma evidência gravada. Comunicação real: NÃO EXECUTADA.")
            return 0
        real_ok = [x for x in runs if not x.get("simulated") and x.get("reached") == "ROUNDTRIP VALIDADO"]
        for x in runs:
            tag = "SIMULADO" if x.get("simulated") else "REAL"
            print(f"{x.get('started_at')}  {x.get('kind'):15s} {tag:8s} {x.get('reached'):20s} "
                  f"resp={x.get('response_id') or '-'} req={x.get('request_id') or '-'}")
        print(f"Roundtrips REAIS validados: {len(real_ok)}" + ("" if real_ok else " — comunicação real NÃO VALIDADA"))
        return 0
    over = {"model": a.model, "timeout": getattr(a, "timeout", None)}
    if a.bridge_cmd == "roundtrip-test" or getattr(a, "battery", False):
        over |= {"max_usd": a.max_usd, "max_tokens": getattr(a, "max_tokens", None),
                 "retries": getattr(a, "retries", None),
                 "price_in": a.price_in, "price_out": a.price_out}
    cfg = core.Config.from_env(**over)
    sim = None
    if getattr(a, "simulate", False):
        from ..platform.simulator import MODELS, Simulator
        sim = Simulator()
        cfg.simulated, cfg.base_url, cfg.api_key = True, sim.base_url("openai"), "sim-bridge"
        if a.model is None:
            cfg.model = MODELS["openai"][0]
        if cfg.max_usd is None:
            cfg.max_usd = 0.0
    try:
        if a.bridge_cmd == "status":
            r = core.status(cfg)
        elif a.bridge_cmd == "connect-test" and a.battery:
            return _battery(cfg, a)
        elif a.bridge_cmd == "connect-test":
            r = core.connect_test(cfg, network=a.network)
        elif a.bridge_cmd == "reconnect":
            r = battery.reconnect(cfg, a.attempts)
        elif a.bridge_cmd == "diagnostics":
            d = battery.diagnostics(cfg, network=a.network)
            print(json.dumps(d, ensure_ascii=False, indent=2))
            return 0 if d["configuration_ok"] else 1
        else:
            r = core.roundtrip_test(cfg, confirm_paid=a.confirm_paid)
    except core.BridgeError as exc:
        print(f"recusado: {exc}")
        return 2
    finally:
        if sim:
            sim.close()
    saved = None if a.bridge_cmd == "status" or getattr(a, "no_save", False) else core.save(r)
    _print_result(r, a.json, saved)
    target = {"status": "CONFIGURADO", "connect-test": "CONECTADO" if getattr(a, "network", False) else "CONFIGURADO",
              "roundtrip-test": "ROUNDTRIP VALIDADO", "reconnect": "CONECTADO"}[a.bridge_cmd]
    return 0 if r.states.get(target) else 1


def _battery(cfg: core.Config, a: argparse.Namespace) -> int:
    b = battery.run_battery(cfg, stability=a.stability, confirm_paid=a.confirm_paid)
    saved = None if a.no_save else battery.save(b)
    sm = b.summary()
    if a.json:
        print(json.dumps(b.as_dict() | {"evidence": str(saved) if saved else None}, ensure_ascii=False, indent=2))
    else:
        print(f"AI_EXTERNAL_BRIDGE · bateria A–E · {b.label}")
        print(f"  endpoint: {b.endpoint_host}   modelo: {b.model}   chamadas: {b.calls}   reconexões: {b.reconnections}")
        for s in b.steps:
            mark = "OK " if s.ok else ("--" if s.ok is None else "NÃO")
            lat = f" {s.latency_s:.3f}s" if s.latency_s is not None else ""
            print(f"  [{mark}] {s.test} · {s.name}{lat}  {s.detail}")
        print(f"  testes: {sm['tests']}  confiabilidade: {sm['reliability']}  latência mediana: {sm['latency_median_s']}")
        if b.cost_ceiling_usd is not None:
            print(f"  custo: teto US$ {b.cost_ceiling_usd}  estimado US$ {b.cost_estimate_usd}")
        if b.error:
            print(f"  erro: {b.error}")
        verdict = "OPERACIONAL" if sm["operational"] else "NÃO OPERACIONAL"
        print(f"  integração: {verdict}{' — SIMULADO, não é comunicação real' if b.simulated else ''}")
        if saved:
            print(f"  evidência: {saved}")
    return 0 if sm["operational"] else 1
