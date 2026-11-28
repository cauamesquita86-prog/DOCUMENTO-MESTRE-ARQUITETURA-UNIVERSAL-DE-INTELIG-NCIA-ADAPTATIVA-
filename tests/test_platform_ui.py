"""Interface da plataforma no Chromium, ponta a ponta, com provedores SIMULADOS (rotulados na tela)."""
import os
import threading

import pytest

pytest.importorskip("cryptography")
pw = pytest.importorskip("playwright.sync_api")
from maestro.platform.app import PlatformServer  # noqa: E402
from maestro.platform.orchestrator import Platform  # noqa: E402
from maestro.platform.simulator import Simulator  # noqa: E402


@pytest.fixture(scope="module")
def url(tmp_path_factory):
    os.environ.pop("MAESTRO_MASTER_KEY", None)
    sim = Simulator()
    s = PlatformServer(("127.0.0.1", 0), Platform(str(tmp_path_factory.mktemp("plat"))), sim)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}/"
    s.shutdown()
    s.server_close()
    sim.close()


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


@pytest.mark.parametrize("viewport", [(1280, 900), (375, 740)])
def test_platform_flow(browser, url, viewport):
    page = browser.new_page(viewport={"width": viewport[0], "height": viewport[1]})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: d.accept())
    page.goto(url)
    page.wait_for_selector("#simbanner:not([hidden])")  # simulador anunciado na tela
    email = f"u{viewport[0]}@ex.com"
    page.fill("#register input[name=email]", email)
    page.fill("#register input[name=password]", "senha-forte-123")
    page.click("#register button")
    page.wait_for_selector("#app:not([hidden])")
    for prov, key in (("openai", "sim-key-111111"), ("anthropic", "sim-key-222222")):
        page.select_option("#prov", prov)
        page.fill("#connect input[name=api_key]", key)
        page.check("#connect input[name=use_simulator]")
        page.evaluate("document.querySelector('#connmsg').textContent = ''")
        page.click("#connect button")
        page.wait_for_selector("#connmsg:has-text('Conexão salva')")  # (wait_for_function é bloqueado pela CSP)
    page.wait_for_selector(".pickrow >> nth=2")
    boxes = page.locator(".pk")
    boxes.nth(0).check()
    boxes.nth(2).check()
    page.check("#runform input[name=confirm_unknown_cost]")
    page.click("#runbtn")
    page.wait_for_selector("#runout h3")
    out = page.inner_text("#runout")
    assert "SIMULADO" in out and "Comparação automática" in out and "395" in out
    assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0
    page.fill("#teamform input[name=name]", "Equipe teste")
    page.click("#teamform button")
    page.wait_for_selector("#teammsg:not(:empty)")
    assert page.inner_text("#teammsg") == "Equipe salva.", page.inner_text("#teammsg")
    page.wait_for_selector("#teams td:has-text('Equipe teste')")
    assert "sim-key" not in page.content()  # a chave nunca volta ao navegador
    assert not errors, errors
    page.close()
