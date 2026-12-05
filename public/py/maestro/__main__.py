"""Linha de comando do Maestro.

    python -m maestro demo      # demonstração real: especialistas isolados, falhas reais, decisões do roteador
    python -m maestro doctor    # diagnóstico do ambiente
    python -m maestro scenario all   # os 7 cenários demonstrativos (normal, concurrent, failure, ...)
    python -m maestro platform  # plataforma multimodelo (BYOK) em http://127.0.0.1:8100/
    python -m maestro serve     # vitrine interativa em http://127.0.0.1:8000/
    python -m maestro bench ... # benchmark (mesmo que maestro-bench)

Nenhum comando usa rede, credenciais ou serviços pagos.
"""

from __future__ import annotations

import argparse
import os
import platform
import sqlite3
import sys
import tempfile
import time

from . import __version__


def _print(text: str = "") -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        enc = sys.stdout.encoding or "ascii"
        print(text.encode(enc, errors="replace").decode(enc))


def doctor() -> int:
    """Verifica o ambiente. Saída 0 = tudo necessário presente."""
    ok = True
    checks = []

    def check(name, fn):
        nonlocal ok
        try:
            detail = fn()
            checks.append(("OK", name, detail))
        except Exception as exc:
            ok = False
            checks.append(("FALHA", name, f"{type(exc).__name__}: {exc}"))

    check("versão do Maestro", lambda: __version__)
    check("Python >= 3.10", lambda: (platform.python_version() if sys.version_info >= (3, 10)
                                     else (_ for _ in ()).throw(RuntimeError(platform.python_version()))))
    check("sistema", lambda: f"{platform.system()} {platform.release()} ({platform.machine()})")
    check("SQLite", lambda: sqlite3.sqlite_version)

    def mem():
        from .memory import ExperienceStore
        with tempfile.TemporaryDirectory() as d:
            with ExperienceStore(os.path.join(d, "doctor.sqlite3")) as m:
                from .memory import Episode
                m.record(Episode("t", "c", "s", 0, True, 1.0, 1.0, 0.1, None, {}))
                i = m.check_integrity()
                if not (i["sqlite"] and i["chain"]):  # if explícito: assert some sob python -O
                    raise RuntimeError(f"integridade falhou: {i}")
        return "gravação, WAL e cadeia de hash funcionando"
    check("memória persistente", mem)

    def iso():
        from .isolation import IsolatedSpecialist
        from .types import Task
        t0 = time.perf_counter()
        with IsolatedSpecialist("maestro.faults:exact", timeout=10) as w:
            v = w.solve(Task("t", "math.arith", "2 + 2", 4)).value
            if v != 4:
                raise RuntimeError(f"processo isolado respondeu {v!r}, esperado 4")
        return f"processo isolado (spawn) iniciado e encerrado em {time.perf_counter() - t0:.2f}s"
    check("isolamento por processo", iso)

    def limits():
        try:
            import resource  # noqa: F401
            return "disponíveis (RLIMIT_AS/RLIMIT_CPU)"
        except ImportError:
            return "indisponíveis nesta plataforma (Windows): memory_limit_mb/cpu_seconds são ignorados"
    check("limites de recursos", limits)

    def plat():
        try:
            import cryptography
        except ImportError:
            return 'não instalada (opcional): pip install -e ".[platform]" para usar python -m maestro platform'
        return f"disponível (cryptography {cryptography.__version__})"
    check("plataforma multimodelo", plat)
    check("variáveis de segredo presentes", lambda: {k: bool(os.environ.get(k)) for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY")})

    for status, name, detail in checks:
        _print(f"[{status:5s}] {name}: {detail}")
    _print("\nAmbiente pronto." if ok else "\nHá falhas acima.")
    return 0 if ok else 1


def demo(tasks: int = 40, seed: int = 0, show: int = 15) -> int:
    """Demonstração com componentes REAIS e falhas REAIS (não simuladas):

    * ``exato``  — solucionador determinístico em processo isolado;
    * ``lento``  — também correto, porém 0,2 s mais lento (custo de latência);
    * ``travado`` — entra em laço infinito; o timeout mata o processo de verdade;
    * ``instável`` — o processo morre a cada 3 chamadas; é reiniciado automaticamente.

    O roteador adaptativo aprende quais usar; o circuit breaker isola o travado.
    """
    import random

    from .coordinator import Coordinator
    from .isolation import IsolatedSpecialist
    from .memory import ExperienceStore
    from .routing import AdaptiveRouter
    from .tasks import make_task

    _print(f"Maestro {__version__} — demonstração (sem rede, sem credenciais)\n")
    _print("Iniciando 4 especialistas em processos isolados...")
    workers = [
        IsolatedSpecialist("maestro.faults:exact", name="exato", timeout=5),
        IsolatedSpecialist("maestro.faults:slow_exact", name="lento", factory_kwargs={"seconds": 0.2}, timeout=5),
        IsolatedSpecialist("maestro.faults:hang", name="travado", timeout=0.5, grace=0.3),
        IsolatedSpecialist("maestro.faults:flaky_crash", name="instavel", factory_kwargs={"every": 3}, timeout=5),
    ]
    for w in workers:
        w.domains = ("math", "text", "logic")
    try:
        rng = random.Random(seed)
        cats = ["math.arith", "math.sort", "text.reverse", "text.upper", "logic.bool"]
        with ExperienceStore(":memory:", namespace="demo") as mem:
            core = Coordinator(workers, AdaptiveRouter(seed=seed), memory=mem, max_attempts=3,
                               breaker_threshold=2, breaker_reset=1e9)
            _print(f"\n{'#':>3} {'categoria':13s} {'escolhido':9s} {'tent.':>5} {'ok':>3} {'lat.(s)':>7}  falha")
            t0 = time.perf_counter()
            outs = []
            for i in range(tasks):
                o = core.run(make_task(rng.choice(cats), rng, f"demo-{i}"))
                outs.append(o)
                if i < show or i == tasks - 1:
                    _print(f"{i:>3} {o.category:13s} {str(o.specialist):9s} {o.attempts:>5} {('sim' if o.success else 'não'):>3}"
                           f" {o.latency:>7.3f}  {o.error_kind or ''}")
                elif i == show:
                    _print("  ...")
            elapsed = time.perf_counter() - t0
            _print(f"\n{tasks} tarefas em {elapsed:.1f}s · acurácia {sum(o.success for o in outs) / tasks:.2f}")
            _print("\nEstado dos especialistas:")
            for w in workers:
                s = w.status()
                _print(f"  {w.name:9s} chamadas={s['calls']:>3} ok={s['ok']:>3} timeouts={s['timeouts']} "
                       f"quedas={s['crashes']} reinícios={s['restarts']} circuito={core.breaker(w.name).state}")
            _print("\nO que o roteador aprendeu (math.arith):")
            for row in core.router.explain("math.arith", workers):
                _print(f"  {row['specialist']:9s} qualidade≈{row['mean_quality']:.2f} ±{row['uncertainty']:.2f} "
                       f"latência≈{row['est_latency']:.3f}s utilidade≈{row['expected_utility']:.3f}")
            _print(f"\nEventos registrados: {[e['type'] for e in core.events]}")
            _print(f"Memória: {len(mem.episodes())} tentativas registradas; integridade = {mem.check_integrity()}")
    finally:
        for w in workers:
            w.close()
    return 0


def scenario(names: list[str], as_json: bool = False) -> int:
    import json

    from . import showcase
    if names == ["all"]:
        names = list(showcase.SCENARIOS)
    bad = [n for n in names if n not in showcase.SCENARIOS]
    if bad:
        _print(f"cenário desconhecido: {', '.join(bad)}; opções: all, {', '.join(showcase.SCENARIOS)}")
        return 2
    ok = True
    for n in names:
        r = showcase.run(n)
        ok = ok and r["ok"]
        if as_json:
            _print(json.dumps(r, ensure_ascii=False, default=str))
            continue
        _print(f"\n=== {r['title']} ({r['elapsed_ms']:.0f} ms) ===")
        _print(f"natureza: {r['nature']}")
        for st in r["steps"]:
            _print(f"  {st['t_ms']:>8.1f} ms  [{st['kind']:8s}] {st['text']}")
        _print(f"  métricas: {json.dumps(r['metrics'], ensure_ascii=False, default=str)}")
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m maestro", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="demonstração real com especialistas isolados")
    d.add_argument("--tasks", type=int, default=40)
    d.add_argument("--seed", type=int, default=0)
    sub.add_parser("doctor", help="diagnóstico do ambiente")
    sc = sub.add_parser("scenario", help="cenários demonstrativos reais (all ou nomes)")
    sc.add_argument("names", nargs="+")
    sc.add_argument("--json", action="store_true")
    from .server import add_arguments
    sv = sub.add_parser("serve", help="vitrine web interativa (local por padrão)")
    add_arguments(sv)
    pl = sub.add_parser("platform", help="plataforma multimodelo (BYOK; requer o extra [platform])")
    from .platform.cli import add_arguments as platform_args
    platform_args(pl)
    pa = sub.add_parser("platform-admin", help="administração local da plataforma: senha, backup, restauração, verificação")
    from .platform.cli import add_admin_arguments
    add_admin_arguments(pa)
    ab = sub.add_parser("ai-bridge", help="ponte verificável com a API oficial da OpenAI (sem chamada paga por padrão)")
    from .bridge.cli import add_arguments as bridge_args
    bridge_args(ab)
    ma = sub.add_parser("multi-ai", help="MULTI_AI_BRIDGE: conecta, testa e compara várias IAs pelas APIs oficiais")
    from .bridge.multi_cli import add_arguments as multi_args
    multi_args(ma)
    dv = sub.add_parser("discovery", help="motor de descoberta: arquivos locais .json/.csv (sem rede, sem custo)")
    from .discovery.cli import add_arguments as disc_args
    disc_args(dv)
    b = sub.add_parser("bench", help="benchmark (argumentos de maestro-bench)", add_help=False)
    b.add_argument("rest", nargs=argparse.REMAINDER)
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["bench"]:
        # argparse.REMAINDER não captura argumentos que começam com "-" logo após o subcomando
        # ("bench --seeds 3" falhava com "unrecognized arguments"): o restante vai direto para maestro-bench
        from .benchmark import main as bench_main
        return bench_main(args[1:])
    a = ap.parse_args(args)
    if a.cmd == "demo":
        if not 1 <= a.tasks <= 10000:
            ap.error("--tasks deve estar entre 1 e 10000")
        return demo(a.tasks, a.seed)
    if a.cmd == "discovery":
        from .discovery.cli import run as disc_run
        return disc_run(a)
    if a.cmd == "multi-ai":
        from .bridge.multi_cli import run as multi_run
        return multi_run(a)
    if a.cmd == "ai-bridge":
        from .bridge.cli import run as bridge_run
        return bridge_run(a)
    if a.cmd == "doctor":
        return doctor()
    if a.cmd == "scenario":
        return scenario(a.names, a.json)
    if a.cmd == "platform-admin":
        from .platform.cli import admin
        return admin(a)
    if a.cmd == "platform":
        try:
            from .platform.app import main as platform_main
        except ImportError as exc:
            _print(f"{exc}")
            return 2
        return platform_main(a)
    if a.cmd == "serve":
        from .server import serve
        return serve(a.host, a.port, a.trust_proxy, a.secure_cookie, tuple(a.allowed_host))
    from .benchmark import main as bench_main
    return bench_main(a.rest)


if __name__ == "__main__":
    sys.exit(main())
