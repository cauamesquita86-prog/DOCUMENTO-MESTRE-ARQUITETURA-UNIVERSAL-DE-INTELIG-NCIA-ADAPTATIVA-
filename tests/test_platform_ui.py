"""Interface da plataforma no Chromium, ponta a ponta, com provedores SIMULADOS (rotulados na tela)."""
import os
import threading

import pytest

pytest.importorskip("cryptography")
pw = pytest.importorskip("playwright.sync_api")
from maestro.platform.app import PlatformServer  # noqa: E402
from maestro.platform.services import Maestro  # noqa: E402
from maestro.platform.simulator import Simulator  # noqa: E402


@pytest.fixture(scope="module")
def url(tmp_path_factory):
    os.environ.pop("MAESTRO_MASTER_KEY", None)
    sim = Simulator()
    s = PlatformServer(("127.0.0.1", 0), Maestro(str(tmp_path_factory.mktemp("plat"))), sim)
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
        yield _PtBrowser(b)
        b.close()


class _PtBrowser:
    """A interface escolhe o idioma pelo navegador (en-US no Chromium de teste). Estes testes verificam os textos em
    português, então declaram o idioma pt-BR; os testes de inglês ficam em tests/test_i18n.py."""

    def __init__(self, b):
        self._b = b

    def new_page(self, **kw):
        kw.setdefault("locale", "pt-BR")
        return self._b.new_page(**kw)

    def __getattr__(self, name):
        return getattr(self._b, name)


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


def test_v07_flows_in_browser(browser, url):
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: d.accept("17 * 23 + 4") if d.type == "prompt" else d.accept())
    page.goto(url)
    page.wait_for_selector("#simbanner:not([hidden])")
    page.fill("#register input[name=email]", "v07@ex.com")
    page.fill("#register input[name=password]", "senha-forte-123")
    page.click("#register button")
    page.wait_for_selector("#app:not([hidden])")
    for prov, key in (("openai", "sim-key-111111"), ("anthropic", "sim-key-222222")):
        page.select_option("#prov", prov)
        page.fill("#connect input[name=api_key]", key)
        page.check("#connect input[name=use_simulator]")
        page.evaluate("document.querySelector('#connmsg').textContent = ''")
        page.click("#connect button")
        page.wait_for_selector("#connmsg:has-text('Conexão salva')")
    # projeto + memória
    page.fill("#projform input[name=name]", "Romance")
    page.click("#projform button")
    page.wait_for_selector("#projlist td:has-text('Romance')")
    page.fill("#memform input[name=text]", "Lúcia é astrônoma e nasceu em Recife")
    page.click("#memform button")
    page.wait_for_selector("#memmsg:has-text('Nota guardada.')")
    # modo automático com memória
    page.select_option("#mode", "auto")
    page.select_option("#projsel", label="Romance")
    page.check("#runform input[name=use_memory]")
    page.check("#runform input[name=confirm_unknown_cost]")
    page.fill("#runform textarea[name=prompt]", "Onde nasceu Lúcia, a astrônoma? 17 * 23 + 4")
    page.click("#runbtn")
    page.wait_for_selector("#runout h3:has-text('Roteamento automático')")
    assert "Memória usada" in page.inner_text("#runout")
    page.locator("#runout button:has-text('👍')").first.click()
    page.wait_for_timeout(1500)
    txt = page.locator("#runout .row button").first.inner_text()
    assert "registrado" in txt, txt
    # plano: propor, revisar, executar
    page.fill("#planform textarea[name=prompt]", "Estude 17 * 23 + 4")
    page.check("#planform input[name=confirm_unknown_cost]")
    page.click("#planform button")
    page.wait_for_selector("#planout button:has-text('Aprovar e executar')")
    page.click("#planout button:has-text('Aprovar e executar')")
    page.wait_for_selector("#runout h3:has-text('plan')")
    # workflow com aprovação humana
    page.click("#wftpl")
    page.click("#wfform button[type=submit]")
    page.wait_for_selector("#wfmsg:has-text('Workflow salvo.')")
    page.click("#wflist button:has-text('Executar')")
    page.wait_for_selector("#wfmsg:has-text('Execução')")
    # 2FA: gerar segredo
    page.click("#totpbegin")
    page.wait_for_selector("#totpsecret:has-text('Segredo')")
    assert "sim-key" not in page.content()
    assert not errors, errors
    page.close()


