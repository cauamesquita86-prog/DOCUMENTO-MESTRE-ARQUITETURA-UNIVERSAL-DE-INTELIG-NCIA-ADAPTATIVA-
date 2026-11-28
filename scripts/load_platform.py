"""Carga local na plataforma (SIMULADOR de provedores; mede a orquestração, não provedores reais).

    python scripts/load_platform.py --users 8 --runs 25

Cada usuário dispara execuções paralelas (2 modelos) pela API HTTP real, em sequência; mede latência ponta a ponta,
vazão, erros e a memória residente do processo antes e depois (crescimento do histórico).
"""
import argparse
import http.client
import json
import os
import platform
import resource
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from maestro.platform import app as A  # noqa: E402
from maestro.platform.services import Maestro  # noqa: E402
from maestro.platform.simulator import Simulator  # noqa: E402


def rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 if sys.platform != "darwin" else 1024 * 1024)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=8)
    ap.add_argument("--runs", type=int, default=25)
    a = ap.parse_args()
    A.RATE["api"] = A.RATE["run"] = A.RATE["auth"] = (10**9, 60.0)
    sim = Simulator()
    srv = A.PlatformServer(("127.0.0.1", 0), Maestro(tempfile.mkdtemp()), sim)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    rss0 = rss_mb()
    lat, errors, lk = [], [], threading.Lock()

    def req(ck, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
        h = {"Content-Type": "application/json", "X-Maestro-Request": "1"} if method == "POST" else {}
        if ck:
            h["Cookie"] = ck
        c.request(method, path, json.dumps(body) if body is not None else None, h)
        r = c.getresponse()
        d = json.loads(r.read())
        sc = r.getheader("Set-Cookie")
        c.close()
        return r.status, d, (sc.split(";")[0] if sc else ck)

    def user(i):
        _, _, ck = req(None, "POST", "/api/auth/register", {"email": f"u{i}@x.io", "password": "senha-forte-123"})
        ids = []
        for prov in ("openai", "anthropic"):
            _, d, ck = req(ck, "POST", "/api/credentials", {"provider": prov, "label": prov, "api_key": f"sim-key-{i:06d}",
                                                            "use_simulator": True})
            ids.append(d["credential"]["id"])
        tg = [{"credential_id": ids[0], "model": "sim-gpt-a"}, {"credential_id": ids[1], "model": "sim-claude-a"}]
        for k in range(a.runs):
            t = time.perf_counter()
            st, d, ck = req(ck, "POST", "/api/run", {"mode": "consolidate", "prompt": f"{k} * 7", "targets": tg,
                                                     "confirm_unknown_cost": True})
            with lk:
                lat.append(time.perf_counter() - t)
                if st != 200 or d["run"]["status"] != "concluída":
                    errors.append(st)

    t0 = time.perf_counter()
    ths = [threading.Thread(target=user, args=(i,)) for i in range(a.users)]
    [t.start() for t in ths]
    [t.join() for t in ths]
    wall = time.perf_counter() - t0
    lat.sort()
    print(json.dumps({"machine": f"{platform.system()} {platform.machine()} {os.cpu_count()} CPUs, Python {platform.python_version()}",
                      "users": a.users, "runs": len(lat), "calls_per_run": 3, "errors": len(errors), "wall_s": round(wall, 2),
                      "runs_per_s": round(len(lat) / wall, 1), "p50_ms": round(lat[len(lat) // 2] * 1e3, 1),
                      "p99_ms": round(lat[int(len(lat) * 0.99) - 1] * 1e3, 1), "rss_mb_before": round(rss0, 1),
                      "rss_mb_peak": round(rss_mb(), 1)}, ensure_ascii=False, indent=2))
    srv.shutdown()
    sim.close()


if __name__ == "__main__":
    main()
