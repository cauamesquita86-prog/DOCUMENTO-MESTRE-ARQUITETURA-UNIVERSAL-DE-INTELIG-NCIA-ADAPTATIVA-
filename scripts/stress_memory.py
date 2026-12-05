"""Estresse da memória de experiência: sem limite × com ``max_episodes``.

Grava N episódios (sintéticos) em SQLite em arquivo e mede, a cada marco: RSS do processo, tamanho do arquivo
(+WAL), vazão e latência p50/p99 de ``record``. Uso:

    python scripts/stress_memory.py --n 1000000 --cap 50000
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from maestro.memory import Episode, ExperienceStore  # noqa: E402
from maestro.observability import peak_rss_mb  # noqa: E402


def rss_mb() -> float:
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024
    except OSError:
        pass
    return peak_rss_mb()


def disk_mb(path: str) -> float:
    return sum(os.path.getsize(p) for p in (path, path + "-wal") if os.path.exists(p)) / 1e6


def run(n: int, cap: int | None, marks: int = 5) -> list[dict]:
    d = tempfile.mkdtemp()
    path = os.path.join(d, "m.db")
    s = ExperienceStore(path, max_episodes=cap)
    out, lat, t0 = [], [], time.perf_counter()
    step = max(1, n // marks)
    for i in range(n):
        e = Episode(f"t{i}", f"d{i % 8}.c{i % 64}", f"s{i % 16}", 1, i % 3 != 0, (i % 10) / 10, 0.001, 0.01,
                    None if i % 50 else "erro", {"s0": 0.5})
        a = time.perf_counter()
        s.record(e)
        lat.append(time.perf_counter() - a)
        if (i + 1) % step == 0:
            lat.sort()
            el = time.perf_counter() - t0
            sz = s.size()
            out.append({"cap": cap, "n": i + 1, "rss_mb": round(rss_mb(), 1), "disk_mb": round(disk_mb(path), 1),
                        "rows": sz["episodes"], "summaries": sz["summaries"], "rec_per_s": round((i + 1) / el),
                        "p50_us": round(lat[len(lat) // 2] * 1e6), "p99_us": round(lat[int(len(lat) * .99)] * 1e6),
                        "max_ms": round(lat[-1] * 1e3, 1)})
            lat = []
            print(json.dumps(out[-1]), flush=True)
    total = sum(r["n"] for r in s.stats())
    assert total == n, (total, n)
    assert s.verify_chain() == (True, None)
    s.close()
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200_000)
    ap.add_argument("--cap", type=int, default=50_000)
    ap.add_argument("--unbounded", action="store_true", help="roda também sem limite (para comparar)")
    a = ap.parse_args()
    if a.unbounded:
        run(a.n, None)
    run(a.n, a.cap)
