"""``python -m maestro ai-bridge status|connect-test|roundtrip-test|report``.

Nenhum subcomando faz chamada paga por padrão. ``roundtrip-test`` real exige ``--max-usd``, ``--price-in``/``--price-out`` E ``--confirm-paid``;
``--simulate`` usa o simulador local (127.0.0.1) e rotula tudo como SIMULADO.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict

from . import core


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
    if a.bridge_cmd == "roundtrip-test":
        over |= {"max_usd": a.max_usd, "max_tokens": a.max_tokens, "retries": a.retries,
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
        elif a.bridge_cmd == "connect-test":
            r = core.connect_test(cfg, network=a.network)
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
              "roundtrip-test": "ROUNDTRIP VALIDADO"}[a.bridge_cmd]
    return 0 if r.states.get(target) else 1
