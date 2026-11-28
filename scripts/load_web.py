"""Carga local na API da vitrine: N clientes × M tarefas + rajada de cenários.

    python scripts/load_web.py --clients 20 --tasks 50 --scenarios 6

Mede no próprio processo (servidor em thread, mesma máquina). O limite de
requisições é desligado SÓ para esta medição; os números dependem da máquina.
"""
import argparse
import http.client
import json
import os
import platform
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from maestro import server as S  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clients", type=int, default=20)
    ap.add_argument("--tasks", type=int, default=50)
    ap.add_argument("--scenarios", type=int, default=6)
    a = ap.parse_args()
    S.RATE["api"] = (10**9, 60.0)
    S.RATE["scenario"] = (10**9, 60.0)
    s = S.MaestroServer(("127.0.0.1", 0))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    port = s.server_address[1]
    hdr = {"Content-Type": "application/json", "X-Maestro-Request": "1"}
    lat, codes, lk = [], {}, threading.Lock()

    def post(path, body, cookie=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
        c.request("POST", path, json.dumps(body), {**hdr, **({"Cookie": cookie} if cookie else {})})
        r = c.getresponse()
        r.read()
        c.close()
        return r

    def client(k):
        ck = None
        for i in range(a.tasks):
            t = time.perf_counter()
            r = post("/api/task", {"category": "text.upper", "payload": f"abc{i}"}, ck)
            d = time.perf_counter() - t
            ck = ck or (r.getheader("Set-Cookie") or "").split(";")[0]
            with lk:
                lat.append(d)
                codes[r.status] = codes.get(r.status, 0) + 1

    t0 = time.perf_counter()
    ths = [threading.Thread(target=client, args=(k,)) for k in range(a.clients)]
    [x.start() for x in ths]
    [x.join() for x in ths]
    wall = time.perf_counter() - t0
    lat.sort()
    out = {"machine": f"{platform.system()} {platform.machine()} {os.cpu_count()} CPUs, Python {platform.python_version()}",
           "tasks": len(lat), "status": codes, "wall_s": round(wall, 2), "req_per_s": round(len(lat) / wall),
           "p50_ms": round(lat[len(lat) // 2] * 1e3, 1), "p99_ms": round(lat[int(len(lat) * 0.99)] * 1e3, 1),
           "sessions": len(s.sessions)}
    res = []
    ths = [threading.Thread(target=lambda: res.append(post("/api/scenario", {"name": "concurrent"}).status))
           for _ in range(a.scenarios)]
    t0 = time.perf_counter()
    [x.start() for x in ths]
    [x.join() for x in ths]
    out["scenario_burst"] = {"requested": a.scenarios, "status": {c: res.count(c) for c in set(res)},
                             "wall_s": round(time.perf_counter() - t0, 2), "parallel_slots": S.MAX_PARALLEL_SCENARIOS}
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
