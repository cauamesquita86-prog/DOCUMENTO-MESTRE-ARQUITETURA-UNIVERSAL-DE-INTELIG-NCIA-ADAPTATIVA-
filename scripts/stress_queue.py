"""Vazão da fila durável (``maestro.workqueue``) com N processos worker na mesma máquina.

    python scripts/stress_queue.py --tasks 4000 --workers 1 2 4 --work-ms 0 5
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
sys.path.insert(0, SRC)
from maestro.workqueue import WorkQueue  # noqa: E402

W = ("import sys,time; sys.path.insert(0,%r)\nfrom maestro.workqueue import WorkQueue, run_worker\n"
     "q=WorkQueue(%r)\nrun_worker(q, sys.argv[1], lambda p: (time.sleep(p['ms']/1000), p['i'])[1], idle_exit=0.5)\n")


def run(n: int, workers: int, ms: float) -> dict:
    db = os.path.join(tempfile.mkdtemp(), "q.db")
    q = WorkQueue(db)
    t = time.perf_counter()
    for i in range(n):
        q.enqueue({"i": i, "ms": ms}, key=str(i))
    enq = n / (time.perf_counter() - t)
    t = time.perf_counter()
    ps = [subprocess.Popen([sys.executable, "-c", W % (SRC, db), f"w{k}"]) for k in range(workers)]
    while q.stats()["done"] < n:
        time.sleep(0.05)
    el = time.perf_counter() - t
    for p in ps:
        p.wait()
    return {"tasks": n, "workers": workers, "work_ms": ms, "enqueue_per_s": round(enq), "done_per_s": round(n / el),
            "seconds": round(el, 2)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", type=int, default=4000)
    ap.add_argument("--workers", type=int, nargs="+", default=[1, 2, 4])
    ap.add_argument("--work-ms", type=float, nargs="+", default=[0.0, 5.0])
    a = ap.parse_args()
    for ms in a.work_ms:
        for w in a.workers:
            print(json.dumps(run(a.tasks if ms == 0 else a.tasks // 4, w, ms)), flush=True)
