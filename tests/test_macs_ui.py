"""Centro de Autonomia no navegador real: cada botão chama a API real e o resultado aparece na tela."""

import os
import threading

import pytest

pw = pytest.importorskip("playwright.sync_api")

from maestro.platform.app import PlatformServer  # noqa: E402
from maestro.platform.services import Maestro  # noqa: E402


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    os.environ.pop("MAESTRO_MASTER_KEY", None)
    s = PlatformServer(("127.0.0.1", 0), Maestro(str(tmp_path_factory.mktemp("macsui"))), None)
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
            pytest.skip("Chromium indisponível")
        yield b
        b.close()


def test_autonomy_center_end_to_end(browser, server):
    page = browser.new_page(locale="pt-BR")
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: d.accept())
    page.goto(server)
    page.fill("#register input[name=email]", "macs@ex.com")
    page.fill("#register input[name=password]", "senha-forte-123")
    page.click("#register button")
    page.wait_for_selector("#app:not([hidden])")
    page.wait_for_selector("#acstate:has-text('Nível 1')")
    assert "memoria.buscar" in page.inner_text("#actools")
    # restrição em linguagem natural: aplicada na hora
    page.fill("#accmd textarea[name=text]", "Nunca apague nada.")
    page.click("#accmd button")
    page.wait_for_selector("#acinterp:has-text('Aplicado agora')")
    page.wait_for_selector("#acprofile:has-text('PROIBIDA')")
    # ampliação: só vira proposta; aplica somente após a confirmação
    page.fill("#accmd textarea[name=text]", "Pode analisar repositórios")
    page.click("#accmd button")
    page.wait_for_selector("#acinterp button:has-text('Confirmar ampliação')")
    # tarefa: plano real e execução real (nível 1 = ferramentas internas)
    page.fill("#actask input[name=objective], #actask textarea[name=objective]", "Pesquise a porta do servidor e faça um relatório")
    page.click("#actask button")
    page.wait_for_selector("#actaskdetail h4")
    page.wait_for_selector("#actasks td")
    # parada de emergência e retomada com senha
    page.click("#achalt")
    page.wait_for_selector("#acstate:has-text('ATIVA')")
    page.fill("#acresume input[name=password]", "senha-forte-123")
    page.click("#acresume button")
    page.wait_for_selector("#acstate:has-text('Nível')")
    assert "Registro íntegro" in page.inner_text("#acintegrity")
    assert "halt" in page.inner_text("#achistory") or "parada" in page.inner_text("#achistory").lower()
    assert errors == []