def test_live_stream_and_cancel_in_browser(browser, url):
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    page.wait_for_selector("#simbanner:not([hidden])")
    page.fill("#register input[name=email]", "cancel@ex.com")
    page.fill("#register input[name=password]", "senha-forte-123")
    page.click("#register button")
    page.wait_for_selector("#app:not([hidden])")
    page.select_option("#prov", "openai")
    page.fill("#connect input[name=api_key]", "sim-drip-111111")  # simulador transmite devagar
    page.check("#connect input[name=use_simulator]")
    page.click("#connect button")
    page.wait_for_selector("#connmsg:has-text('Conexão salva')")
    page.wait_for_selector(".pickrow")
    page.select_option("#mode", "single")
    page.locator(".pk").first.check()
    page.check("#runform input[name=confirm_unknown_cost]")
    page.click("#runbtn")
    page.wait_for_selector("#runout .live pre:has-text('SIMULADO')")  # texto parcial apareceu ao vivo
    page.click("#runout button:has-text('Cancelar execução')")
    page.wait_for_selector("#runout h3:has-text('cancelada')", timeout=20000)
    assert not errors, errors
    page.close()


def test_regression_mobile_after_signup_starts_at_top(browser, url):
    """Antes: no celular, após o cadastro a página ficava rolada até o meio (seção Modelos)."""
    page = browser.new_page(viewport={"width": 390, "height": 664})
    page.goto(url)
    page.wait_for_selector("#simbanner:not([hidden])")
    page.fill("#register input[name=email]", "mob@ex.com")
    page.fill("#register input[name=password]", "senha-forte-123")
    page.click("#register button")
    page.wait_for_selector("#app:not([hidden])")
    page.wait_for_selector("#firstrun:not([hidden])")
    assert page.evaluate("scrollY") == 0
    assert page.evaluate("getComputedStyle(document.querySelector('.top')).position") == "static"
    page.close()


def test_v091_first_run_guidance_and_run_anyway(browser, url):
    import time
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.on("dialog", lambda d: d.accept())
    page.goto(url)
    page.fill("#register input[name=email]", "primeiro@ex.com")
    page.fill("#register input[name=password]", "senha-forte-123")
    page.click("#register button")
    page.wait_for_selector("#app:not([hidden])")
    page.click("#runbtn")
    page.wait_for_selector("#runout .err")
    assert "conecte um provedor" in page.inner_text("#runout")  # orientação antes de qualquer chamada
    page.select_option("#prov", "openai")
    page.fill("#connect input[name=api_key]", "sim-key-333333")
    page.check("#connect input[name=use_simulator]")
    page.click("#connect button")
    page.wait_for_selector("#creds td")
    page.wait_for_selector(".pk")
    page.click("#runbtn")
    page.wait_for_selector("#runout .err")
    assert "Marque pelo menos um modelo" in page.inner_text("#runout")
    page.check(".pk >> nth=0")
    page.click("#runbtn")
    page.wait_for_selector("#runout .err")
    assert "marque pelo menos 2" in page.inner_text("#runout")  # paralelo com 1 modelo: orientação local
    page.select_option("#mode", "single")
    page.click("#runbtn")
    page.wait_for_selector("text=Executar mesmo assim", timeout=15000)
    txt = page.inner_text("#runout")
    assert "sim-gpt-a" in txt and "null" not in txt
    page.click("text=Executar mesmo assim")
    deadline = time.time() + 15
    while "Custo conhecido" not in page.inner_text("#runout") and time.time() < deadline:
        time.sleep(0.2)
    assert "Custo conhecido" in page.inner_text("#runout") and "null" not in page.inner_text("#runout")
    with page.expect_download() as dl:
        page.click("text=Baixar resultado (.md)")
    md = open(dl.value.path(), encoding="utf-8").read()
    assert md.startswith("# Execução #") and "sim-gpt-a" in md and "sim-key" not in md
    page.close()


