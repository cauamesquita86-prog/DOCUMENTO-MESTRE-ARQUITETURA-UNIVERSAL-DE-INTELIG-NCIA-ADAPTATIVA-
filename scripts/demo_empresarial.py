#!/usr/bin/env python3
"""Demonstração empresarial narrada, reproduzível e SEM credenciais (provedores SIMULADOS, rotulados).

    python scripts/demo_empresarial.py            # ~10 s; imprime os 10 atos da apresentação
    python scripts/demo_empresarial.py --pausa    # espera Enter entre os atos (para apresentar ao vivo)

Cada ato executa o código real da plataforma (orquestrador, roteador, orçamento, cofre, workflows) contra o
simulador local. As RESPOSTAS são sintéticas: o que se demonstra é o comportamento do software, não a qualidade de IA.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from maestro.platform.services import Maestro  # noqa: E402
from maestro.platform.simulator import Simulator  # noqa: E402

PAUSE = False


def ato(n: int, titulo: str, fala: str) -> None:
    print(f"\n{'=' * 78}\nATO {n} — {titulo}\n{'=' * 78}\n{fala}\n")
    if PAUSE:
        input("[Enter para executar] ")


def main() -> int:
    global PAUSE
    for st in (sys.stdout, sys.stderr):
        if hasattr(st, "reconfigure"):
            st.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--pausa", action="store_true")
    PAUSE = ap.parse_args().pausa
    os.environ.pop("MAESTRO_MASTER_KEY", None)
    print("DEMONSTRAÇÃO COM PROVEDORES SIMULADOS — nenhuma IA real é chamada; respostas marcadas [SIMULADO].")
    sim, d = Simulator(), tempfile.mkdtemp(prefix="maestro-demo-")
    try:
        m = Maestro(d)
        uid = m.store.create_user("demo@example.invalid", "senha-forte-123")

        ato(1, "O problema", "Equipes usam várias IAs em abas separadas: copiam e colam, não comparam com método, não sabem\n"
            "quanto cada tarefa custou e ficam reféns de um provedor.")
        ato(2, "A proposta", "MAESTRO: software local. Cada empresa conecta as PRÓPRIAS chaves (BYOK) e coordena vários modelos.")
        c = {}
        for prov, key in (("openai", "sim-key-demo-0001"), ("anthropic", "sim-key-demo-0002"), ("gemini", "sim-key-demo-0003")):
            c[prov] = m.connect(uid, prov, f"{prov}-demo", key, sim.base_url(prov), trusted_base=True)["id"]
            print(f"  conectado: {prov:9s} (SIMULADOR) — chave guardada cifrada; a tela mostra só os 4 últimos caracteres")
        for p, mo, pi, po in (("openai", "sim-gpt-a", 2.5, 10), ("openai", "sim-gpt-b", 0.15, 0.6),
                              ("anthropic", "sim-claude-a", 3, 15), ("gemini", "sim-gemini-a", 0.1, 0.4)):
            m.set_price(uid, p, mo, pi, po)
        print("  preços por 1M tokens cadastrados para a demo: FICTÍCIOS")

        T = [{"credential_id": c["openai"], "model": "sim-gpt-a"}, {"credential_id": c["openai"], "model": "sim-gpt-b"},
             {"credential_id": c["anthropic"], "model": "sim-claude-a"}]
        q = "Quanto é 17 * 23 + 4? Explique em uma frase."
        ato(3, "Integração multimodelo", "Uma tarefa, três modelos de dois provedores, ao mesmo tempo.")
        ato(4, "Execução paralela", f"Tarefa: {q}")
        r = m.run(uid, {"mode": "parallel", "prompt": q, "targets": T})
        for s in r["steps"]:
            print(f"  {s['label']:32s} {s['latency_s']:.2f}s  {s['text']}")
        ato(5, "Comparação de resultados", "Sem IA: similaridade de texto e números que só um modelo deu.")
        print(f"  veredito: {r['comparison']['verdict']}")
        for p in r["comparison"]["pairs"]:
            if p["numbers_only_in_a"] or p["numbers_only_in_b"]:
                print(f"  {p['a']} × {p['b']}: só em A {p['numbers_only_in_a']} · só em B {p['numbers_only_in_b']}")
        ato(6, "Consolidação", "Um modelo sintetiza as respostas e é instruído a PRESERVAR divergências.")
        r2 = m.run(uid, {"mode": "consolidate", "prompt": q, "targets": T, "consolidator": T[2]})
        print("  " + r2["consolidated"]["text"])
        ato(7, "Roteamento explicável", "O roteador ordena modelos pela estratégia escolhida e diz de onde veio cada dado.")
        for strat in ("cheapest", "quality"):
            top = m.route(uid, {"strategy": strat, "ucb": 0.2 if strat == "quality" else 0})["ranking"][0]
            print(f"  estratégia {strat:9s} → {top['credential']}/{top['model']}  ({'; '.join(f'{k}: {v}' for k, v in top['sources'].items())})")
        ato(8, "Gestão de custos", "Custo = tokens informados × preço do SEU contrato. Limites recusam ANTES de gastar.")
        u = m.usage(uid)
        print(f"  gasto calculado nesta demo: US$ {u['spent_24h_usd']}")
        m.set_budget(uid, 0.000001, None, None, True)
        try:
            m.run(uid, {"mode": "parallel", "prompt": q, "targets": T})
        except Exception as exc:  # noqa: BLE001
            print(f"  limite por execução de US$ 0,000001 → RECUSADA antes de chamar: {exc}")
        m.set_budget(uid, None, None, None, True)
        ato(9, "Segurança local", "Servidor só em 127.0.0.1; cofre cifrado; nada de telemetria.")
        raw = m.store.q("SELECT secret FROM credentials LIMIT 1")[0]["secret"]
        print(f"  como a chave fica no disco (início): {str(raw)[:40]}…  (não aparece 'sim-key-demo')")
        print(f"  pasta de dados desta demo: {d}")
        ato(10, "Workflows retomáveis", "Rascunho → revisão → aprovação humana. O estado sobrevive a reiniciar o programa.")
        wf = m.save_workflow(uid, "demo", {"max_steps": 8, "steps": [
            {"id": "rascunho", "type": "model", "target": "auto", "role": "redator", "prompt": "Responda: {input}"},
            {"id": "revisao", "type": "model", "target": "auto", "role": "revisor", "prompt": "Revise: {steps.rascunho}"},
            {"id": "humano", "type": "approval", "message": "Entregar?"}, {"id": "fim", "type": "end"}]})
        run = m.start_workflow(uid, wf["id"], "Quanto é 6 * 7?", {"confirm_unknown_cost": True})
        print(f"  execução #{run['id']}: {run['status']}")
        m.store.close()
        m2 = Maestro(d)  # "reinicia o programa"
        print(f"  após reabrir: {m2.wf_run(uid, run['id'])['status']}")
        print(f"  aprovado pelo humano → {m2.decide_workflow(uid, run['id'], 'approve')['status']}")
        print("\nFIM. Resultados com provedores REAIS são apresentados SEPARADAMENTE (benchmarks/results/REAL_*.md),"
              "\nquando existirem. Esta demonstração não é evidência de qualidade de IA.")
        time.sleep(0)
    finally:
        sim.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
