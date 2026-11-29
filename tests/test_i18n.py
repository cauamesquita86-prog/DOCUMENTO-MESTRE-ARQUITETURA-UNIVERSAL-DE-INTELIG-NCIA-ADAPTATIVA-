"""Internacionalização da plataforma (pt-BR ⇄ en): dicionário, cobertura, alternância, persistência, acessibilidade e
paridade do motor (o mesmo objetivo em inglês ou português gera o mesmo plano)."""

import json
import os
import re
import sys
import threading
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
pw = pytest.importorskip("playwright.sync_api")

from maestro.platform import mave  # noqa: E402
from maestro.platform.app import PlatformServer  # noqa: E402
from maestro.platform.services import Maestro  # noqa: E402

WEB = ROOT / "src" / "maestro" / "web"
I18N = (WEB / "i18n.js").read_text(encoding="utf-8")
# iguais nos dois idiomas (marca, nomes de produto, identificadores, caminhos, valores internos)
SAME = {"Maestro Platform", "Workflows", "Manual:", "Azure OpenAI", "Azure AI Foundry (Model Inference)", "TRADW",
        "docs/OPERACAO_CELULAR.md", "ok", "workflow"}


def static_strings() -> list[str]:
    """Todos os textos visíveis e atributos acessíveis do HTML (fora de <script>/<code>)."""
    out: list[str] = []

    class P(HTMLParser):
        skip = 0

        def handle_starttag(self, tag, attrs):
            if tag in ("script", "style", "code"):
                self.skip += 1
            out.extend(v for k, v in attrs if k in ("placeholder", "title", "aria-label") and v)

        def handle_endtag(self, tag):
            if tag in ("script", "style", "code"):
                self.skip -= 1

        def handle_data(self, d):
            t = " ".join(d.split())
            if t and not self.skip and re.search(r"[A-Za-zÀ-ú]", t):
                out.append(t)
    P().feed((WEB / "platform.html").read_text(encoding="utf-8"))
    return sorted(set(out))


# -- dicionário (sem navegador) -----------------------------------------------------------------------------------
def test_dictionary_has_no_duplicate_or_empty_keys():
    block = I18N[I18N.index("const EN = {"):I18N.index("const EN_PATTERNS")]
    keys = re.findall(r'^\s*"((?:[^"\\]|\\.)*)":\s', block, re.M) + re.findall(r',\s"((?:[^"\\]|\\.)*)":\s', block)
    dup = sorted({k for k in keys if keys.count(k) > 1})
    assert not dup, f"chaves repetidas no dicionário (a última sobrescreve a anterior): {dup}"
    assert len(keys) > 300
    assert not re.search(r':\s*""\s*[,}]', block), "tradução vazia"


def test_engine_plans_the_same_for_english_and_portuguese_objectives():
    pairs = [("Validar tudo: estrutura, testes, segurança, dependências e desempenho",
              "Validate everything: structure, tests, security, dependencies and performance"),
             ("qualidade e testes", "quality and tests"), ("segurança e dependências", "security and dependencies"),
             ("testar os provedores e o roteador", "test the providers and the router"),
             ("desempenho da api", "api performance"), ("verificar a interface web", "check the web interface"),
             ("arquitetura", "architecture")]
    for pt, en in pairs:
        assert mave.interpret(pt) == mave.interpret(en), (pt, en)


# -- navegador ---------------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def server(tmp_path_factory):
    os.environ.pop("MAESTRO_MASTER_KEY", None)
    s = PlatformServer(("127.0.0.1", 0), Maestro(str(tmp_path_factory.mktemp("i18n"))), None)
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


def test_every_static_text_has_an_english_translation(browser, server):
    page = browser.new_page(locale="en-US")
    page.goto(server)
    page.wait_for_selector("#lang")  # criado quando o i18n inicializa (seletor, não eval: a CSP proíbe)
    missing = page.evaluate("(ss) => ss.filter(s => MaestroI18n.t(s) === s)", static_strings())
    assert sorted(set(missing) - SAME) == [], "textos sem tradução para o inglês"
    page.close()


@pytest.mark.parametrize("loc,expected,h1", [("en-US", "en", "One interface to coordinate several AI models"),
                                             ("pt-BR", "pt-BR", "Uma interface para coordenar várias IAs"),
                                             ("de-DE", "en", "One interface to coordinate several AI models")])