def test_v091_mobile_touch_targets_and_no_ios_zoom(browser, url):
    page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    page.goto(url)
    page.fill("#register input[name=email]", "toque@ex.com")
    page.fill("#register input[name=password]", "senha-forte-123")
    page.click("#register button")
    page.wait_for_selector("#app:not([hidden])")
    r = page.evaluate("""() => ({
      scroll: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      navMin: Math.min(...[...document.querySelectorAll('#nav a')].map(a => a.getBoundingClientRect().height)),
      smallFont: [...document.querySelectorAll('input, select, textarea')].filter(e => e.getBoundingClientRect().width > 0
                  && parseFloat(getComputedStyle(e).fontSize) < 16).length })""")
    assert r["scroll"] <= 0 and r["navMin"] >= 36 and r["smallFont"] == 0, r
    page.close()


def test_azure_connection_flow_on_mobile(browser, url):
    import time
    page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    page.on("dialog", lambda d: d.accept())
    page.goto(url)
    page.fill("#register input[name=email]", "azure@ex.com")
    page.fill("#register input[name=password]", "senha-forte-123")
    page.click("#register button")
    page.wait_for_selector("#app:not([hidden])")
    page.wait_for_selector("#azstate:has-text('não configurado')")  # sem app registrado: orienta a opção por chave
    assert page.is_disabled("#azlogin")
    assert page.is_hidden("#azendpoint")
    page.select_option("#prov", "azure-openai")
    assert page.is_visible("#azendpoint") and page.is_visible("#azdeps")
    page.fill("#connect input[name=api_key]", "sim-key-azure-ui1")
    page.check("#connect input[name=use_simulator]")
    page.click("#connect button[type=submit]")
    deadline = time.time() + 10
    while "conectada" not in page.inner_text("#connmsg") and time.time() < deadline:
        time.sleep(0.2)
    assert "conectada" in page.inner_text("#connmsg")
    page.wait_for_selector("#creds:has-text('Microsoft Azure OpenAI')")
    page.select_option("#mode", "single")
    page.check(".pk >> nth=0")
    page.check("#runform input[name=confirm_unknown_cost]")
    page.click("#runbtn")
    page.wait_for_selector("#runout:has-text('Custo conhecido')", timeout=15000)
    assert "sim-azure-gpt-a" in page.inner_text("#runout")
    assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0
    page.close()


def test_azure_two_modes_are_selectable_and_manual_works(browser, url):
    import time
    page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    page.goto(url)
    page.fill("#register input[name=email]", "azmodos@ex.com")
    page.fill("#register input[name=password]", "senha-forte-123")
    page.click("#register button")
    page.wait_for_selector("#app:not([hidden])")
    assert page.is_visible("text=Conectar automaticamente com Microsoft") and page.is_visible("text=Configurar conexão manualmente")
    assert page.is_visible("#azauto") and page.is_hidden("#azmanual")
    page.click("#azmodemanual")
    assert page.is_hidden("#azauto") and page.is_visible("#azmanual")
    page.select_option("#azmanual select[name=provider]", "azure-foundry")
    page.fill("#azmanual input[name=base_url]", "https://meu.services.ai.azure.com")
    page.fill("#azmanual input[name=api_key]", "sim-key-azman-1")
    page.fill("#azmanual input[name=deployments]", "sim-azure-gpt-a, inexistente")
    page.check("#azmanual input[name=use_simulator]")
    page.click("#azmanual button[type=submit]")
    deadline = time.time() + 15
    while "Conectado" not in page.inner_text("#azmsg") and time.time() < deadline:
        time.sleep(0.2)
    t = page.inner_text("#azmsg")
    assert "Conectado" in t and "inexistente (não existe)" in t, t
    page.click("#azmodeauto")
    assert page.is_visible("#azauto") and page.is_hidden("#azmanual")
    page.close()


