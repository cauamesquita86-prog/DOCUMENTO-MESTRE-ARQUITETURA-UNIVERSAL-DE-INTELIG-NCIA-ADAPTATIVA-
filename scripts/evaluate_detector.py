#!/usr/bin/env python3
"""Avaliação reproduzível do detector de mudança (Page-Hinkley) — P4.

Sementes de VALIDAÇÃO (1000..1199), disjuntas das sementes 0..9 do benchmark.
Para cada cenário: alarmes falsos por 1000 observações (antes da mudança, ou
em toda a sequência se não houver mudança), recall (mudança detectada) e
atraso (observações após o ponto de mudança até o 1º alarme).

    python scripts/evaluate_detector.py              # tabela comparativa
    python scripts/evaluate_detector.py --out benchmarks/results/DETECTOR.md
"""
from __future__ import annotations

import argparse
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from maestro.routing import PageHinkley  # noqa: E402

SCENARIOS = {
    "estável p=0,97": ("stable", 0.97), "estável p=0,95": ("stable", 0.95), "estável p=0,80": ("stable", 0.80),
    "estável p=0,60": ("stable", 0.60), "picos isolados (3 falhas)": ("spikes", 0.95),
    "dados ausentes (20% NaN)": ("missing", 0.95), "queda abrupta 0,95→0,30": ("abrupt", (0.95, 0.30)),
    "queda pequena 0,95→0,75": ("abrupt", (0.95, 0.75)), "queda ruidosa 0,80→0,40": ("abrupt", (0.80, 0.40)),
    "degradação gradual 0,95→0,30": ("gradual", (0.95, 0.30)), "melhora 0,40→0,90": ("abrupt", (0.40, 0.90)),
}
N, CP = 1200, 600


def stream(kind, arg, rng):
    if kind == "stable":
        return [float(rng.random() < arg) for _ in range(N)], None
    if kind == "spikes":
        xs = [float(rng.random() < arg) for _ in range(N)]
        for k in range(50, N, 150):
            xs[k:k + 3] = [0.0] * 3
        return xs, None
    if kind == "missing":
        return [float("nan") if rng.random() < 0.2 else float(rng.random() < arg) for _ in range(N)], None
    a, b = arg
    if kind == "abrupt":
        return [float(rng.random() < (a if i < CP else b)) for i in range(N)], CP
    if kind == "gradual":
        return [float(rng.random() < (a if i < CP else max(b, a - (i - CP) * (a - b) / 300))) for i in range(N)], CP
    raise ValueError(kind)


def evaluate(scale: bool, seeds=range(1000, 1200)) -> dict:
    out = {}
    for name, (kind, arg) in SCENARIOS.items():
        fa = obs = 0
        delays = []
        for s in seeds:
            xs, cp = stream(kind, arg, random.Random(s))
            d = PageHinkley(scale_by_variance=scale)
            first = None
            for i, x in enumerate(xs):
                alarm = d.update(x)
                if alarm and (cp is None or i < cp):
                    fa += 1
                if alarm and cp is not None and i >= cp and first is None:
                    first = i - cp
            obs += N if cp is None else CP
            if first is not None:
                delays.append(first)
        out[name] = {"fa_per_1000": 1000 * fa / obs, "changed": kind in ("abrupt", "gradual"),
                     "recall": len(delays) / len(seeds),
                     "delay_median": statistics.median(delays) if delays else None,
                     "delay_p90": sorted(delays)[int(0.9 * len(delays)) - 1] if delays else None}
    return out


def table(old: dict, new: dict) -> str:
    lines = ["| cenário | antes: alarmes falsos/1000 | antes: recall / atraso mediano (p90) | agora: alarmes falsos/1000 | agora: recall / atraso mediano (p90) |",
             "|---|---|---|---|---|"]
    for k in SCENARIOS:
        o, n = old[k], new[k]
        f = lambda r: f"{r['recall']:.3f} / {r['delay_median']} ({r['delay_p90']})" if r["changed"] else "—"
        lines.append(f"| {k} | {o['fa_per_1000']:.2f} | {f(o)} | {n['fa_per_1000']:.2f} | {f(n)} |")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    md = ("# Avaliação do detector de mudança\n\nGerado por `python scripts/evaluate_detector.py` "
          "(200 sequências de 1200 observações por cenário; sementes de validação 1000–1199; δ=0,05, λ=4, "
          "min_samples=10, warmup=20).\n\n*Antes* = Page-Hinkley com limiar fixo (v0.2.0). *Agora* = δ e λ "
          "escalados pela variância da linha de base do especialista (padrão atual).\n\n"
          + table(evaluate(False), evaluate(True)) + "\n")
    if a.out:
        a.out.write_text(md, encoding="utf-8")
    try:
        print(md)
    except UnicodeEncodeError:
        print(md.encode(sys.stdout.encoding or "ascii", "replace").decode(sys.stdout.encoding or "ascii"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
