"""Cenários demonstrativos da vitrine (CLI ``python -m maestro scenario`` e interface web).

Todos os cenários executam o código REAL do Maestro: ``Coordinator``,
roteadores, ``CircuitBreaker``, ``ExperienceStore`` e ``IsolatedSpecialist``
(processos de sistema operacional de verdade, iniciados com ``spawn``).

O que é *controlado* (e assim rotulado): os especialistas são as fábricas de
``maestro.faults`` — um solucionador exato determinístico e variantes que
falham de propósito (exceção, morte do processo, laço infinito). Nenhum
especialista é um modelo de linguagem. A adulteração da memória no cenário 7
é feita de propósito, num banco temporário, para mostrar que é detectada.

Cada cenário devolve um dicionário JSON com ``steps`` (linha do tempo com
marca de tempo relativa), ``metrics`` e ``workers`` (estado real dos
processos). Os números vêm da execução que acabou de acontecer.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import tempfile
import threading
import time
from typing import Any, Callable

from . import __version__
from .coordinator import Coordinator
from .isolation import IsolatedSpecialist
from .memory import ExperienceStore
from .routing import AdaptiveRouter, RuleBasedRouter
from .types import Task

DOMAINS = ("math", "text", "logic")
FIXED_TASKS = [
    Task("t-arit", "math.arith", "6 * 7 - 2", 40),
    Task("t-ord", "math.sort", [5, -1, 3, 0], [-1, 0, 3, 5]),
    Task("t-inv", "text.reverse", "maestro", "ortseam"),
    Task("t-mai", "text.upper", "orquestra", "ORQUESTRA"),
    Task("t-log", "logic.bool", "(True and (not False))", True),
    Task("t-arit2", "math.arith", "12 + 30", 42),
    Task("t-ord2", "math.sort", [9, 8, 7], [7, 8, 9]),
    Task("t-inv2", "text.reverse", "vitrine", "enirtiv"),
]


class _Timeline:
    def __init__(self) -> None:
        self.t0 = time.perf_counter()
        self.steps: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    def add(self, kind: str, text: str, **data: Any) -> None:
        with self._lock:
            self.steps.append({"t_ms": round((time.perf_counter() - self.t0) * 1000, 1), "kind": kind, "text": text,
                               **({"data": data} if data else {})})


def _worker(factory: str, name: str, **kw: Any) -> IsolatedSpecialist:
    kw.setdefault("timeout", 5.0)
    kw.setdefault("grace", 0.3)
    w = IsolatedSpecialist(f"maestro.faults:{factory}", name=name, **kw)
    w.domains = DOMAINS
    return w


def _public_status(w: IsolatedSpecialist) -> dict[str, Any]:
    """Estado do processo sem caminhos locais nem detalhes do servidor (o PID é útil e inofensivo)."""
    s = w.status()
    keep = ("name", "pid", "alive", "disabled", "calls", "ok", "remote_errors", "timeouts", "crashes",
            "protocol_errors", "starts", "restarts", "kills")
    return {k: s[k] for k in keep} | {"behavior": w.factory.split(":", 1)[1], "timeout_s": w.call_timeout}


def _outcome(o) -> dict[str, Any]:
    return {"task_id": o.task_id, "category": o.category, "specialist": o.specialist, "success": o.success,
            "value": o.value, "attempts": o.attempts, "latency_s": round(o.latency, 4), "error_kind": o.error_kind}


def _decisions(core: Coordinator, task_id: str) -> list[dict[str, Any]]:
    return [{"attempt": d.attempt, "chosen": d.chosen, "router": d.router,
             "scores": {k: round(v, 4) for k, v in d.scores.items()}} for d in core.decisions if d.task_id == task_id]


def _run_task(core: Coordinator, task: Task, tl: _Timeline) -> dict[str, Any]:
    tl.add("task", f"tarefa {task.id} recebida ({task.category}): {task.payload!r}")
    o = core.run(task)
    for d in _decisions(core, task.id):
        tl.add("route", f"tentativa {d['attempt'] + 1}: roteador {d['router']} escolheu {d['chosen']}", scores=d["scores"])
    if o.success:
        tl.add("ok", f"resultado {o.value!r} por {o.specialist} em {o.attempts} tentativa(s), {o.latency * 1000:.1f} ms")
    else:
        tl.add("fail", f"tarefa não resolvida: {o.error_kind}")
    return _outcome(o)


def _finish(name: str, title: str, tl: _Timeline, workers: list[IsolatedSpecialist], core: Coordinator | None,
            metrics: dict[str, Any], results: list[dict[str, Any]], explanation: str) -> dict[str, Any]:
    before = [_public_status(w) for w in workers]
    _close(workers)  # estado relatado é o final: processos encerrados (PID mantido para referência)
    for b, w in zip(before, workers, strict=True):
        b["alive"] = w.status()["alive"]
    out = {
        "ok": True, "scenario": name, "title": title, "version": __version__,
        "nature": "componentes reais do Maestro; especialistas determinísticos com falhas injetadas de propósito",
        "explanation": explanation,
        "steps": tl.steps, "results": results, "metrics": metrics,
        "workers": before,
        "circuits": {} if core is None else {s["name"] if "name" in s else s["id"]: s["circuit"] for s in core.catalog()},
        "events": [] if core is None else [{"type": e.get("type"), "specialist": e.get("specialist")} for e in core.events],
        "elapsed_ms": round((time.perf_counter() - tl.t0) * 1000, 1),
    }
    return out


def _close(workers: list[IsolatedSpecialist]) -> None:
    for w in workers:
        w.close()


# -- cenários ------------------------------------------------------------------

def normal(task: Task | None = None) -> dict[str, Any]:
    tl = _Timeline()
    workers = [_worker("exact", "exato"), _worker("slow_exact", "lento", factory_kwargs={"seconds": 0.2})]
    try:
        tl.add("init", "núcleo iniciado com 2 especialistas em processos isolados",
               pids={w.name: w.status()["pid"] for w in workers})
        core = Coordinator(workers, AdaptiveRouter(seed=0), max_attempts=2)
        warm = [_run_task(core, t, _Timeline()) for t in FIXED_TASKS]  # experiência prévia (registrada nas métricas)
        tl.add("info", f"aquecimento: {len(warm)} tarefas para o roteador adaptativo aprender latências")
        explain = core.router.explain((task or FIXED_TASKS[0]).category, workers)
        tl.add("analysis", "análise da tarefa: utilidade esperada por especialista",
               explain=[{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in explain])
        res = _run_task(core, task or Task("visitante", "math.arith", "6 * 7", 42), tl)
        return _finish("normal", "1 · Execução normal", tl, workers, core,
                       {"counters": core.counters, "warmup_tasks": len(warm)}, [res],
                       "A tarefa é analisada, o roteador adaptativo pondera qualidade, custo e latência aprendidos e "
                       "envia ao especialista com maior utilidade esperada, que roda em outro processo.")
    finally:
        _close(workers)


def concurrent() -> dict[str, Any]:
    tl = _Timeline()
    workers = [_worker("slow_exact", f"lento{i}", factory_kwargs={"seconds": 0.3}) for i in range(4)]
    try:
        tl.add("init", "4 especialistas, cada um em seu processo; cada chamada leva 0,3 s de propósito",
               pids={w.name: w.status()["pid"] for w in workers})
        results: list[dict[str, Any]] = []
        lock = threading.Lock()

        def call(w, t):
            o = Coordinator([w], RuleBasedRouter({}, default=w.name)).run(t)
            with lock:
                results.append(_outcome(o))
            tl.add("ok" if o.success else "fail", f"{w.name} (pid {w.status()['pid']}) resolveu {t.id}: {o.value!r}")

        t0 = time.perf_counter()
        ths = [threading.Thread(target=call, args=(workers[i % 4], FIXED_TASKS[i])) for i in range(4)]
        for th in ths:
            th.start()
        for th in ths:
            th.join(30)
        wall = time.perf_counter() - t0
        serial = sum(r["latency_s"] for r in results)
        tl.add("metric", f"tempo de parede {wall:.2f} s vs soma das latências {serial:.2f} s (paralelismo real)")
        return _finish("concurrent", "2 · Especialistas simultâneos", tl, workers, None,
                       {"wall_s": round(wall, 3), "sum_latency_s": round(serial, 3),
                        "speedup": round(serial / wall, 2) if wall else None,
                        "distinct_pids": len({w.status()["pid"] for w in workers})}, results,
                       "Quatro processos trabalham ao mesmo tempo. Se fossem executados em série, levariam a soma "
                       "das latências; em paralelo levam aproximadamente o tempo de um.")
    finally:
        _close(workers)


def failure() -> dict[str, Any]:
    tl = _Timeline()
    workers = [_worker("raises", "excecao"), _worker("crashes", "derruba"), _worker("exact", "exato")]
    try:
        tl.add("init", "três especialistas: um lança exceção, um mata o próprio processo, um funciona")
        results = []
        for bad in ("excecao", "derruba"):
            core = Coordinator(workers, RuleBasedRouter({"math": bad}, default="exato"), max_attempts=3,
                               breaker_threshold=None)
            results.append(_run_task(core, Task(f"t-{bad}", "math.arith", "2 + 2", 4), tl))
        alive = {w.name: w.status()["alive"] for w in workers}
        tl.add("info", "o núcleo continuou atendendo; estado dos processos após as falhas", alive=alive)
        return _finish("failure", "3 · Falha controlada", tl, workers, None,
                       {"tasks_resolved": sum(r["success"] for r in results), "tasks": len(results)}, results,
                       "A regra fixa força o especialista defeituoso. A exceção remota e a morte do processo são "
                       "classificadas como falhas técnicas e o núcleo repete a tarefa com outro especialista.")
    finally:
        _close(workers)


def timeout() -> dict[str, Any]:
    tl = _Timeline()
    hang = _worker("hang", "travado", timeout=0.5, grace=0.3)
    good = _worker("exact", "exato")
    workers = [hang, good]
    try:
        pid = hang.status()["pid"]
        tl.add("init", f"o especialista 'travado' (pid {pid}) entra em laço infinito; prazo de 0,5 s")
        core = Coordinator(workers, RuleBasedRouter({"math": "travado"}, default="exato"), max_attempts=2,
                           breaker_threshold=None)
        t0 = time.perf_counter()
        res = _run_task(core, Task("t-prazo", "math.arith", "20 + 22", 42), tl)
        took = time.perf_counter() - t0
        tl.add("metric", f"processo travado encerrado; tarefa concluída em {took:.2f} s no total",
               hang_alive=hang.status()["alive"])
        return _finish("timeout", "4 · Timeout efetivo", tl, workers, core,
                       {"configured_timeout_s": 0.5, "grace_s": 0.3, "total_s": round(took, 3),
                        "killed_pid": pid, "killed_process_alive": hang.status()["alive"]}, [res],
                       "O prazo não é só uma espera: o processo que estourou o tempo recebe SIGTERM e, se não sair, "
                       "SIGKILL. A tarefa é então repetida com outro especialista.")
    finally:
        _close(workers)


def circuit() -> dict[str, Any]:
    tl = _Timeline()
    hang = _worker("hang", "travado", timeout=0.3, grace=0.2)
    good = _worker("exact", "exato")
    workers = [hang, good]
    try:
        core = Coordinator(workers, RuleBasedRouter({"math": "travado"}, default="exato"), max_attempts=2,
                           breaker_threshold=2, breaker_reset=1e9)
        tl.add("init", "regra fixa sempre prefere 'travado'; o circuito abre após 2 falhas seguidas")
        results, states = [], []
        for i in range(5):
            results.append(_run_task(core, Task(f"t-c{i}", "math.arith", f"{i} + 1", i + 1), tl))
            st = core.breaker("travado").snapshot()
            states.append(st["state"])
            tl.add("circuit", f"circuito de 'travado': {st['state']} (falhas={st['failures']})")
        return _finish("circuit", "5 · Circuit breaker", tl, workers, core,
                       {"states_after_each_task": states, "hang_calls": hang.status()["calls"],
                        "all_resolved": all(r["success"] for r in results)}, results,
                       "Depois de 2 timeouts o circuito abre e o especialista travado deixa de ser chamado: as "
                       "tarefas seguintes vão direto ao especialista saudável, sem esperar o prazo.")
    finally:
        _close(workers)


def recovery() -> dict[str, Any]:
    tl = _Timeline()
    flaky = _worker("flaky_crash", "instavel", factory_kwargs={"every": 2}, max_restarts=5)
    workers = [flaky]
    clock = {"t": 0.0}
    try:
        core = Coordinator(workers, RuleBasedRouter({}, default="instavel"), max_attempts=1, breaker_threshold=1,
                           breaker_reset=10.0, clock=lambda: clock["t"])
        tl.add("init", "um único especialista cujo processo morre a cada 2 chamadas; circuito abre na 1ª falha "
                       "e tenta de novo após 10 s (relógio do núcleo avançado manualmente nesta demonstração)")
        results, pids = [], []
        for i in range(3):
            results.append(_run_task(core, Task(f"t-r{i}", "math.arith", f"{i} * 2", i * 2), tl))
            pids.append(flaky.status()["pid"])
            st = core.breaker("instavel").snapshot()["state"]
            tl.add("circuit", f"circuito: {st}; processo vivo: {flaky.status()['alive']}")
            if st == "open":
                clock["t"] += 11.0
                tl.add("info", "10 s simulados no relógio do núcleo: circuito passa a meio-aberto (half_open)")
        tl.add("metric", f"PIDs usados ao longo do cenário: {sorted(set(p for p in pids if p))}",
               restarts=flaky.status()["restarts"])
        return _finish("recovery", "6 · Recuperação", tl, workers, core,
                       {"restarts": flaky.status()["restarts"], "pids": pids,
                        "resolved": sum(r["success"] for r in results), "tasks": len(results)}, results,
                       "Após a queda, o processo é reiniciado automaticamente (novo PID) e o circuito, depois do "
                       "intervalo de espera, deixa passar uma tentativa de teste; o sucesso o fecha novamente.")
    finally:
        _close(workers)


def memory() -> dict[str, Any]:
    tl = _Timeline()
    d = tempfile.mkdtemp(prefix="maestro-vitrine-")
    workers = [_worker("exact", "exato")]
    try:
        db, bk = os.path.join(d, "memoria.sqlite3"), os.path.join(d, "copia.sqlite3")
        with ExperienceStore(db, namespace="vitrine") as mem:
            core = Coordinator(workers, AdaptiveRouter(seed=0), memory=mem)
            for t in FIXED_TASKS[:5]:
                core.run(t)
            n = len(mem.episodes())
            tl.add("memory", f"{n} episódios gravados em SQLite (WAL) com cadeia de hash")
            i1 = mem.check_integrity()
            tl.add("ok" if i1["chain"] else "fail", "verificação de integridade", integrity=i1)
            mem.backup(bk)
            tl.add("memory", "cópia de segurança consistente criada (API de backup do SQLite)")
        con = sqlite3.connect(db)
        con.execute("UPDATE episodes SET quality = 0.0 WHERE id = (SELECT MIN(id) + 2 FROM episodes)")
        con.commit()
        con.close()
        tl.add("tamper", "DEMONSTRAÇÃO CONTROLADA: o 3º episódio foi alterado diretamente no banco, por fora do Maestro")
        with ExperienceStore(db, namespace="vitrine") as mem:
            i2 = mem.check_integrity()
        tl.add("fail" if not i2["chain"] else "ok", f"adulteração detectada na linha {i2['first_bad_row']}", integrity=i2)
        shutil.copyfile(bk, db)
        for suffix in ("-wal", "-shm"):
            if os.path.exists(db + suffix):
                os.remove(db + suffix)
        with ExperienceStore(db, namespace="vitrine") as mem:
            i3 = mem.check_integrity()
            n3 = len(mem.episodes())
        tl.add("ok" if i3["chain"] else "fail", "restaurado a partir da cópia: cadeia íntegra novamente", integrity=i3)
        return _finish("memory", "7 · Memória e integridade", tl, workers, None,
                       {"episodes": n, "before": i1, "after_tamper": i2, "after_restore": i3,
                        "episodes_after_restore": n3}, [],
                       "Cada tentativa vira um episódio encadeado por hash. Alterar um registro por fora quebra a "
                       "cadeia, e a verificação aponta a primeira linha inválida.")
    finally:
        _close(workers)
        shutil.rmtree(d, ignore_errors=True)


SCENARIOS: dict[str, tuple[str, Callable[[], dict[str, Any]]]] = {
    "normal": ("Execução normal: análise, roteamento e resultado", normal),
    "concurrent": ("Especialistas simultâneos em processos separados", concurrent),
    "failure": ("Falha controlada: exceção e morte de processo", failure),
    "timeout": ("Timeout efetivo: laço infinito interrompido", timeout),
    "circuit": ("Circuit breaker abrindo após falhas repetidas", circuit),
    "recovery": ("Recuperação: reinício do processo e reabertura do circuito", recovery),
    "memory": ("Memória persistente, adulteração detectada e restauração", memory),
}


def run(name: str) -> dict[str, Any]:
    if name not in SCENARIOS:
        return {"ok": False, "error": "cenário desconhecido"}
    return SCENARIOS[name][1]()
