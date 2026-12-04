"""Demonstração gratuita no navegador real: o dono cria, o potencial cliente usa, o tempo acaba, a conversão aparece."""

import os
import threading
import time

import pytest

pw = pytest.importorskip("playwright.sync_api")
pytest.importorskip("cryptography")

from maestro.platform.app import PlatformServer  # noqa: E402
from maestro.platform.services import Maestro  # noqa: E402


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    os.environ.pop("MAESTRO_MASTER_KEY", None)
    s = PlatformServer(("127.0.0.1", 0), Maestro(str(tmp_path_factory.mktemp("trui"))), None)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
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


def test_owner_creates_prospect_uses_then_conversion(browser, srv):
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    errors = []
    owner = browser.new_page()
    owner.on("pageerror", lambda e: errors.append(str(e)))
    owner.goto(url + "/")
    owner.fill("#register input[name=email]", "dono@ex.com")
    owner.fill("#register input[name=password]", "senha-forte-123")
    owner.click("#register button")
    owner.wait_for_selector("#app:not([hidden])")
    owner.fill("#trform input[name=organization]", "Prefeitura Exemplo")
    owner.click("#trform button")
    owner.wait_for_selector("#trinvite:has-text('/demo#')")
    link = owner.inner_text("#trinvite").split(": ", 1)[1].strip()
    owner.wait_for_selector("#trlist td:has-text('convite')")
    ctx = browser.new_context()  # outro navegador: sem a sessão do dono
    p = ctx.new_page()
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.goto(link)
    p.wait_for_selector("#dbody:not([hidden])")
    assert "Prefeitura Exemplo" in p.inner_text("#dorg") and "[SIMULADO]" in p.inner_text("#ditems")
    assert "Tempo restante: 29:" in p.inner_text("#dclock") or "Tempo restante: 30:" in p.inner_text("#dclock")
    assert "#" not in p.url  # o convite sai da barra de endereço
    p.fill("#dnote textarea[name=text]", "minha anotação")
    p.click("#dnote button")
    p.wait_for_selector("#dnotes li:has-text('minha anotação')")
    srv.platform.store.x("UPDATE trials SET ends=?", (time.time() - 1,))
    p.reload()
    p.wait_for_selector("#dend:not([hidden])")
    conv = p.inner_text("#dconv")
    assert "Nenhum benefício medido ainda." in conv and "ainda não medidos" in conv and "integração" in conv
    assert errors == []
    ctx.close()
