"""Teste de sistema do site: Chromium real, CSP de produção, código Python
real executado via Pyodide. As URLs do CDN do Pyodide são servidas a partir
de uma cópia local verificada (variável PYODIDE_DIR), pois o ambiente de CI
pode não alcançar o CDN. Pulado se Playwright ou PYODIDE_DIR faltarem."""

import os
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PYODIDE_DIR = os.environ.get("PYODIDE_DIR")
pw = pytest.importorskip("playwright.sync_api")
if not PYODIDE_DIR or not Path(PYODIDE_DIR, "pyodide.asm.wasm").exists():
    pytest.skip("PYODIDE_DIR não configurado", allow_module_level=True)
sys.path.insert(0, str(ROOT / "scripts"))
from serve_site import make_server  # noqa: E402

CDN = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/"
MIME = {".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm", ".json": "application/json", ".zip": "application/zip"}


@pytest.fixture(scope="module")
def site():
    srv = make_server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/"
    srv.shutdown()


@pytest.fixture(scope="module")
def page(site):
    with pw.sync_playwright() as p:
        exe = os.environ.get("CHROMIUM_PATH")
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        ctx = b.new_context(viewport={"width": 390, "height": 844})  # celular

        def serve_cdn(route):
            name = route.request.url[len(CDN):].split("?")[0]
            f = Path(PYODIDE_DIR, name)
            if not f.exists():
                return route.fulfill(status=404)
            route.fulfill(status=200, body=f.read_bytes(), headers={"content-type": MIME.get(f.suffix, "application/octet-stream"), "access-control-allow-origin": "*"})

        ctx.route(CDN + "**", serve_cdn)
        pg = ctx.new_page()
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.on("console", lambda m: m.type == "error" and pg.errors.append(m.text))
        yield pg
        b.close()


def test_pages_render_without_errors(page, site):
    for path, sel, text in (("index.html", "main", "Arquitetura"), ("resultados.html", "#famOut table", "Significativo"),
                            ("resultados.html", "#scOut svg", "Utilidade geral"), ("docs.html?doc=AUDITORIA", "#doc h1", "Auditoria")):
        page.goto(site + path)
        page.wait_for_selector(sel, timeout=15000)
        assert text in page.inner_text("main")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), f"rolagem horizontal em {path}"
    assert not page.errors, page.errors


def test_lab_runs_real_code_under_csp(page, site):
    page.goto(site + "lab.html")
    page.click("#bootBtn")
    page.wait_for_selector("#boot.ready", timeout=120000)
    assert "verificados por SHA-256" in page.inner_text("#boot")
    page.select_option("#scenario", "drift")
    page.click("#runExp")
    page.wait_for_selector("#expOut table", timeout=120000)
    out = page.inner_text("#expOut")
    assert "Maestro adaptativo" in out and "Regras" in out
    page.click("button[data-tab=task]")
    page.fill("#payload", "6 * 7")
    page.click("#runTask")
    page.wait_for_selector("#taskOut table", timeout=60000)
    assert "42" in page.inner_text("#taskOut")
    page.fill("#payload", "__import__('os')")
    page.click("#runTask")
    page.wait_for_selector("#taskOut .status.error", timeout=60000)
    page.click("button[data-tab=pol]")
    page.click("#runPol")
    page.wait_for_selector("#polOut table", timeout=60000)
    assert "rejected" in page.inner_text("#polOut") and "íntegra" in page.inner_text("#polOut")
    page.screenshot(path=str(ROOT / "docs/figures/lab-mobile.png"), full_page=False)
    assert not page.errors, page.errors