def test_mave_section_creates_project_and_runs_on_mobile(browser, url):
    import time
    page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    page.goto(url)
    page.fill("#register input[name=email]", "mave@ex.com")
    page.fill("#register input[name=password]", "senha-forte-123")
    page.click("#register button")
    page.wait_for_selector("#app:not([hidden])")
    page.fill("#mvproj input[name=name]", "MAESTRO")
    page.fill("#mvproj input[name=source]", "maestro")
    page.click("#mvproj button[type=submit]")
    page.wait_for_selector("#mvprojects td:has-text('MAESTRO')")
    page.fill("#mvsecret input[name=name]", "EXEMPLO_TOKEN")
    page.fill("#mvsecret input[name=value]", "valor-nao-deve-aparecer")
    page.click("#mvsecret button[type=submit]")
    page.wait_for_selector("#mvsecrets td:has-text('EXEMPLO_TOKEN')")
    assert "valor-nao-deve-aparecer" not in page.content()
    page.fill("#mvrun textarea[name=objective]", "estrutura e segurança")
    page.click("#mvrun button[type=submit]")
    page.wait_for_selector("#mvreport:not([hidden]) h3", timeout=180000)
    txt = page.inner_text("#mvreport")
    assert "APROVADO EM TESTE LOCAL" in txt and "1. análise estática" in txt and "conferência independente: ok" in txt
    assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0
    time.sleep(0)
    page.close()


def test_mave2_report_shows_diagnosis_architecture_and_memory(browser, tmp_path, monkeypatch):
    import subprocess
    # servidor próprio: o compartilhado já recebeu muitos cadastros e o limitador (proteção mantida) recusaria
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    (tmp_path / "dados").mkdir()
    srv = PlatformServer(("127.0.0.1", 0), Maestro(str(tmp_path / "dados")), None)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    proj = tmp_path / "falho"
    (proj / "tests").mkdir(parents=True)
    (proj / "svc.py").write_text("def cfg():\n    return {}['URL']\n")
    (proj / "tests" / "test_svc.py").write_text("from svc import cfg\n\ndef test_1():\n    cfg()\n\ndef test_2():\n    cfg()\n")
    (proj / "pyproject.toml").write_text("[project]\nname='p'\nversion='0'\n[tool.pytest.ini_options]\npythonpath=['.']\n")
    (proj / "web").mkdir()
    (proj / "web" / "app.ts").write_text("import { u } from './util'\nconst m = await import(nome)\n")
    (proj / "web" / "util.ts").write_text("export const u = 1\n")
    (proj / "package.json").write_text('{"dependencies": {"react": "18"}}')
    (proj / "package-lock.json").write_text("{}")
    (proj / "yarn.lock").write_text("")
    subprocess.run("git init -q && git add -A && git -c user.email=a@b -c user.name=t commit -qm i", shell=True, cwd=proj, check=True)
    monkeypatch.setenv("MAESTRO_MAVE_LOCAL_ROOTS", str(tmp_path))
    page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    answer = {"accept": True}
    page.on("dialog", lambda d: d.accept() if answer["accept"] else d.dismiss())
    page.goto(url)
    page.fill("#register input[name=email]", "mave2@ex.com")
    page.fill("#register input[name=password]", "senha-forte-123")
    page.click("#register button")
    page.wait_for_selector("#app:not([hidden])")
    page.fill("#mvproj input[name=name]", "falho")
    page.fill("#mvproj input[name=source]", f"local:{proj}")
    page.check("#mvproj input[name=allow_exec]")
    page.click("#mvproj button[type=submit]")
    page.wait_for_selector("#mvprojects td:has-text('falho')")
    page.fill("#mvrun textarea[name=objective]", "rodar os testes")
    page.click("#mvrun button[type=submit]")
    page.wait_for_selector("#mvreport:not([hidden]) h3", timeout=120000)
    txt = page.inner_text("#mvreport")
    assert "Diagnóstico" in txt and "HIPÓTESE" in txt and "causa comum" in txt and "Arquitetura" in txt and "MAVE 2.0" in txt
    assert "Outras linguagens" in txt and "TypeScript: 2" in txt and "não resolvidas: 1" in txt
    assert "Ecossistemas de dependências" in txt and "travas de gerenciadores JavaScript diferentes" in txt
    page.select_option("#mvkproj", label="falho")
    page.click("#mvkload")
    page.wait_for_selector("#mvknow td:has-text('hipótese')")
    answer["accept"] = False  # cancelar não invalida nada
    page.click("#mvknow button:has-text('Invalidar')")
    page.wait_for_timeout(300)
    assert page.locator("#mvknow td:has-text('obsoleto')").count() == 0
    answer["accept"] = True
    page.click("#mvknow button:has-text('Invalidar')")
    page.wait_for_selector("#mvknow td:has-text('obsoleto')")
    assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0
    page.close()
    srv.shutdown()
    srv.server_close()


