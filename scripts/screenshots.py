#!/usr/bin/env python3
"""Capturas de tela do site para a documentação (requer Playwright e PYODIDE_DIR)."""
import os
import sys
import threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from serve_site import make_server
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
CDN = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/"
MIME = {".js": "text/javascript", ".wasm": "application/wasm", ".json": "application/json", ".zip": "application/zip"}
srv = make_server(0); threading.Thread(target=srv.serve_forever, daemon=True).start()
u = f"http://127.0.0.1:{srv.server_address[1]}/"
with sync_playwright() as p:
    exe = os.environ.get("CHROMIUM_PATH")
    b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=2)
    ctx.route(CDN + "**", lambda r: r.fulfill(body=Path(os.environ["PYODIDE_DIR"], r.request.url[len(CDN):]).read_bytes(),
              headers={"content-type": MIME.get(Path(r.request.url).suffix, "application/octet-stream")}))
    pg = ctx.new_page()
    pg.goto(u + "index.html"); pg.screenshot(path=str(ROOT / "docs/figures/home.png"))
    pg.goto(u + "lab.html"); pg.click("#bootBtn"); pg.wait_for_selector("#boot.ready", timeout=120000)
print("ok")
