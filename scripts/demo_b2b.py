"""Demonstração B2B reproduzível — 10 empresas FICTÍCIAS, dados SINTÉTICOS, especialistas e juízes SIMULADOS.

Custo zero, sem rede, sem provedores reais. Cada empresa é isolada (banco de evidências, namespace, fila e métricas
próprios) e representa uma condição operacional diferente — inclusive condições em que o Maestro NÃO tem vantagem
(volume baixo, ambiente estável). Nada é escolhido a posteriori: as 10 empresas e as sementes são fixas.

Fluxo por empresa e semente:
1. tarefas entram numa FILA durável (``maestro.workqueue``) e um worker as processa;
2. o Maestro (estratégia ``adaptive_audit``) escolhe o especialista por tarefa;
3. condições específicas: queda de provedor, falhas técnicas, juiz mentiroso, feedback ausente, deriva gradual,
   falha de worker (reentrega pela fila), interrupção com REINÍCIO (fila e memória reabertas do disco), orçamento;
4. comparação com baselines no MESMO cenário e semente: ``rule_based`` (melhor especialista fixo por área —
   o que uma integração manual faria), ``single_model`` (um modelo só) e ``adaptive`` (adaptativo sem auditoria
   do juiz); ``oracle`` dá o teto teórico.

    python scripts/demo_b2b.py [--seeds 5] [--out docs/maturidade/demo_b2b_resultado.json]
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import statistics
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from maestro import benchmark as B  # noqa: E402
from maestro.memory import ExperienceStore  # noqa: E402
from maestro.observability import Metrics, store_gauges  # noqa: E402
from maestro.workqueue import WorkQueue, run_worker  # noqa: E402

BASELINES = ("rule_based", "single_model", "adaptive", "oracle")


def _sc(name, **kw):
    return dataclasses.replace(B.SCENARIOS[name], **kw) if kw else B.SCENARIOS[name]


# empresa: (cenário, descrição de negócio, opções de execução)
TENANTS = {
    "01_alto_volume": (_sc("stationary", n_tasks=2400), "atendimento com alto volume e ambiente estável", {}),
    "02_baixo_volume": (_sc("stationary", n_tasks=60), "escritório pequeno: 60 tarefas (pouco para aprender)", {}),
    "03_provedor_indisponivel": (_sc("outage"), "o especialista de cálculo fica fora do ar entre 300 e 450", {}),
    "04_especialistas_inconsistentes": (_sc("faults"), "10% das chamadas falham tecnicamente", {}),
    "05_tentativa_de_manipulacao": (_sc("adversarial_feedback"), "o juiz automático passa a mentir sobre textos", {}),
    "06_dados_insuficientes": (_sc("missing_feedback"), "o juiz se abstém em 60% das respostas", {}),
    "07_mudanca_de_comportamento": (_sc("drift_gradual"), "o especialista de texto piora aos poucos", {}),
    "08_falhas_de_worker": (_sc("faults"), "5% das tarefas derrubam o worker na 1ª tentativa (reentrega pela fila)",
                            {"worker_crash": 0.05}),
    "09_interrupcao_e_recuperacao": (_sc("recovery"), "o processo para na metade e é reiniciado do disco",
                                     {"restart_at": 0.5}),
    "10_orcamento_limitado": (_sc("budget"), "orçamento total de 0,75 por tarefa", {}),
}


class WorkerCrash(RuntimeError):
    pass


def run_maestro(name: str, sc, seed: int, workdir: str, opts: dict) -> dict:
    db, qdb = os.path.join(workdir, f"{name}.db"), os.path.join(workdir, f"{name}-fila.db")
    roster = B.default_roster(seed, sc.failure_rate)
    env = B.Environment(sc, roster)
    step = {"t": 0}
    metrics = Metrics()
    tasks = {t.id: t for t in B.task_stream(sc, seed)}
    order = list(tasks)
    crashed: set[str] = set()
    outcomes: list = []
    restarts = 0

    def open_all():
        store = ExperienceStore(db, namespace=name, max_episodes=5000)
        coord = B.build_coordinator(sc, "adaptive_audit", seed, roster, clock=lambda: float(step["t"]), memory=store)
        replayed = store.replay_into(coord.router)
        coord.metrics = metrics
        return store, coord, WorkQueue(qdb, max_attempts=3), replayed

    store, coord, q, _ = open_all()
    for i, tid in enumerate(order):
        q.enqueue({"id": tid, "t": i}, key=f"{name}:{tid}")
    stop_after = int(len(order) * opts["restart_at"]) if opts.get("restart_at") else None
    rng = __import__("random").Random(f"crash|{name}|{seed}")
    crash_ids = {tid for tid in order if rng.random() < opts.get("worker_crash", 0.0)}

    def handle(p):
        if p["id"] in crash_ids and p["id"] not in crashed:
            crashed.add(p["id"])
            raise WorkerCrash("worker caiu no meio da tarefa")  # a fila reentrega
        step["t"] = p["t"]
        env.step(p["t"])
        o = coord.run(tasks[p["id"]])
        outcomes.append(o)
        return {"ok": o.success, "especialista": o.specialist}

    t0 = time.perf_counter()
    replayed = 0
    if stop_after:
        run_worker(q, f"{name}-w1", handle, idle_exit=0.0, max_tasks=stop_after)
        q.close()
        store.close()  # "queda": tudo que importa está no disco
        restarts = 1
        store, coord, q, replayed = open_all()  # novo processo: memória reaquece o roteador; fila retoma
    run_worker(q, f"{name}-w2", handle, idle_exit=0.0)
    wall = time.perf_counter() - t0
    st = q.stats()
    mine = B.summarize(outcomes, B.COST_WEIGHT, B.LATENCY_WEIGHT)
    store_gauges(metrics, store)
    res = {
        "tarefas": len(order), "concluidas_na_fila": st["done"], "dead_letter": st["dead"],
        "taxa_conclusao": round(st["done"] / len(order), 4), "reentregas": len(crashed), "reinicios": restarts,
        "episodios_reaproveitados_no_reinicio": replayed,
        "throughput_tarefas_s": round(len(outcomes) / wall, 1) if wall > 0 else None,
        "utilidade": mine["utility"], "acerto": mine["accuracy"], "custo_por_tarefa": mine["cost_per_task"],
        "latencia_media_s": mine["mean_latency"], "taxa_erro": mine["error_rate"], "nao_atendidas": mine["unserved_rate"],
        "quarentenas_do_juiz": sum(1 for e in coord.events if e.get("type") == "verifier_quarantine"),
        "cadeia_integra": store.verify_chain() == (True, None),
    }
    q.close()
    store.close()
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--out", default=None)
    ap.add_argument("--only", default=None, help="prefixo de empresa (ex.: 05)")
    a = ap.parse_args(argv)
    out = {"aviso": "empresas fictícias; dados sintéticos; especialistas e juízes simulados; nenhum provedor real; "
                    "custo zero", "sementes": a.seeds, "baselines": BASELINES, "empresas": {}}
    for name, (sc, desc, opts) in TENANTS.items():
        if a.only and not name.startswith(a.only):
            continue
        runs, base, no_restart = [], {b: [] for b in BASELINES}, []
        for seed in range(a.seeds):
            with tempfile.TemporaryDirectory() as wd:
                runs.append(run_maestro(name, sc, seed, wd, opts))
            if opts.get("restart_at"):  # mesmo cenário SEM interrupção: custo real do reinício
                with tempfile.TemporaryDirectory() as wd:
                    no_restart.append(run_maestro(name, sc, seed, wd, {})["utilidade"])
            for b in BASELINES:
                base[b].append(B.run_once(sc, b, seed)["overall"])
        mu = [r["utilidade"] for r in runs]
        rb = [x["utility"] for x in base["rule_based"]]
        gain = [m - r for m, r in zip(mu, rb)]
        attack = sc.learn_from in ("verifier_adversarial", "verifier_contradictory", "verifier_intermittent")
        q = [r["quarentenas_do_juiz"] for r in runs]
        entry = {
            "problema": desc, "cenario": sc.name, "tarefas": sc.n_tasks,
            "maestro": {k: round(statistics.fmean(r[k] for r in runs), 4) for k in
                        ("utilidade", "acerto", "custo_por_tarefa", "latencia_media_s", "taxa_erro", "nao_atendidas",
                         "taxa_conclusao", "throughput_tarefas_s")},
            "baselines_utilidade": {b: round(statistics.fmean(x["utility"] for x in base[b]), 4) for b in BASELINES},
            "baselines_acerto": {b: round(statistics.fmean(x["accuracy"] for x in base[b]), 4) for b in BASELINES},
            "ganho_vs_regras_fixas": {"media": round(statistics.fmean(gain), 4), "min": round(min(gain), 4),
                                      "max": round(max(gain), 4), "sementes_com_ganho": sum(g > 0 for g in gain)},
            "fracao_do_teto_oracle": round(statistics.fmean(mu) / statistics.fmean(x["utility"] for x in base["oracle"]), 4),
            "recuperacao": {"reentregas": sum(r["reentregas"] for r in runs), "dead_letter": sum(r["dead_letter"] for r in runs),
                            "reinicios": sum(r["reinicios"] for r in runs),
                            "episodios_reaproveitados": [r["episodios_reaproveitados_no_reinicio"] for r in runs]},
            "juiz": {"ataque_no_cenario": attack, "quarentenas_por_semente": q,
                     "falsos_negativos_sementes": sum(1 for x in q if x == 0) if attack else None,
                     "falsos_positivos_sementes": None if attack or not sc.learn_from.startswith("verifier")
                     else sum(1 for x in q if x > 0)},
            "cadeia_de_evidencias_integra": all(r["cadeia_integra"] for r in runs),
        }
        if no_restart:
            entry["recuperacao"]["utilidade_sem_reinicio"] = round(statistics.fmean(no_restart), 4)
            entry["recuperacao"]["perda_por_reinicio"] = round(statistics.fmean(no_restart) - statistics.fmean(mu), 4)
        entry["veredito"] = ("Maestro melhor que regras fixas em todas as sementes" if entry["ganho_vs_regras_fixas"]["sementes_com_ganho"] == a.seeds
                             else "Maestro NÃO supera regras fixas de forma consistente" if entry["ganho_vs_regras_fixas"]["media"] <= 0
                             else "vantagem média, mas não em todas as sementes")
        out["empresas"][name] = entry
        print(name, json.dumps({k: entry[k] for k in ("veredito", "ganho_vs_regras_fixas", "maestro")}, ensure_ascii=False))
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=1, default=str)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