def test_first_visit_language_follows_the_browser(browser, server, loc, expected, h1):
    page = browser.new_page(locale=loc)
    page.goto(server)
    page.wait_for_selector("#lang")  # criado quando o i18n inicializa (seletor, não eval: a CSP proíbe)
    assert page.evaluate("MaestroI18n.lang") == expected
    assert page.evaluate("document.documentElement.lang") == expected
    assert page.inner_text("h1") == h1
    page.close()


def test_switch_persist_and_restore_portuguese_exactly(browser, server):
    ctx = browser.new_context(locale="pt-BR")
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(server)
    page.wait_for_selector("#lang")  # criado quando o i18n inicializa (seletor, não eval: a CSP proíbe)
    page.wait_for_selector("#ver:not(:empty)", state="attached")  # versão chega da API depois (seletor: a CSP proíbe eval)
    before = page.inner_text("body")
    ph_before = page.get_attribute("#register input[name=password]", "minlength")
    page.select_option("#lang", "en")
    assert page.inner_text("#login h2") == "Sign in" and page.inner_text("#register button") == "Create account"
    assert page.get_attribute("a.skip", "href") == "#main" and page.inner_text("a.skip") == "Skip to content"
    page.reload()
    page.wait_for_selector("#lang")  # criado quando o i18n inicializa (seletor, não eval: a CSP proíbe)
    page.wait_for_selector("#ver:not(:empty)", state="attached")  # mesma condição da captura de referência
    assert page.evaluate("MaestroI18n.lang") == "en", "preferência não persistiu"
    assert page.input_value("#lang") == "en"
    page.select_option("#lang", "pt-BR")
    assert page.inner_text("body") == before, "voltar ao português não restaurou o texto original"
    assert page.get_attribute("#register input[name=password]", "minlength") == ph_before
    assert errors == []
    ctx.close()


def test_language_selector_is_accessible_and_keyboard_operable(browser, server):
    page = browser.new_page(locale="pt-BR")
    page.goto(server)
    page.wait_for_selector("#lang")  # criado quando o i18n inicializa (seletor, não eval: a CSP proíbe)
    sel = page.locator("#lang")
    assert sel.get_attribute("aria-label") == "Idioma / Language"
    assert [o.get_attribute("lang") for o in sel.locator("option").all()] == ["pt-BR", "en"]
    sel.focus()
    assert page.evaluate("document.activeElement.id") == "lang"
    page.keyboard.press("ArrowDown")  # teclado troca a opção
    page.wait_for_selector("html[lang=en]", state="attached")
    assert page.inner_text("h1") == "One interface to coordinate several AI models"
    page.close()


@pytest.mark.parametrize("vp", [(390, 844), (820, 1180), (1440, 900)], ids=["celular", "tablet", "desktop"])
def test_english_app_flow_messages_dialogs_and_layout(browser, server, vp):
    """Fluxo real em inglês: cadastro, mensagens do servidor, diálogo nativo e sem rolagem horizontal."""
    page = browser.new_page(locale="en-US", viewport={"width": vp[0], "height": vp[1]})
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    page.goto(server)
    page.fill("#login input[name=email]", "nobody@ex.com")
    page.fill("#login input[name=password]", "wrong-password-123")
    page.click("#login button")
    page.wait_for_selector("#login .msg:has-text('Error:')")
    assert "incorrect email or password" in page.inner_text("#login .msg")  # mensagem do servidor, traduzida
    page.fill("#register input[name=email]", f"en{vp[0]}@ex.com")
    page.fill("#register input[name=password]", "senha-forte-123")
    page.click("#register button")
    page.wait_for_selector("#app:not([hidden])")
    assert page.inner_text("#validacao h2") == "Autonomous Validation (MAVE)"
    assert page.input_value("#mvrun textarea[name=objective]").startswith("Validate everything")
    page.fill("#delform input[name=password]", "senha-forte-123")  # pede confirm(): diálogo traduzido e CANCELADO
    page.click("#delform button")
    assert dialogs == ["Delete the account and ALL data? This cannot be undone."]
    assert page.is_visible("#app")  # cancelado: nada foi excluído
    assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0
    page.close()


