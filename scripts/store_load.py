"""Carga e contenção do Store da plataforma (N-06). Sem rede: mede o banco, não os provedores.

Cada thread simula um usuário: grava chamadas (como o orquestrador), dá notas e consulta o ranking adaptativo
(leitura agregada + replay). Mede vazão, latência p50/p95/p99 por operação e verifica integridade no fim.

    python scripts/store_load.py --threads 1 4 16 --ops 300
"""

from __future__ import annotations

import argparse
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from maestro.platform import adaptive  # noqa: E402
from maestro.platform.store import Store  # noqa: E402

INS = ("INSERT INTO calls(run_id, user_id, step, provider, model, status, error, latency, tokens_in, tokens_out, cost_est, "
       "created, attempts, cost_known) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)")


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p / 100 * len(xs)))] * 1000


def bench(threads: int, ops: int) -> dict:
    d = tempfile.mkdtemp()
    st = Store(str(Path(d) / "load.sqlite3"))
    uids = [st.create_user(f"u{i}@x.io", "senha-forte-123") for i in range(threads)]
    lat: dict[str, list[float]] = {"write": [], "rate": [], "route": []}
    lock = threading.Lock()
    errors: list[str] = []

    def user(uid: int):
        loc = {k: [] for k in lat}
        try:
            for i in range(ops):
                t = time.perf_counter()
                cid = st.x(INS, (i, uid, "resposta", "openai", f"m{i % 3}", "ok", None, 0.5, 10, 5, 0.001, time.time(), 1, 1))
                loc["write"].append(time.perf_counter() - t)
                t = time.perf_counter()
                st.x("INSERT INTO ratings VALUES (?,?,?,?)", (uid, cid, float(i % 2), time.time()))
                loc["rate"].append(time.perf_counter() - t)
                if i % 10 == 0:
                    t = time.perf_counter()
                    adaptive.build(st, uid)
                    loc["route"].append(time.perf_counter() - t)
        except Exception as exc:  # noqa: BLE001
            errors.append(repr(exc))
        with lock:
            for k in lat:
                lat[k] += loc[k]

    ths = [threading.Thread(target=user, args=(u,)) for u in uids]
    t0 = time.perf_counter()
    for th in ths:
        th.start()
    for th in ths:
        th.join()
    wall = time.perf_counter() - t0
    n_calls = st.q("SELECT COUNT(*) AS n FROM calls")[0]["n"]
    ok = st.q("PRAGMA integrity_check")[0]
    st.close()
    total = sum(len(v) for v in lat.values())
    return {"threads": threads, "ops_total": total, "wall_s": round(wall, 2), "ops_per_s": round(total / wall),
            "calls_rows": n_calls, "expected_rows": threads * ops, "integrity": list(ok.values())[0], "errors": errors[:3],
            **{f"{k}_ms": {"p50": round(pct(v, 50), 2), "p95": round(pct(v, 95), 2), "p99": round(pct(v, 99), 2),
                           "mean": round(statistics.fmean(v) * 1000, 2)} for k, v in lat.items() if v}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--threads", type=int, nargs="+", default=[1, 4, 16])
    ap.add_argument("--ops", type=int, default=300)
    a = ap.parse_args(argv)
    bad = 0
    for n in a.threads:
        r = bench(n, a.ops)
        print(r)
        bad += bool(r["errors"]) or r["calls_rows"] != r["expected_rows"] or r["integrity"] != "ok"
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
