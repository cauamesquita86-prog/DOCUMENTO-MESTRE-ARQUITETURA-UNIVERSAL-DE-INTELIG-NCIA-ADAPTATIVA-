"""Carga HTTP progressiva no servidor de demonstração (127.0.0.1, porta efêmera), sem rede externa.

Para cada nível de concorrência, N clientes fazem requisições GET /api/health (sem limite de taxa) durante alguns
segundos. Registra vazão, latência p50/p99 e a contagem por status (503 = teto de conexões agindo).

    python scripts/stress_http.py [--levels 1,8,32,64,128,256] [--seconds 3]
"""
from __future__ import annotations

import argparse
import collections
import http.client
import json
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from maestro.server import MaestroServer  # noqa: E402


def run_level(port: int, clients: int, seconds: float) -> dict:
    stop = time.monotonic() + seconds
    lat, codes, lock = [], collections.Counter(), threading.Lock()

    def worker():
        my_lat, my_codes = [], collections.Counter()
        while time.monotonic() < stop:
            t0 = time.perf_counter()
            try:
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                c.request("GET", "/api/health")
                r = c.getresponse()
                r.read()
                my_codes[r.status] += 1
                c.close()
            except OSError as exc:
                my_codes[type(exc).__name__] += 1
            my_lat.append(time.perf_counter() - t0)
        with lock:
            lat.extend(my_lat)
            codes.update(my_codes)

    ts = [threading.Thread(target=worker) for _ in range(clients)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    lat.sort()
    n = len(lat)
    return {"clients": clients, "requests": n, "req_per_s": round(n / seconds), "p50_ms": round(1000 * lat[n // 2], 1),
            "p99_ms": round(1000 * lat[int(n * 0.99) - 1], 1), "codes": dict(codes)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--levels", default="1,8,32,64,128,256")
    ap.add_argument("--seconds", type=float, default=3.0)
    a = ap.parse_args(argv)
    srv = MaestroServer(("127.0.0.1", 0))
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        for lv in [int(x) for x in a.levels.split(",")]:
            print(json.dumps(run_level(srv.server_address[1], lv, a.seconds)), flush=True)
    finally:
        srv.shutdown()
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
