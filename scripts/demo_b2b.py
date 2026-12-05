"""Demonstração B2B reproduzível (dados SINTÉTICOS, especialistas e juízes SIMULADOS, custo zero, sem rede).

Duas empresas fictícias ("Empresa A" — backoffice financeiro; "Empresa B" — atendimento) usam o Maestro isoladas:
cada uma tem seu banco de evidências, seu namespace, sua política e suas métricas. O fluxo de cada empresa:

1. tarefas entram numa FILA durável (``maestro.workqueue``) e são processadas por workers (processos separados
   ficam em ``tests/test_workqueue.py``; aqui, para a demonstração ser rápida e determinística, um worker local);
2. o Maestro ESCOLHE o especialista por tarefa (decisão registrada com os escores que a justificaram);
3. no meio da execução: um especialista piora (deriva), um provedor fica fora do ar e o juiz automático passa a
   mentir numa área — o Maestro ADAPTA, abre circuito e põe o juiz em QUARENTENA (auditoria por amostragem);
4. EVIDÊNCIAS: cadeia de hash verificável por empresa; métricas no formato Prometheus;
5. RESULTADO MEDIDO contra regras fixas (o que uma integração manual "melhor especialista por área" faria).

    python scripts/demo_b2b.py [--seeds 5] [--out docs/demo_b2b_resultado.json]
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from maestro import benchmark as B  # noqa: E402
from maestro.memory import ExperienceStore  # noqa: E402
from maestro.observability import Metrics, store_gauges  # noqa: E402
from maestro.workqueue import WorkQueue, run_worker  # noqa: E402

TENANTS = {
    # empresa: (cenário do benchmark que modela o problema, descrição de negócio)
    "empresa_a_backoffice": ("combined_failures", "conciliação e cálculo (math), regras (logic) e textos (text) com "
                                                  "deriva, queda de provedor e juiz comprometido"),
    "empresa_b_atendimento": ("adversarial_feedback", "respostas a clientes; o avaliador automático passa a mentir "
                                                      "sobre textos a partir do passo 300"),
}


def run_tenant(name: str, scenario_name: str, seed: int, workdir: str) -> dict:
    sc = B.SCENARIOS[scenario_name]
    db = os.path.join(workdir, f"{name}.db")
    store = ExperienceStore(db, namespace=name, max_episodes=5000)
    metrics = Metrics()
    roster = B.default_roster(seed, sc.failure_rate)
    env = B.Environment(sc, roster)
    step = {"t": 0}
    coord = B.build_coordinator(sc, "adaptive_audit", seed, roster, clock=lambda: float(step["t"]), memory=store)
    coord.metrics = metrics
    q = WorkQueue(os.path.join(workdir, f"{name}-fila.db"))
    tasks = {t.id: t for t in B.task_stream(sc, seed)}
    for i, t in enumerate(tasks.values()):
        q.enqueue({"id": t.id, "t": i}, key=f"{name}:{t.id}")
    outcomes = []

    def handle(p):
        step["t"] = p["t"]
        env.step(p["t"])
        o = coord.run(tasks[p["id"]])
        outcomes.append(o)
        return {"ok": o.success, "especialista": o.specialist}

    run_worker(q, f"{name}-worker", handle, idle_exit=0.0)
    baseline = B.run_once(sc, "rule_based", seed)["overall"]
    mine = B.summarize(outcomes, B.COST_WEIGHT, B.LATENCY_WEIGHT)
    store_gauges(metrics, store)
    ev = [e for e in coord.events if e.get("type") in ("verifier_quarantine", "regime_change", "circuit_open")]
    first = {}
    for e in ev:
        first.setdefault(e["type"], e.get("t", e.get("update")))
    d = coord.decisions[-1] if coord.decisions else None
    res = {
        "empresa": name, "seed": seed, "tarefas": len(outcomes), "fila": q.stats() | {"workers": None},
        "utilidade_maestro": mine["utility"], "utilidade_regras_fixas": baseline["utility"],
        "acerto_maestro": mine["accuracy"], "acerto_regras_fixas": baseline["accuracy"],
        "eventos": {k: sum(1 for e in ev if e["type"] == k) for k in ("regime_change", "circuit_open",
                                                                         "verifier_quarantine")},
        "primeira_ocorrencia": first,
        "evidencia_cadeia_integra": store.verify_chain() == (True, None),
        "exemplo_decisao": None if d is None else {"categoria": d.category, "escolhido": d.chosen,
                                                    "escores": {k: round(v, 3) for k, v in list(d.scores.items())[:4]}},
        "latencia_tarefa": metrics.quantiles("maestro_task_seconds"),
        "linhas_prometheus": len(metrics.prometheus().splitlines()),
    }
    q.close()
    store.close()
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    out = {"aviso": "dados sintéticos; especialistas e juízes simulados; nenhum provedor real; custo zero",
           "empresas": {}}
    for name, (sc, desc) in TENANTS.items():
        runs = []
        for seed in range(a.seeds):
            with tempfile.TemporaryDirectory() as wd:
                runs.append(run_tenant(name, sc, seed, wd))
        gain = [r["utilidade_maestro"] - r["utilidade_regras_fixas"] for r in runs]
        out["empresas"][name] = {
            "problema": desc, "cenario": sc, "sementes": a.seeds,
            "utilidade_media_maestro": round(statistics.fmean(r["utilidade_maestro"] for r in runs), 4),
            "utilidade_media_regras_fixas": round(statistics.fmean(r["utilidade_regras_fixas"] for r in runs), 4),
            "ganho_medio": round(statistics.fmean(gain), 4), "ganho_min": round(min(gain), 4),
            "sementes_com_ganho": sum(g > 0 for g in gain),
            "quarentenas_do_juiz": [r["eventos"]["verifier_quarantine"] for r in runs],
            "cadeia_de_evidencias_integra": all(r["evidencia_cadeia_integra"] for r in runs),
            "fila_concluida": all(r["fila"]["done"] == r["tarefas"] for r in runs),
            "exemplo": runs[0],
        }
    text = json.dumps(out, ensure_ascii=False, indent=1, default=str)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
