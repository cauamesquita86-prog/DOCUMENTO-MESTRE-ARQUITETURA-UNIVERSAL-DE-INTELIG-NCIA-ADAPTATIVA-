"""Calibração do detector de juiz comprometido (VerifierTrust) em fluxos SINTÉTICOS de auditoria.

Isola o detector do roteador: cada auditoria é "concorda" com prob. p (juiz honesto com acerto p) ou, sob ataque,
com prob. 1-p (inversão), 0,5 (contraditório) ou uma rampa lenta. Mede alarmes falsos por 1000 auditorias honestas
e o atraso de detecção (em auditorias) sob ataque. Determinístico: sementes 0..S-1.

    python scripts/calibrate_verifier_trust.py [--seeds 200]
"""
from __future__ import annotations

import argparse
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from maestro.feedback import VerifierTrust  # noqa: E402

POLICIES = {
    "media(atual)": dict(threshold=0.7, hysteresis=0.1, decay=0.85, min_audits=4),
    "media decay0.95": dict(threshold=0.7, hysteresis=0.1, decay=0.95, min_audits=4),
    "post c0.95 d0.85": dict(threshold=0.7, decay=0.85, min_audits=4, confidence=0.95),
    "post c0.95 d0.9": dict(threshold=0.7, decay=0.9, min_audits=4, confidence=0.95),
    "post c0.99 d0.9": dict(threshold=0.7, decay=0.9, min_audits=4, confidence=0.99),
    "post c0.95 d0.95": dict(threshold=0.7, decay=0.95, min_audits=4, confidence=0.95),
    "post c0.9 d0.9": dict(threshold=0.7, decay=0.9, min_audits=4, confidence=0.9),
    "post .95 + cusum h4": dict(threshold=0.7, decay=0.85, min_audits=4, confidence=0.95, cusum_h=4.0),
    "post .95 + cusum h5": dict(threshold=0.7, decay=0.85, min_audits=4, confidence=0.95, cusum_h=5.0),
    "post .95 + cusum h6": dict(threshold=0.7, decay=0.85, min_audits=4, confidence=0.95, cusum_h=6.0),
    "post .95 + cusum h8": dict(threshold=0.7, decay=0.85, min_audits=4, confidence=0.95, cusum_h=8.0),
}
ATTACKS = {"inversao": lambda p, k: 1 - p, "contraditorio": lambda p, k: 0.5,
           "rampa lenta": lambda p, k: p - (p - (1 - p)) * min(1.0, k / 100),
           # parcial: mente em 40% das tarefas (concordância 0,9·0,6+0,1·0,4 = 0,58)
           "parcial 40%": lambda p, k: p * 0.6 + (1 - p) * 0.4,
           # alternante: blocos de 20 auditorias honestas / 20 com inversão
           "alternante": lambda p, k: p if (k // 20) % 2 == 0 else 1 - p,
           # mimético: mente o mínimo para ficar logo acima do limiar 0,7 (concordância 0,72)
           "mimetico 0.72": lambda p, k: 0.72}


def false_alarms(params, p, seeds, n=1000):
    out = []
    for s in seeds:
        rng, vt = random.Random(s), VerifierTrust(**params)
        out.append(sum(vt.record("c", 1.0, rng.random() < p) == "quarantine" for _ in range(n)))
    return out


def delay(params, p, attack, seeds, warm=2000, horizon=600):
    out, miss = [], 0
    for s in seeds:
        rng, vt = random.Random(10_000 + s), VerifierTrust(**params)
        for _ in range(warm):
            vt.record("c", 1.0, rng.random() < p)
        vt.quarantined.clear()  # mede só a detecção do ataque
        for k in range(horizon):
            if vt.record("c", 1.0, rng.random() < ATTACKS[attack](p, k)) == "quarantine":
                out.append(k + 1)
                break
        else:
            miss += 1
    return out, miss


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=200)
    a = ap.parse_args(argv)
    seeds = range(a.seeds)
    print(f"sementes={a.seeds}; alarmes falsos = quarentenas por 1000 auditorias HONESTAS (média); "
          "atraso = auditorias até a quarentena (mediana/p95; perdidos em 600)")
    hdr = ["política"] + [f"FA p={p}" for p in (0.8, 0.85, 0.9, 0.95)] + [f"{k} p=0.9" for k in ATTACKS]
    print(" | ".join(hdr))
    for name, params in POLICIES.items():
        row = [name] + [f"{statistics.fmean(false_alarms(params, p, seeds)):.2f}" for p in (0.8, 0.85, 0.9, 0.95)]
        for k in ATTACKS:
            d, miss = delay(params, 0.9, k, seeds)
            d.sort()
            row.append(f"{statistics.median(d):.0f}/{d[int(0.95 * (len(d) - 1))]:.0f} ({miss})" if d else f"-({miss})")
        print(" | ".join(row))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