@pytest.mark.parametrize("vp", [{"width": 390, "height": 844}, {"width": 820, "height": 1180}, {"width": 1440, "height": 900}],
                         ids=["celular", "tablet", "desktop"])
def test_mave_dashboard_approve_proposal_by_keyboard(browser, tmp_path, monkeypatch, vp):
    """Painel do MAVE: proposta pendente aparece, é aprovada por TECLADO com confirmação e vira execução restrita."""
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
    page = browser.new_page(viewport=vp)
    page.on("dialog", lambda d: d.accept())
    page.goto(url)
    page.fill("#register input[name=email]", "painel@ex.com")
    page.fill("#register input[name=password]", "senha-forte-123")
    page.click("#register button")
    page.wait_for_selector("#app:not([hidden])")
    page.fill("#mvproj input[name=name]", "amplo")
    page.fill("#mvproj input[name=source]", f"local:{proj}")
    page.check("#mvproj input[name=allow_exec]")
    page.check("#mvproj input[name=allow_fix]")
    page.fill("#mvproj input[name=max_fix_files]", "1")
    page.click("#mvproj button[type=submit]")
    page.wait_for_selector("#mvprojects td:has-text('amplo')")
    page.fill("#mvrun textarea[name=objective]", "qualidade e testes")
    page.click("#mvrun button[type=submit]")
    page.wait_for_selector("#mvreport:not([hidden]) h3", timeout=120000)
    page.wait_for_selector("#mvdash:not([aria-busy])")
    page.click("#mvdashload")
    page.wait_for_selector("#mvdash:not([aria-busy]) #mvdashpending td:has-text('qualidade.ruff')")
    pres = page.locator("#mvreport pre")  # saídas longas com rolagem precisam ser focáveis (WCAG 2.1.1, axe)
    assert pres.count() >= 1 and all(pres.nth(i).get_attribute("tabindex") == "0" for i in range(pres.count()))
    assert "PROPOSTAS PENDENTES\n1" in page.inner_text("#mvdashcards").upper()
    btn = page.locator("#mvdashpending button:has-text('Aprovar')")
    btn.focus()
    assert page.evaluate("document.activeElement.textContent") == "Aprovar"  # alcançável e acionável pelo teclado
    page.keyboard.press("Enter")
    page.wait_for_selector("#mvmsg:has-text('só com os arquivos da proposta')")
    page.wait_for_selector("#mvdashdecided td:has-text('aprovar')")
    page.wait_for_selector("#mvreport:has-text('Escopo aprovado')", timeout=120000)
    for _ in range(60):  # a nova execução termina e aparece no painel
        page.click("#mvdashload")
        if "Nenhuma proposta pendente" in page.inner_text("#mvdashpending"):
            break
        page.wait_for_timeout(500)
    assert "Nenhuma proposta pendente" in page.inner_text("#mvdashpending")
    assert "import os" not in (proj / "m0.py").read_text(encoding="utf-8")
    assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0
    page.close()
    srv.shutdown()
    srv.server_close()