def test_english_mave_report_and_dashboard_are_translated_but_data_is_not(browser, tmp_path, monkeypatch):
    import subprocess
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    (tmp_path / "dados").mkdir()
    srv = PlatformServer(("127.0.0.1", 0), Maestro(str(tmp_path / "dados")), None)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    proj = tmp_path / "amplo"
    (proj / "tests").mkdir(parents=True)
    for i in range(3):
        (proj / f"m{i}.py").write_text("import os\n\ndef f():\n    return 1\n", encoding="utf-8")
    (proj / "tests" / "test_m.py").write_text("import m0\nimport m1\nimport m2\n\ndef test_ok():\n    assert m0.f() == 1\n",
                                               encoding="utf-8")
    (proj / "pyproject.toml").write_text("[project]\nname='p'\nversion='0'\n[tool.pytest.ini_options]\npythonpath=['.']\n"
                                         "[tool.ruff.lint]\nselect=['F401']\n", encoding="utf-8")
    subprocess.run("git init -q && git add -A && git -c user.email=a@b -c user.name=t commit -qm i", shell=True, cwd=proj, check=True)
    monkeypatch.setenv("MAESTRO_MAVE_LOCAL_ROOTS", str(tmp_path))
    page = browser.new_page(locale="en-US")
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.accept()))
    page.goto(url)
    page.fill("#register input[name=email]", "report@ex.com")
    page.fill("#register input[name=password]", "senha-forte-123")
    page.click("#register button")
    page.wait_for_selector("#app:not([hidden])")
    page.fill("#mvproj input[name=name]", "amplo")
    page.fill("#mvproj input[name=source]", f"local:{proj}")
    page.check("#mvproj input[name=allow_exec]")
    page.check("#mvproj input[name=allow_fix]")
    page.fill("#mvproj input[name=max_fix_files]", "1")
    page.click("#mvproj button[type=submit]")
    page.wait_for_selector("#mvmsg:has-text('registered')")
    # objetivo em inglês e curto (como os testes em português): o planejador entende inglês e o plano fica pequeno
    page.fill("#mvrun textarea[name=objective]", "quality and tests")
    page.click("#mvrun button[type=submit]")
    page.wait_for_selector("#mvreport:not([hidden]) h3", timeout=120000)
    rep = page.inner_text("#mvreport")
    assert "PASSED IN LOCAL TEST" in rep and "AWAITING AUTHORIZATION" in rep and "Static analysis (ruff, project rules)" in rep
    assert "APROVADO EM TESTE LOCAL" not in rep and "AGUARDANDO AUTORIZAÇÃO" not in rep
    page.wait_for_selector("#mvdash:not([aria-busy])")
    page.click("#mvdashload")
    page.wait_for_selector("#mvdash:not([aria-busy]) #mvdashpending td")
    page.click("#mvdashpending button:has-text('Approve')")
    assert dialogs and dialogs[-1].startswith("Approve this fix?")
    page.wait_for_selector("#mvmsg:has-text('Approved: run #')")
    # os dados guardados continuam iguais (a tradução é só de apresentação)
    rid = json.loads(page.evaluate("fetch('/api/mave').then(r => r.text())"))["mave"]["runs"][-1]["id"]
    run = json.loads(page.evaluate(f"fetch('/api/mave/runs/{rid}').then(r => r.text())"))["run"]
    assert run["report"]["fixes"][0]["state"] == "AGUARDANDO AUTORIZAÇÃO"
    assert run["report"]["fixes"][0]["decision"]["decision"] == "aprovar"
    page.close()
    srv.shutdown()
    srv.server_close()


def test_user_data_is_never_translated(browser, server):
    """Um projeto chamado "Painel" continua "Painel" em inglês: nomes e textos da pessoa são dados, não interface."""
    page = browser.new_page(locale="en-US")
    page.goto(server)
    page.fill("#register input[name=email]", "data@ex.com")
    page.fill("#register input[name=password]", "senha-forte-123")
    page.click("#register button")
    page.wait_for_selector("#app:not([hidden])")
    page.fill("#mvproj input[name=name]", "Painel")
    page.fill("#mvproj input[name=source]", "maestro")
    page.click("#mvproj button[type=submit]")
    page.wait_for_selector("#mvprojects td:has-text('maestro')")
    cells = page.locator("#mvprojects tbody td").all_inner_texts()
    assert "Painel" in cells and "Dashboard" not in cells
    assert page.inner_text("#validacao h2") == "Autonomous Validation (MAVE)"  # a interface continua traduzida
    page.close()
