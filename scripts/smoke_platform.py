#!/usr/bin/env python3
"""Teste de fumaça do ciclo de vida, igual em Windows, macOS e Linux (usa o SIMULADOR; sem chaves reais).

Inicia ``python -m maestro platform --simulator`` como um usuário faria, cria conta, conecta dois provedores
simulados, executa em paralelo, ENCERRA o processo, inicia de novo com os mesmos dados, entra e confere que conta,
conexões (chaves cifradas) e histórico continuam lá. Também confere a mensagem de porta ocupada.

    python scripts/smoke_platform.py            # usa uma pasta temporária
    python scripts/smoke_platform.py --data DIR # usa (e mantém) DIR
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request


ENC = {"encoding": "utf-8", "errors": "replace", "env": {**os.environ, "PYTHONIOENCODING": "utf-8"}}


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Client:
    def __init__(self, base: str):
        self.base = base
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, path: str, body: dict | None = None) -> dict:
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method="GET" if body is None else "POST",
                                     headers={"Content-Type": "application/json", "X-Maestro-Request": "1"})
        try:
            with self.op.open(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            return json.loads(e.read() or b"{}")


def start(data: str, port: int) -> subprocess.Popen:
    p = subprocess.Popen([sys.executable, "-m", "maestro", "platform", "--simulator", "--port", str(port), "--data", data],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **ENC)
    t = time.time()
    while time.time() - t < 90:  # 1ª partida num runner frio do macOS pode demorar (importação, antivírus)
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/meta", timeout=2).read()
            return p
        except OSError:
            if p.poll() is not None:
                raise SystemExit("o servidor terminou ao iniciar:\n" + p.stdout.read()) from None
            time.sleep(0.3)
    p.kill()
    raise SystemExit("o servidor não respondeu em 90 s; saída:\n" + (p.communicate()[0] or ""))


def stop(p: subprocess.Popen) -> str:
    p.terminate()  # Windows: TerminateProcess; Unix: SIGTERM
    try:
        out, _ = p.communicate(timeout=15)
    except subprocess.TimeoutExpired:
        p.kill()
        out, _ = p.communicate()
    return out


def must(cond, msg):
    if not cond:
        raise SystemExit("FALHOU: " + msg)
    print("ok  -", msg)


def main() -> int:
    for st in (sys.stdout, sys.stderr):  # console do Windows (cp1252) não tem →, ±, —
        if hasattr(st, "reconfigure"):
            st.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--data")
    a = ap.parse_args()
    data = a.data or os.path.join(tempfile.mkdtemp(prefix="maestro-smoke-"), "dados com espaço e ação")
    os.environ.pop("MAESTRO_MASTER_KEY", None)
    port = free_port()
    base = f"http://127.0.0.1:{port}"

    p = start(data, port)
    c = Client(base)
    must(c.call("/api/meta").get("simulator") is True, "interface responde e anuncia o simulador")
    must(c.call("/api/auth/register", {"email": "smoke@example.invalid", "password": "senha-forte-123"})["ok"], "cria conta")
    ids = []
    for prov in ("openai", "anthropic"):
        r = c.call("/api/credentials", {"provider": prov, "label": prov, "api_key": f"sim-key-{prov}-smoke", "use_simulator": True})
        must(r.get("ok") and r["credential"]["status"] == "conectada", f"conecta {prov} (simulado)")
        ids.append(r["credential"]["id"])
    models = c.call("/api/models")["models"]
    tg = [{"credential_id": m["credential_id"], "model": m["model"]} for m in models if m["model"] in ("sim-gpt-a", "sim-claude-a")]
    r = c.call("/api/run", {"mode": "parallel", "prompt": "Quanto é 6 * 7?", "targets": tg, "confirm_unknown_cost": True})
    must(r.get("ok") and all("42" in s["text"] for s in r["run"]["steps"]), "execução paralela com 2 modelos")
    out = stop(p)
    must("Ctrl+C" in out, "terminal explica como encerrar")
    must(os.path.isfile(os.path.join(data, "master.key")) and os.path.isfile(os.path.join(data, "platform.sqlite3")),
         "dados gravados na pasta (caminho com espaço e acento)")

    p = start(data, port)
    busy = subprocess.run([sys.executable, "-m", "maestro", "platform", "--port", str(port), "--data", data],
                          capture_output=True, text=True, timeout=30, **ENC)
    must(busy.returncode == 1 and "porta" in busy.stdout, "segunda cópia na mesma porta: mensagem clara, sem traceback")
    c = Client(base)
    must(c.call("/api/auth/login", {"email": "smoke@example.invalid", "password": "senha-forte-123"})["ok"], "entra de novo após reiniciar")
    creds = c.call("/api/credentials")["credentials"]
    must(len(creds) == 2 and all(x["status"] == "conectada" for x in creds), "conexões persistidas e decifráveis")
    must(len(c.call("/api/runs")["runs"]) == 1, "histórico persistido")
    stop(p)
    print("FUMAÇA OK em", sys.platform)
    return 0


if __name__ == "__main__":
    sys.exit(main())
