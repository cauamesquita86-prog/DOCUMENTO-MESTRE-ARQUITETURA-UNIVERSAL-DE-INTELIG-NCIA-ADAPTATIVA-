"""``python -m maestro multi-ai discover|test|report`` — MULTI_AI_BRIDGE.

``test`` real exige ``--max-usd``, ``--price IA=ENTRADA/SAÍDA`` para cada IA e ``--confirm-paid``. ``--simulate`` usa o
simulador local e rotula tudo SIMULADO.
"""

from __future__ import annotations

import argparse
import json

from . import multi


def add_arguments(p: argparse.ArgumentParser) -> None:
    sub = p.add_subparsers(dest="multi_cmd", required=True)
    for name, h in (("discover", "o que existe para cada IA e o que falta (sem rede)"),
                    ("test", "testes A–E em cada IA e cadeia entre IAs (PAGO se real)")):
        sp = sub.add_parser(name, help=h)
        sp.add_argument("--ai", action="append", help=f"IA a incluir (repita; padrão: todas). Conhecidas: {', '.join(multi.REGISTRY)}")
        sp.add_argument("--simulate", action="store_true", help="simulador local: SIMULADO, nunca real")
        sp.add_argument("--json", action="store_true")
    t = sub.choices["test"]
    t.add_argument("--stability", type=int, default=2, help=f"interações consecutivas por IA (1–{multi.MAX_STABILITY})")
    t.add_argument("--no-chain", action="store_true", help="não executa a cadeia entre IAs (teste E)")
    t.add_argument("--max-usd", type=float, help="teto monetário da execução inteira (obrigatório se real)")
    t.add_argument("--price", action="append", default=[], help="preço oficial: IA=ENTRADA/SAÍDA em USD por 1M tokens")
    t.add_argument("--confirm-paid", action="store_true", help="confirma que as chamadas reais podem ser cobradas")
    t.add_argument("--no-save", action="store_true")
    r = sub.add_parser("report", help="resume as execuções gravadas (sem rede)")
    r.add_argument("--limit", type=int, default=10)
    r.add_argument("--json", action="store_true")


def _prices(items: list[str]) -> dict:
    out = {}
    for it in items:
        try:
            k, v = it.split("=", 1)
            pin, pout = (float(x) for x in v.split("/", 1))
        except ValueError:
            raise multi.MultiError(f"--price inválido: {it!r} (use IA=ENTRADA/SAÍDA)") from None
        out[k.strip()] = (pin, pout)
    return out


def run(a: argparse.Namespace) -> int:
    if a.multi_cmd == "report":
        runs = multi.load_runs(max(1, min(a.limit, 200)))
        if a.json:
            print(json.dumps(runs, ensure_ascii=False, indent=2))
            return 0
        if not runs:
            print("Nenhuma execução gravada. Comunicação real entre IAs: NÃO EXECUTADA.")
        for x in runs:
            tag = "SIMULADO" if x.get("simulated") else "REAL"
            s = x.get("summary", {})
            print(f"{x.get('started_at')} {tag:8s} operacionais={s.get('operational')} cadeia={s.get('cross_ai_chain')}")
        return 0
    sim = None
    try:
        if a.simulate:
            from ..platform.simulator import Simulator
            sim = Simulator()
        ts = multi.targets(a.ai, sim)
        if a.multi_cmd == "discover":
            d = multi.discover(ts)
            if a.json:
                print(json.dumps(d, ensure_ascii=False, indent=2))
            else:
                for x in d:
                    print(f"[{'PRONTA' if x['ready'] else 'FALTA '}] {x['name']:9s} ({x['vendor']}) modelo={x['model']} "
                          f"api={x['api'] or '-'}  {'; '.join(x['problems'])}")
                print("Aplicativos Android: " + multi._APP + ". Canal usado: API oficial de cada IA.")
            return 0 if any(x["ready"] for x in d) else 1
        r = multi.run_tests(ts, stability=a.stability, chain=not a.no_chain, confirm_paid=a.confirm_paid,
                            max_usd=a.max_usd, prices=_prices(a.price))
    except multi.MultiError as exc:
        print(f"recusado: {exc}")
        return 2
    finally:
        if sim:
            sim.close()
    saved = None if a.no_save else multi.save(r)
    sm = r.summary()
    if a.json:
        print(json.dumps(r.as_dict() | {"evidence": str(saved) if saved else None}, ensure_ascii=False, indent=2))
    else:
        print(f"MULTI_AI_BRIDGE · {r.label} · chamadas: {r.calls}")
        for s in r.steps:
            mark = "OK " if s.ok else ("--" if s.ok is None else "NÃO")
            lat = f" {s.latency_s:.3f}s" if s.latency_s is not None else ""
            print(f"  [{mark}] {s.ai:9s} {s.test} · {s.name}{lat}  {s.detail}")
        print("  comparação:")
        for k, v in sm["per_ai"].items():
            print(f"    {k:9s} conectada={v['connected']} roundtrip={v['roundtrip']} "
                  f"confiabilidade={v['reliability']} latência mediana={v['latency_median_s']}")
        print(f"  cadeia entre IAs: {sm['cross_ai_chain']}")
        if r.cost_ceiling_usd is not None:
            print(f"  teto de custo: US$ {r.cost_ceiling_usd}")
        if r.error:
            print(f"  erro: {r.error}")
        print(f"  operacionais: {sm['operational'] or 'nenhuma'}{' — SIMULADO, não é comunicação real' if r.simulated else ''}")
        if saved:
            print(f"  evidência: {saved}")
    return 0 if sm["operational"] else 1
