#!/usr/bin/env python3
"""Serve public/ localmente aplicando os cabeçalhos definidos em vercel.json
(inclusive a CSP), para testar o site como em produção.

    python scripts/serve_site.py --port 8000
"""
from __future__ import annotations

import argparse
import functools
import json
import re
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_rules():
    cfg = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    rules = []
    for h in cfg.get("headers", []):
        pat = "^" + re.escape(h["source"]).replace(r"\(\.\*\)", "(.*)") + "$"
        rules.append((re.compile(pat), [(x["key"], x["value"]) for x in h["headers"]]))
    return rules


class Handler(SimpleHTTPRequestHandler):
    rules = load_rules()

    def end_headers(self):
        path = self.path.split("?")[0]
        for rx, hs in self.rules:
            if rx.match(path):
                for k, v in hs:
                    if k.lower() != "strict-transport-security":
                        self.send_header(k, v)
        super().end_headers()

    def log_message(self, *a):
        pass


def make_server(port: int = 0, directory: Path = ROOT / "public") -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Handler, directory=str(directory)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    srv = make_server(ap.parse_args().port)
    print(f"http://127.0.0.1:{srv.server_address[1]}/")
    srv.serve_forever()
