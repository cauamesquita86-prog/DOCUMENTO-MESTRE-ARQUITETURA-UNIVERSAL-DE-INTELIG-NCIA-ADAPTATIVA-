"""AI_EXTERNAL_BRIDGE — três camadas.

1. unidade: configuração, desafio, custo, travas, novas tentativas (sem rede);
2. integração SIMULADA: simulador local em 127.0.0.1 — rotulada SIMULADO, NUNCA prova comunicação real;
3. real: preparada e PULADA por padrão (exige MAESTRO_BRIDGE_LIVE=1, chave no ambiente e teto monetário).
"""

from __future__ import annotations

import json
import os

import pytest

from maestro.__main__ import main
from maestro.bridge import core
from maestro.platform import providers
from maestro.platform.simulator import Simulator

pytestmark = pytest.mark.platform

KEY = "sk-test-NAO-REAL-0123456789abcdef"
# Testes que exercitam o caminho gpt-4o-mini (preços 0,15/0,60) fixam o modelo: o padrão passou a ser
# gpt-6.1-terra, mais caro, e o piso de preço recusaria esses valores (comportamento desejado).
LEGACY = "gpt-4o-mini"


@pytest.fixture(autouse=True)
def _iso(tmp_path, monkeypatch):
    monkeypatch.setenv("MAESTRO_BRIDGE_HOME", str(tmp_path / "bridge"))
    monkeypatch.delenv("MAESTRO_BRIDGE_OPENAI_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("MAESTRO_BRIDGE_MODEL", raising=False)


@pytest.fixture
def no_network(monkeypatch):
    """Qualquer tentativa de rede falha o teste: garante que nada pago sai daqui."""
    def boom(*a, **k):
        raise AssertionError("chamada de rede inesperada")
    monkeypatch.setattr(providers, "_open", boom)


@pytest.fixture
def sim():
    s = Simulator()
    yield s
    s.close()


def sim_cfg(s, model="sim-gpt-a", **kw):
    return core.Config(api_key="sim-bridge", model=model, base_url=s.base_url("openai"), simulated=True, **kw)


# ---------- 1. unidade ----------

@pytest.mark.unit
def test_status_without_key_is_not_configured(no_network):
    r = core.status(core.Config.from_env())
    assert r.states == {"CONFIGURADO": False} and "chave ausente" in r.error and r.reached() == "NENHUM"


@pytest.mark.unit
@pytest.mark.security
@pytest.mark.parametrize("base,msg", [("http://api.openai.com/v1", "TLS"), ("https://proxy.example.com/v1", "não oficial"),
                                      ("https://api.openai.com.evil.io/v1", "não oficial")])
def test_only_official_tls_endpoint_counts_as_real(no_network, base, msg):
    r = core.status(core.Config(api_key=KEY, model=LEGACY, base_url=base))
    assert not r.states["CONFIGURADO"] and msg in r.error


@pytest.mark.unit
@pytest.mark.security
def test_simulated_mode_refuses_remote_hosts(no_network):
    r = core.status(core.Config(api_key="sim-x", base_url="https://api.openai.com/v1", simulated=True))
    assert not r.states["CONFIGURADO"]


@pytest.mark.unit
@pytest.mark.parametrize("field,val", [("max_tokens", 0), ("max_tokens", 65), ("timeout", 31), ("retries", 3)])
def test_hard_limits(no_network, field, val):
    cfg = core.Config(api_key=KEY, model=LEGACY)
    setattr(cfg, field, val)
    assert core.check_config(cfg)


@pytest.mark.unit
def test_challenge_is_unique_and_strict():
    a, b = core.Challenge.new(), core.Challenge.new()
    assert a.nonce != b.nonce and len(a.nonce) == 16
    assert a.check(f"ok: {a.expected}") and a.check(a.expected + ".")
    assert not a.check(b.expected) and not a.check(a.expected + "0") and not a.check("x" + a.expected)
    assert not a.check(f"BRIDGE-{a.nonce}-{a.a + a.b + 1}") and not a.check("")
    assert a.expected not in a.prompt()  # o prompt não entrega a resposta pronta: exige calcular a soma


@pytest.mark.unit
def test_cost_ceiling_and_unknown_model():
    ch = core.Challenge.new()
    cfg = core.Config(api_key=KEY, model=LEGACY, max_tokens=32, retries=2)
    one = core.cost_ceiling(core.Config(api_key=KEY, model=LEGACY, max_tokens=32), ch)
    assert 0 < one < 0.0002 and core.cost_ceiling(cfg, ch) == pytest.approx(3 * one)
    terra = core.cost_ceiling(core.Config(api_key=KEY, max_tokens=32), ch)  # padrão gpt-6.1-terra
    assert one < terra < 0.001
    with pytest.raises(core.BridgeError, match="sem preço"):
        core.cost_ceiling(core.Config(api_key=KEY, model="modelo-x"), ch)
    assert core.cost_ceiling(core.Config(api_key=KEY, model="modelo-x", price_in=1, price_out=1), ch) > 0


@pytest.mark.unit
@pytest.mark.security
def test_real_roundtrip_refusals_send_nothing(no_network):
    cfg = core.Config(api_key=KEY, model=LEGACY)
    with pytest.raises(core.BridgeError, match="limite monetário obrigatório"):
        core.roundtrip_test(cfg, confirm_paid=True)
    cfg.max_usd = 5
    with pytest.raises(core.BridgeError, match="entre 0 e"):
        core.roundtrip_test(cfg, confirm_paid=True)
    cfg.max_usd = 0.01
    with pytest.raises(core.BridgeError, match="--price-in"):  # preço da tabela interna não vale como garantia
        core.roundtrip_test(cfg, confirm_paid=True)
    cfg.price_in, cfg.price_out = 0.15, 0.60
    cfg.max_usd = 1e-9
    with pytest.raises(core.BridgeError, match="excede"):
        core.roundtrip_test(cfg, confirm_paid=True)
    cfg.max_usd = 0.01
    with pytest.raises(core.BridgeError, match="--confirm-paid"):
        core.roundtrip_test(cfg, confirm_paid=False)


@pytest.mark.unit
def test_connect_test_default_makes_no_request(no_network):
    r = core.connect_test(core.Config(api_key=KEY, model=LEGACY))
    assert r.states == {"CONFIGURADO": True} and r.attempts == 0


class _FakeProv:
    def __init__(self, outcomes):
        self.outcomes, self.calls = list(outcomes), 0

    def chat(self, *a, **k):
        self.calls += 1
        o = self.outcomes.pop(0)
        if isinstance(o, Exception):
            raise o
        return o


def _official_reply(ch, text=None, rid="req_abc123", resp="chatcmpl-AbCdEf123456", model="gpt-4o-mini-2024-07-18"):
    return providers.Reply(text if text is not None else ch.expected, 60, 8, model, 0.4, "stop", resp, rid)


def _run_fake(monkeypatch, outcomes, **cfgkw):
    fake = _FakeProv(outcomes)
    monkeypatch.setattr(core, "_provider", lambda cfg: fake)
    seen = {}
    real_new = core.Challenge.new

    def new():
        seen["ch"] = real_new()
        return seen["ch"]
    monkeypatch.setattr(core.Challenge, "new", staticmethod(new))
    cfg = core.Config(api_key=KEY, model=LEGACY, max_usd=0.01, price_in=0.15, price_out=0.60, **cfgkw)
    return fake, cfg, seen


@pytest.mark.unit
def test_real_path_states_with_fake_transport(monkeypatch):
    """Lógica dos quatro estados com transporte FALSO (nenhuma rede): o que a resposta oficial precisa ter."""
    fake, cfg, seen = _run_fake(monkeypatch, [])
    fake.chat = lambda *a, **k: _official_reply(seen["ch"])
    r = core.roundtrip_test(cfg, confirm_paid=True, sleep=lambda s: None)
    assert r.reached() == "ROUNDTRIP VALIDADO" and not r.simulated and r.cost_ceiling_usd > 0
    assert r.response_id.startswith("chatcmpl-") and r.request_id == "req_abc123" and r.cost_estimate_usd > 0


@pytest.mark.unit
@pytest.mark.parametrize("kw", [{"rid": None}, {"resp": None}, {"resp": "resp_xyz"}, {"model": "gpt-4.1-nano"}])
def test_missing_identifiers_block_authenticity(monkeypatch, kw):
    fake, cfg, seen = _run_fake(monkeypatch, [])
    fake.chat = lambda *a, **k: _official_reply(seen["ch"], **kw)
    monkeypatch.setattr(core, "COOLDOWN_S", 0)
    r = core.roundtrip_test(cfg, confirm_paid=True)
    assert not r.states["RESPOSTA AUTÊNTICA"] and not r.states["ROUNDTRIP VALIDADO"] and "identificadores" in r.error


@pytest.mark.unit
def test_retry_only_on_transient(monkeypatch):
    monkeypatch.setattr(core, "COOLDOWN_S", 0)
    e503 = providers.ProviderError("HTTP 503"); e503.status = 503
    fake, cfg, seen = _run_fake(monkeypatch, [providers.RateLimited("429"), e503], retries=2)
    orig = fake.chat

    def chat(*a, **k):
        if fake.outcomes:
            return orig()
        fake.calls += 1
        return _official_reply(seen["ch"])
    fake.chat = chat
    slept = []
    r = core.roundtrip_test(cfg, confirm_paid=True, sleep=slept.append)
    assert r.attempts == 3 and fake.calls == 3 and len(slept) == 2 and r.reached() == "ROUNDTRIP VALIDADO"

    # timeout/502/504: o provedor pode ter processado e cobrado — nunca repetido automaticamente
    for exc in (providers.ProviderTimeout("t"), providers.ProviderError("HTTP 504")):
        if not isinstance(exc, providers.ProviderTimeout):
            exc.status = 504
        f3, c3, _ = _run_fake(monkeypatch, [exc, exc, exc], retries=2)
        r3 = core.roundtrip_test(c3, confirm_paid=True, sleep=lambda s: None)
        assert r3.attempts == 1 and r3.reached() != "ROUNDTRIP VALIDADO"

    e = providers.ProviderError("HTTP 400"); e.status = 400
    fake2, cfg2, _ = _run_fake(monkeypatch, [e, e, e], retries=2)
    r2 = core.roundtrip_test(cfg2, confirm_paid=True, sleep=lambda s: None)
    assert fake2.calls == 1 and r2.reached() == "CONFIGURADO"

    fake3, cfg3, _ = _run_fake(monkeypatch, [providers.AuthError("401 " + KEY)], retries=2)
    r3 = core.roundtrip_test(cfg3, confirm_paid=True, sleep=lambda s: None)
    assert fake3.calls == 1 and KEY not in r3.error and r3.error.startswith("AuthError")


@pytest.mark.unit
@pytest.mark.security
def test_duplicate_protection(monkeypatch):
    fake, cfg, seen = _run_fake(monkeypatch, [])
    fake.chat = lambda *a, **k: _official_reply(seen["ch"])
    assert core.roundtrip_test(cfg, confirm_paid=True).reached() == "ROUNDTRIP VALIDADO"
    with pytest.raises(core.BridgeError, match="duplicidade"):
        core.roundtrip_test(cfg, confirm_paid=True)
    monkeypatch.setattr(core, "COOLDOWN_S", 0)
    (core.home() / "roundtrip.lock").write_text("x")
    with pytest.raises(core.BridgeError, match="em andamento"):
        core.roundtrip_test(cfg, confirm_paid=True)
    assert (core.home() / "roundtrip.lock").exists()  # trava de outra execução não é apagada


@pytest.mark.unit
@pytest.mark.security
def test_evidence_has_no_secret(monkeypatch):
    monkeypatch.setattr(core, "COOLDOWN_S", 0)
    fake, cfg, seen = _run_fake(monkeypatch, [])
    fake.chat = lambda *a, **k: _official_reply(seen["ch"], text=f"{seen['ch'].expected} {KEY}")
    r = core.roundtrip_test(cfg, confirm_paid=True)
    p = core.save(r)
    body = p.read_text()
    assert KEY not in body and json.loads(body)["reached"] == "ROUNDTRIP VALIDADO"
    if os.name == "posix":
        assert (p.stat().st_mode & 0o077) == 0


@pytest.mark.unit
def test_provider_reply_backward_compatible():
    r = providers.Reply("t", 1, 2, "m", 0.1)
    assert r.response_id is None and r.request_id is None and r.raw_finish is None
    assert providers._clean_id("req_1-a.b:c") == "req_1-a.b:c"
    assert providers._clean_id("x\r\nSet-Cookie: a") is None and providers._clean_id(5) is None


# ---------- 2. integração SIMULADA ----------

@pytest.mark.integration
def test_simulated_roundtrip_is_labeled(sim):
    r = core.roundtrip_test(sim_cfg(sim))
    assert r.simulated and r.label.startswith("SIMULADO") and r.reached() == "ROUNDTRIP VALIDADO"
    assert r.response_id.startswith("chatcmpl-sim") and r.request_id.startswith("req_sim")
    assert r.cost_ceiling_usd is None  # simulado não é tarifado nem consome a trava de cooldown


@pytest.mark.integration
def test_simulated_wrong_answer_fails_challenge(sim):
    r = core.roundtrip_test(sim_cfg(sim, model="sim-gpt-b"))
    assert r.states["RESPOSTA AUTÊNTICA"] and not r.states["ROUNDTRIP VALIDADO"] and "desafio" in r.error


@pytest.mark.integration
def test_simulated_connect_and_auth_failure(sim):
    assert core.connect_test(sim_cfg(sim), network=True).states["CONECTADO"]
    bad = sim_cfg(sim)
    bad.api_key = "sim-bad-key"
    r = core.roundtrip_test(bad)
    assert r.error.startswith("AuthError") and r.reached() == "CONFIGURADO" and r.attempts == 1


@pytest.mark.integration
def test_provider_captures_ids_from_simulator(sim):
    p = providers.Provider(providers.PROVIDERS["openai"], "sim-x", base_url=sim.base_url("openai"))
    rep = p.chat("sim-gpt-a", "s", "17 * 23 + 4", max_tokens=16)
    assert "395" in rep.text and rep.response_id.startswith("chatcmpl-") and rep.request_id.startswith("req_")


@pytest.mark.integration
@pytest.mark.ux
def test_cli_end_to_end_simulated(capsys):
    assert main(["ai-bridge", "status"]) == 1
    assert "CONFIGURADO" in capsys.readouterr().out
    assert main(["ai-bridge", "roundtrip-test", "--simulate"]) == 0
    out = capsys.readouterr().out
    assert "SIMULADO — não é comunicação real" in out and "ROUNDTRIP VALIDADO (SIMULADO)" in out
    assert main(["ai-bridge", "report"]) == 0
    out = capsys.readouterr().out
    assert "SIMULADO" in out and "comunicação real NÃO VALIDADA" in out
    assert main(["ai-bridge", "report", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["simulated"] is True


@pytest.mark.integration
@pytest.mark.ux
@pytest.mark.security
def test_cli_real_refusals(monkeypatch, capsys, no_network):
    monkeypatch.setenv("MAESTRO_BRIDGE_OPENAI_KEY", KEY)
    assert main(["ai-bridge", "roundtrip-test"]) == 2
    assert "limite monetário" in capsys.readouterr().out
    assert main(["ai-bridge", "roundtrip-test", "--max-usd", "0.01"]) == 2
    assert "--price-in" in capsys.readouterr().out
    assert main(["ai-bridge", "roundtrip-test", "--max-usd", "0.01", "--price-in", "0.15", "--price-out", "0.6"]) == 2
    assert "abaixo do oficial" in capsys.readouterr().out  # padrão gpt-6.1-terra: 0,15/0,60 fica abaixo do piso
    assert main(["ai-bridge", "roundtrip-test", "--max-usd", "0.01", "--price-in", "1", "--price-out", "5"]) == 2
    assert "--confirm-paid" in capsys.readouterr().out
    assert main(["ai-bridge", "connect-test", "--json"]) == 0
    out = capsys.readouterr().out
    assert KEY not in out and json.loads(out)["states"] == {"CONFIGURADO": True}


# ---------- 3. real (PENDENTE: pulado por padrão) ----------

@pytest.mark.skipif(os.environ.get("MAESTRO_BRIDGE_LIVE") != "1" or not os.environ.get("MAESTRO_BRIDGE_LIVE_KEY")
                    or not os.environ.get("MAESTRO_BRIDGE_LIVE_MAX_USD") or not os.environ.get("MAESTRO_BRIDGE_LIVE_PRICE_IN")
                    or not os.environ.get("MAESTRO_BRIDGE_LIVE_PRICE_OUT"),
                    reason="teste REAL e PAGO: exige MAESTRO_BRIDGE_LIVE=1, MAESTRO_BRIDGE_LIVE_KEY, MAESTRO_BRIDGE_LIVE_MAX_USD "
                           "e MAESTRO_BRIDGE_LIVE_PRICE_IN/OUT conferidos na página oficial")
def test_live_roundtrip_official_openai(monkeypatch):
    monkeypatch.setenv("MAESTRO_BRIDGE_OPENAI_KEY", os.environ["MAESTRO_BRIDGE_LIVE_KEY"])
    cfg = core.Config.from_env(max_usd=float(os.environ["MAESTRO_BRIDGE_LIVE_MAX_USD"]),
                               price_in=float(os.environ["MAESTRO_BRIDGE_LIVE_PRICE_IN"]),
                               price_out=float(os.environ["MAESTRO_BRIDGE_LIVE_PRICE_OUT"]))
    assert core.connect_test(cfg, network=True).states.get("CONECTADO")
    r = core.roundtrip_test(cfg, confirm_paid=True)
    core.save(r)
    assert not r.simulated and r.endpoint_host == core.OFFICIAL_HOST and r.reached() == "ROUNDTRIP VALIDADO", r.error


# ---------- regressões da auditoria do PR #26 ----------

@pytest.mark.regression
@pytest.mark.security
@pytest.mark.parametrize("bad", ["sk-a\nb", "sk a", "x" * 501])
def test_malformed_key_is_not_configured(no_network, monkeypatch, capsys, bad):
    """Antes: chave malformada passava CONFIGURADO e o roundtrip quebrava com traceback."""
    assert not core.status(core.Config(api_key=bad)).states["CONFIGURADO"]
    monkeypatch.setenv("MAESTRO_BRIDGE_OPENAI_KEY", bad)
    assert main(["ai-bridge", "roundtrip-test", "--max-usd", "0.01", "--confirm-paid", "--no-save"]) == 1
    assert "malformada" in capsys.readouterr().out


@pytest.mark.regression
@pytest.mark.parametrize("served,ok", [("gpt-4o-mini", True), ("gpt-4o-mini-2024-07-18", True),
                                       ("gpt-4o-mini-extra-x", True), ("gpt-4o-minimax", False), ("gpt-4o", False)])
def test_served_model_must_match_family(monkeypatch, served, ok):
    """Antes: startswith puro aceitava 'gpt-4o-minimax' para 'gpt-4o-mini'."""
    monkeypatch.setattr(core, "COOLDOWN_S", 0)
    fake, cfg, seen = _run_fake(monkeypatch, [])
    fake.chat = lambda *a, **k: _official_reply(seen["ch"], model=served)
    assert core.roundtrip_test(cfg, confirm_paid=True).states["RESPOSTA AUTÊNTICA"] is ok


@pytest.mark.regression
@pytest.mark.security
def test_cooldown_holds_even_if_call_aborts(monkeypatch):
    """Antes: uma exceção não prevista no meio da chamada pulava o registro do cooldown (possível cobrança repetida)."""
    fake, cfg, seen = _run_fake(monkeypatch, [])

    def abort(*a, **k):
        raise RuntimeError("abortado no meio da chamada")
    fake.chat = abort
    with pytest.raises(RuntimeError, match="abortado"):
        core.roundtrip_test(cfg, confirm_paid=True)
    assert not (core.home() / "roundtrip.lock").exists()
    with pytest.raises(core.BridgeError, match="duplicidade"):
        core.roundtrip_test(cfg, confirm_paid=True)


@pytest.mark.regression
@pytest.mark.security
@pytest.mark.parametrize("code", [301, 302, 307, 308])
def test_provider_never_follows_redirect_with_credential(code):
    """Antes: urllib seguia o redirecionamento e repassava 'Authorization: Bearer <chave>' ao outro host."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    seen = []

    class Other(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            seen.append(self.headers.get("authorization"))
            self.send_response(200); self.end_headers(); self.wfile.write(b'{"data": []}')
        do_POST = do_GET

    other = HTTPServer(("127.0.0.1", 0), Other)
    threading.Thread(target=other.serve_forever, daemon=True).start()

    class Redir(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            # lê o corpo antes de responder: no Windows, responder com corpo não lido reinicia a conexão
            self.rfile.read(int(self.headers.get("content-length", 0) or 0))
            self.send_response(code); self.send_header("location", f"http://localhost:{other.server_address[1]}/v1/models")
            self.send_header("content-length", "0"); self.end_headers()
        do_POST = do_GET

    red = HTTPServer(("127.0.0.1", 0), Redir)
    threading.Thread(target=red.serve_forever, daemon=True).start()
    try:
        p = providers.Provider(providers.PROVIDERS["openai"], KEY, base_url=f"http://127.0.0.1:{red.server_address[1]}/v1")
        with pytest.raises(providers.ProviderError, match=f"HTTP {code}") as ei:
            p.list_models(timeout=5)
        assert KEY not in str(ei.value)
        with pytest.raises(providers.ProviderError, match=f"HTTP {code}"):
            p.chat("gpt-4o-mini", "s", "p", max_tokens=4, timeout=5)
        assert seen == []
    finally:
        for s in (red, other):
            s.shutdown(); s.server_close()


# ---------- regressões da auditoria forense do PR #26 ----------

@pytest.mark.regression
@pytest.mark.security
def test_external_text_cannot_inject_terminal_sequences(monkeypatch):
    """Antes: ESC/OSC vindos da resposta externa chegavam ao terminal e à evidência."""
    monkeypatch.setattr(core, "COOLDOWN_S", 0)
    fake, cfg, seen = _run_fake(monkeypatch, [])
    fake.chat = lambda *a, **k: _official_reply(seen["ch"], text=seen["ch"].expected + "\x1b[2J\x1b]0;X\x07\r",
                                                model="gpt-4o-mini-2024\x1b[31m")
    cfg.price_in = cfg.price_out = 1.0
    r = core.roundtrip_test(cfg, confirm_paid=True)
    for v in (r.reply_excerpt, r.served_model or ""):
        assert not any(ord(c) < 32 or ord(c) == 127 for c in v)
    assert not r.states["RESPOSTA AUTÊNTICA"]  # modelo com caractere de controle não é aceito


@pytest.mark.regression
@pytest.mark.security
def test_provider_error_detail_is_sanitized(monkeypatch):
    monkeypatch.setattr(core, "COOLDOWN_S", 0)
    fake, cfg, _ = _run_fake(monkeypatch, [providers.ProviderError("HTTP 400 \x1b]8;;evil\x07 " + KEY)])
    cfg.price_in = cfg.price_out = 1.0
    r = core.roundtrip_test(cfg, confirm_paid=True)
    assert KEY not in r.error and "\x1b" not in r.error and "\x07" not in r.error


@pytest.mark.regression
@pytest.mark.security
def test_real_run_requires_explicitly_confirmed_prices(no_network):
    """Antes: a tabela interna (não verificada) era usada como garantia do teto de custo."""
    cfg = core.Config(api_key=KEY, model=LEGACY, max_usd=0.01)
    with pytest.raises(core.BridgeError, match="--price-in"):
        core.roundtrip_test(cfg, confirm_paid=True)
    cfg.price_in, cfg.price_out = -1.0, 1.0
    with pytest.raises(core.BridgeError, match="preço"):
        core.roundtrip_test(cfg, confirm_paid=True)


@pytest.mark.regression
def test_stale_lock_is_reclaimed_but_fresh_lock_blocks(monkeypatch):
    """Antes: uma trava deixada por processo morto bloqueava para sempre."""
    import time as _t
    monkeypatch.setattr(core, "COOLDOWN_S", 0)
    fake, cfg, seen = _run_fake(monkeypatch, [])
    fake.chat = lambda *a, **k: _official_reply(seen["ch"])
    cfg.price_in = cfg.price_out = 1.0
    core.home().mkdir(parents=True, exist_ok=True)
    lk = core.home() / "roundtrip.lock"
    lk.write_text("")
    with pytest.raises(core.BridgeError, match="em andamento"):
        core.roundtrip_test(cfg, confirm_paid=True)
    old = _t.time() - core.STALE_LOCK_S - 5
    os.utime(lk, (old, old))
    assert core.roundtrip_test(cfg, confirm_paid=True).reached() == "ROUNDTRIP VALIDADO"
    assert not lk.exists()


@pytest.mark.regression
def test_evidence_is_never_overwritten_and_identifies_code(monkeypatch):
    r = core.status(core.Config(api_key=KEY, model=LEGACY))
    paths = {core.save(r) for _ in range(30)}
    assert len(paths) == 30
    data = json.loads(next(iter(paths)).read_text())
    assert data["schema"] == 1 and data["maestro_version"] and "reached" in data


@pytest.mark.regression
@pytest.mark.security
@pytest.mark.parametrize("location", [None, "/v1/other", "http://127.0.0.1:{port}/v1/x"])
def test_redirect_same_host_or_without_location_is_refused(location):
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    hits = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.rfile.read(int(self.headers.get("content-length", 0) or 0))
            if self.path.startswith("/v1/models"):
                self.send_response(302)
                if location:
                    self.send_header("location", location.format(port=self.server.server_address[1]))
                self.send_header("content-length", "0"); self.end_headers()
            else:
                hits.append(self.headers.get("authorization"))
                self.send_response(200); self.end_headers(); self.wfile.write(b'{"data": []}')
        do_POST = do_GET

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        p = providers.Provider(providers.PROVIDERS["openai"], KEY, base_url=f"http://127.0.0.1:{srv.server_address[1]}/v1")
        with pytest.raises(providers.ProviderError, match="HTTP 302"):
            p.list_models(timeout=5)
        assert hits == []
    finally:
        srv.shutdown(); srv.server_close()


@pytest.mark.regression
@pytest.mark.security
def test_authenticity_rechecks_official_host(monkeypatch):
    """Defesa em profundidade: mesmo que a configuração deixasse passar outro host, não há RESPOSTA AUTÊNTICA real."""
    monkeypatch.setattr(core, "COOLDOWN_S", 0)
    monkeypatch.setattr(core, "check_config", lambda cfg: [])
    fake, cfg, seen = _run_fake(monkeypatch, [])
    fake.chat = lambda *a, **k: _official_reply(seen["ch"])
    cfg.base_url = "https://api.openai.com.evil.io/v1"
    r = core.roundtrip_test(cfg, confirm_paid=True)
    assert not r.states["RESPOSTA AUTÊNTICA"] and not r.states["ROUNDTRIP VALIDADO"]


@pytest.mark.regression
def test_evidence_name_collision_refuses_instead_of_overwriting(monkeypatch):
    monkeypatch.setattr(core.secrets, "token_hex", lambda n: "0" * (2 * n))
    r = core.status(core.Config(api_key=KEY, model=LEGACY))
    p = core.save(r)
    before = p.read_text()
    with pytest.raises(FileExistsError):
        core.save(r)
    assert p.read_text() == before


# --- Preços oficiais (consultados em core.PRICES_CHECKED_AT) -------------------------------------------------


def test_official_price_table_maps_each_model_to_its_own_prices():
    # Valores conferidos em https://developers.openai.com/api/docs/pricing.md em 2026-12-04 (Standard, entrada/saída).
    assert core.PRICES_CHECKED_AT == "2026-12-04"
    assert core.PRICES == {"gpt-6.1-terra": (1.00, 5.00), "gpt-4o-mini": (0.15, 0.60), "gpt-4.1-mini": (0.40, 1.60)}
    assert core.DEFAULT_MODEL == "gpt-6.1-terra"
    assert core.PRICES[core.DEFAULT_MODEL] == (1.00, 5.00)
    # o padrão não pode ser um modelo descontinuado ou desligado
    assert core.MODEL_STATUS[core.DEFAULT_MODEL] not in ("deprecated", "shut down")
    for m, (pin, pout) in core.PRICES.items():
        assert 0 < pin < pout, m  # saída sempre mais cara que entrada nestes modelos: pega troca de colunas


def test_shut_down_model_is_refused_in_real_mode_and_has_no_price():
    assert core.MODEL_STATUS["gpt-4.1-nano"] == "shut down"
    assert "gpt-4.1-nano" not in core.PRICES
    errs = core.check_config(core.Config(api_key=KEY, model="gpt-4.1-nano"))
    assert any("shut down" in e for e in errs)
    assert not core.check_config(core.Config(api_key=KEY, model="gpt-4o-mini"))


@pytest.mark.parametrize("pin,pout", [(0.10, 0.60), (0.15, 0.40), (0.40, 1.60 - 1e-9)])
def test_price_below_official_floor_is_refused_before_sending(pin, pout, monkeypatch, tmp_path):
    monkeypatch.setenv("MAESTRO_BRIDGE_HOME", str(tmp_path))
    model = "gpt-4.1-mini" if pin == 0.40 else "gpt-4o-mini"
    cfg = core.Config(api_key=KEY, model=model, max_usd=0.01, price_in=pin, price_out=pout)
    with pytest.raises(core.BridgeError, match="abaixo do oficial"):
        core.roundtrip_test(cfg, confirm_paid=True)
    assert not (tmp_path / "roundtrip.lock").exists()


def test_other_models_price_is_not_accepted_as_floor_for_a_cheaper_model(monkeypatch, tmp_path):
    # gpt-4.1-mini custa mais; usar os preços de gpt-4o-mini nele é associação errada e deve ser recusado.
    monkeypatch.setenv("MAESTRO_BRIDGE_HOME", str(tmp_path))
    cfg = core.Config(api_key=KEY, model="gpt-4.1-mini", max_usd=0.01, price_in=0.15, price_out=0.60)
    with pytest.raises(core.BridgeError, match="abaixo do oficial"):
        core.roundtrip_test(cfg, confirm_paid=True)


@pytest.mark.unit
@pytest.mark.parametrize("make,state", [
    (lambda: providers.ProviderTimeout("t"), "possibly_billed"),
    (lambda: providers.ProviderError("fluxo interrompido: ConnectionResetError"), "possibly_billed"),
    (lambda: providers.ProviderError("x respondeu HTTP 500. y"), "possibly_billed"),
    (lambda: providers.ProviderError("x respondeu HTTP 400. y"), "not_executed"),
    (lambda: providers.AuthError("401"), "not_executed"),
])
def test_bridge_cost_state_never_zero_when_unknown(monkeypatch, make, state):
    monkeypatch.setattr(core, "COOLDOWN_S", 0)
    fake, cfg, _ = _run_fake(monkeypatch, [make()])
    r = core.roundtrip_test(cfg, confirm_paid=True, sleep=lambda s: None)
    assert r.cost_state == state
    if state == "possibly_billed":
        assert r.cost_estimate_usd == r.cost_ceiling_usd > 0


@pytest.mark.unit
@pytest.mark.parametrize("tin,tout", [(float("nan"), 8), (-5, 8), (60, float("inf")), (None, 8), ("60", 8)])
def test_bridge_invalid_usage_is_not_confirmed_cost(monkeypatch, tin, tout):
    monkeypatch.setattr(core, "COOLDOWN_S", 0)
    fake, cfg, seen = _run_fake(monkeypatch, [])
    fake.chat = lambda *a, **k: providers.Reply(seen["ch"].expected, tin, tout, "gpt-4o-mini-2024-07-18", 0.4, "stop",
                                                "chatcmpl-AbCdEf123456", "req_abc")
    r = core.roundtrip_test(cfg, confirm_paid=True, sleep=lambda s: None)
    assert r.cost_state == "possibly_billed" and r.cost_estimate_usd == r.cost_ceiling_usd > 0
    assert r.tokens_in is None or r.tokens_out is None


@pytest.mark.unit
def test_bridge_valid_usage_is_confirmed(monkeypatch):
    monkeypatch.setattr(core, "COOLDOWN_S", 0)
    fake, cfg, seen = _run_fake(monkeypatch, [])
    fake.chat = lambda *a, **k: _official_reply(seen["ch"])
    r = core.roundtrip_test(cfg, confirm_paid=True, sleep=lambda s: None)
    assert r.cost_state == "confirmed" and 0 < r.cost_estimate_usd <= r.cost_ceiling_usd
