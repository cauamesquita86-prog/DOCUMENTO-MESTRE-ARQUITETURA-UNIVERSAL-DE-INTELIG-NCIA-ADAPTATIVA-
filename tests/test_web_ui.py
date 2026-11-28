"""Interface no navegador (Chromium via Playwright): cenários, tarefa, responsividade e acessibilidade básica."""
import os
import threading

import pytest

pw = pytest.importorskip("playwright.sync_api")
from maestro import server as S  # noqa: E402


@pytest.fixture(scope="module")
def url():
    s = S.MaestroServer(("127.0.0.1", 0))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}/"
    s.shutdown()
    s.server_close()


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        b = None
        for kw in ({}, {"executable_path": os.environ.get("CHROMIUM_PATH", "/opt/pw-browsers/chromium")}):
            try:
                b = p.chromium.launch(**kw)
                break
            except Exception:  # pragma: no cover
                continue
        if b is None:  # pragma: no cover
            pytest.skip("Chromium indisponível (python -m playwright install chromium)")
        yield b
        b.close()


@pytest.mark.parametrize("viewport", [(1280, 900), (375, 740)])
def test_ui_end_to_end(browser, url, viewport):
    page = browser.new_page(viewport={"width": viewport[0], "height": viewport[1]})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: m.type == "error" and "status of 400" not in m.text and errors.append(m.text))  # 400 = entrada inválida, esperado
    page.goto(url)
    page.wait_for_selector("#scenarios button")
    assert page.locator("#scenarios button").count() == 7
    page.get_by_role("button", name="4 · Timeout").click()
    page.wait_for_selector("#scen-out .tl", timeout=30000)
    assert "Timeout efetivo" in page.inner_text("#scen-out")
    page.select_option("#cat", "math.sort")  # trocar a categoria carrega um exemplo; depois o visitante edita
    page.fill("#payload", "[3, 1, 2]")
    page.get_by_role("button", name="Executar").click()
    page.wait_for_selector("#task-out table")
    assert "[1,2,3]" in page.inner_text("#task-out").replace(" ", "")
    page.select_option("#cat", "math.arith")
    page.fill("#payload", "x" * 10)
    page.get_by_role("button", name="Executar").click()
    page.wait_for_selector("#task-out .err")
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0
    assert page.evaluate("document.documentElement.lang") == "pt-BR"
    assert page.locator("img:not([alt])").count() == 0
    assert all(page.locator(f"#{i}").count() == 1 for i in ("sobre", "arquitetura", "demo", "tarefa", "monitor", "instalar"))
    assert not errors, errors
    page.close()


def test_ui_renders_hostile_input_as_text_and_first_visit_has_no_errors(browser, url):
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    page.wait_for_selector("#mem p")  # primeira visita: sem sessão, mensagem explicativa (antes: erro de JS)
    assert "primeiro envio" in page.inner_text("#mem")
    page.select_option("#cat", "text.reverse")
    assert page.input_value("#payload") == "maestro"  # exemplo muda com a categoria
    page.fill("#payload", "<img src=x id=pwn onerror=window.__pwn=1>")
    page.get_by_role("button", name="Executar").click()
    page.wait_for_selector("#task-out table")
    assert page.locator("#pwn").count() == 0 and page.evaluate("window.__pwn") is None
    assert not errors, errors
    page.close()
