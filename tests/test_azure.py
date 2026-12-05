"""Integração Microsoft Azure (Azure OpenAI e Azure AI Foundry) — contra simuladores locais (não é validação real)."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

import pytest

pytest.importorskip("cryptography")
from maestro.platform import azure, orchestrator  # noqa: E402
from maestro.platform import router as rt  # noqa: E402
from maestro.platform.orchestrator import PlatformError  # noqa: E402
from maestro.platform.providers import PROVIDERS, Provider, ProviderError, azure_endpoint  # noqa: E402
from maestro.platform.services import Maestro  # noqa: E402
from maestro.platform.simulator import Simulator  # noqa: E402

SUB = "/subscriptions/0000-sub"
ACC = f"{SUB}/resourceGroups/rg/providers/Microsoft.CognitiveServices/accounts/meu-recurso"


class FakeMicrosoft(BaseHTTPRequestHandler):
    """Login do Entra ID (código de dispositivo) + Azure Resource Manager, no formato oficial."""
    polls = 0
    revoked = False
    extra: list = []  # implantações adicionadas depois (atualização de catálogo)

    def log_message(self, *a):
        pass

    def _j(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(int(self.headers.get("content-length", 0))).decode()).items()}
        if self.path.endswith("/devicecode"):
            assert form["scope"] == azure.ARM_SCOPE and form["client_id"] == "app-teste"
            return self._j(200, {"device_code": "DEV-123", "user_code": "ABCD-EFGH", "verification_uri": "https://microsoft.com/devicelogin",
                                 "expires_in": 900, "interval": 1})
        if self.path.endswith("/token"):
            g = form["grant_type"]
            if g.endswith("device_code"):
                FakeMicrosoft.polls += 1
                if FakeMicrosoft.polls < 2:
                    return self._j(400, {"error": "authorization_pending"})
                return self._j(200, {"access_token": "AT-ARM-1", "refresh_token": "RT-SEGREDO-1", "expires_in": 3600})
            if g == "refresh_token":
                if FakeMicrosoft.revoked:
                    return self._j(400, {"error": "invalid_grant", "error_description": "AADSTS70008: token revogado"})
                return self._j(200, {"access_token": "AT-ARM-2", "refresh_token": "RT-SEGREDO-2"})
            if g == "client_credentials":
                assert form.get("client_assertion") == "OIDC-GH" and form["scope"] == azure.COGNITIVE_SCOPE
                return self._j(200, {"access_token": "AT-COG"})
        if self.path == f"{ACC}/listKeys?api-version={azure.API_COG}":
            assert self.headers["authorization"] == "Bearer AT-ARM-2"
            return self._j(200, {"key1": "sim-key-azure-LISTKEYS", "key2": "x"})
        return self._j(404, {"error": {"code": "NotFound", "message": self.path}})

    def do_GET(self):
        if self.headers.get("authorization") not in ("Bearer AT-ARM-1", "Bearer AT-ARM-2"):
            return self._j(401, {"error": {"code": "InvalidAuthenticationToken", "message": "token"}})
        if self.path.startswith("/subscriptions?"):
            return self._j(200, {"value": [{"subscriptionId": "0000-sub", "displayName": "Assinatura teste", "state": "Enabled"}]})
        if "/providers/Microsoft.CognitiveServices/accounts?" in self.path:
            return self._j(200, {"value": [
                {"id": ACC, "name": "meu-recurso", "kind": "AIServices", "location": "eastus",
                 "properties": {"endpoints": {"OpenAI Language Model Instance API": "https://meu-recurso.openai.azure.com/",
                                              "Azure AI Model Inference API": "https://meu-recurso.services.ai.azure.com/"}}},
                {"id": f"{SUB}/x/accounts/visao", "name": "visao", "kind": "ComputerVision", "properties": {}}]})
        if self.path.startswith(f"{ACC}/deployments?"):
            return self._j(200, {"value": [
                {"name": "sim-azure-gpt-a", "sku": {"name": "Standard", "capacity": 10},
                 "properties": {"provisioningState": "Succeeded", "model": {"format": "OpenAI", "name": "gpt-4o-mini", "version": "2024-07-18"}}},
                {"name": "quebrada", "properties": {"provisioningState": "Failed", "model": {"format": "OpenAI", "name": "gpt-4o"}}},
                *FakeMicrosoft.extra]})
        return self._j(404, {"error": {"code": "NotFound", "message": self.path}})


@pytest.fixture(scope="module")
def sim():
    s = Simulator()
    yield s
    s.close()


@pytest.fixture()
def ms(monkeypatch):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeMicrosoft)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    monkeypatch.setattr(azure, "ARM", base)
    monkeypatch.setattr(azure, "LOGIN", base)
    FakeMicrosoft.polls, FakeMicrosoft.revoked, FakeMicrosoft.extra = 0, False, []
    yield base
    srv.shutdown()
    srv.server_close()


@pytest.fixture()
def m(tmp_path, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    return Maestro(str(tmp_path))


def test_endpoint_validation_no_ip_no_port_official_domains_only():
    assert azure_endpoint("https://Meu-Rec.openai.azure.com/") == "https://meu-rec.openai.azure.com"
    assert azure_endpoint("https://x.services.ai.azure.com/models") == "https://x.services.ai.azure.com"
    for bad in ("https://10.0.0.1", "http://x.openai.azure.com", "https://x.openai.azure.com:444", "https://evil.com",
                "https://x.openai.azure.com.evil.com", "https://user@x.openai.azure.com", ""):
        with pytest.raises(ProviderError):
            azure_endpoint(bad)


def test_azure_openai_and_foundry_protocols(sim):
    a = Provider(PROVIDERS["azure-openai"], "sim-key-az-0001", sim.base_url("azure-openai"))
    assert [x.id for x in a.list_models()] == ["sim-azure-gpt-a", "sim-azure-gpt-b"]
    assert "42" in a.chat("sim-azure-gpt-a", "s", "6 * 7").text  # implantação na URL, sem "model" no corpo
    parts = []
    assert "42" in a.chat_stream("sim-azure-gpt-a", "s", "6 * 7", parts.append).text and len(parts) > 1
    f = Provider(PROVIDERS["azure-foundry"], "sim-key-az-0002", sim.base_url("azure-foundry"))
    assert f.list_models() == []  # recurso multi-modelo: sem listagem no plano de dados (mas chave aceita)
    assert "42" in f.chat("sim-azure-gpt-a", "s", "6 * 7").text  # implantação no corpo
    with pytest.raises(ProviderError) as e:
        a.chat("inexistente", "s", "oi")
    assert e.value.status == 404
    assert Provider(PROVIDERS["azure-openai"], "entra:" + "x" * 1500, "https://a.openai.azure.com")._h() == {
        "authorization": "Bearer " + "x" * 1500}


def test_connect_by_key_with_manual_deployments_and_routing_parallel(m, sim):
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    with pytest.raises(PlatformError, match="sem IP"):
        m.connect(uid, "azure-openai", "x", "chave-qualquer-1", "https://10.1.2.3")
    with pytest.raises(PlatformError, match="só valem para Azure"):
        m.connect(uid, "openai", "x", "sim-key-aaaaaa", sim.base_url("openai"), trusted_base=True, deployments="a")
    a = m.connect(uid, "azure-openai", "aoai", "sim-key-az-0001", sim.base_url("azure-openai"), trusted_base=True)
    f = m.connect(uid, "azure-foundry", "fdy", "sim-key-az-0002", sim.base_url("azure-foundry"), trusted_base=True,
                  deployments="sim-azure-gpt-b")
    o = m.connect(uid, "openai", "oai", "sim-key-aaaaaa", sim.base_url("openai"), trusted_base=True)
    assert a["status"] == f["status"] == "conectada" and [x["id"] for x in f["models"]] == ["sim-azure-gpt-b"]
    assert "informada por você" in f["models"][0]["source"]
    bad = m.connect(uid, "azure-openai", "ruim", "sim-bad-key-1", sim.base_url("azure-openai"), trusted_base=True)
    assert bad["status"] == "credencial recusada" and "sim-bad" not in bad["status_detail"]
    m.set_price(uid, "azure-openai", "sim-azure-gpt-a", 1.0, 2.0)
    T = [{"credential_id": a["id"], "model": "sim-azure-gpt-a"}, {"credential_id": f["id"], "model": "sim-azure-gpt-b"},
         {"credential_id": o["id"], "model": "sim-gpt-a"}]
    r = m.run(uid, {"mode": "consolidate", "prompt": "6 * 7", "targets": T, "consolidator": T[0], "confirm_unknown_cost": True})
    assert all(s["status"] == "ok" for s in r["steps"]) and r["consolidated"]["status"] == "ok" and r["comparison"]
    assert r["steps"][0]["cost_usd"] is not None  # custo com preço cadastrado para a implantação Azure
    provs = {x["provider"] for x in m.route(uid, {"strategy": "balanced"})["ranking"]}
    assert {"azure-openai", "azure-foundry", "openai"} <= provs  # roteador enxerga o Azure como os demais
    m.set_budget(uid, 1e-9, None, None, False)
    with pytest.raises(PlatformError, match="orçamento"):
        m.run(uid, {"mode": "single", "prompt": "6 * 7", "targets": T[:1]})
    other = m.store.create_user("b@x.io", "senha-forte-123")
    with pytest.raises(PlatformError):
        m.run(other, {"mode": "single", "prompt": "oi", "targets": T[:1], "confirm_unknown_cost": True})  # isolamento


def test_microsoft_login_discovery_connect_refresh_and_revocation(m, sim, ms, monkeypatch):
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    monkeypatch.delenv("MAESTRO_AZURE_CLIENT_ID", raising=False)
    assert m.azure_status(uid)["login_available"] is False
    with pytest.raises(PlatformError, match="MAESTRO_AZURE_CLIENT_ID"):
        m.azure_device_start(uid)
    monkeypatch.setenv("MAESTRO_AZURE_CLIENT_ID", "app-teste")
    st = m.azure_device_start(uid)
    assert st["user_code"] == "ABCD-EFGH" and "devicelogin" in st["verification_uri"]
    assert m.azure_device_poll(uid) == {"state": "aguardando"}
    assert m.azure_device_poll(uid) == {"state": "conectado"}
    row = m.store.q("SELECT secret FROM azure_links WHERE user_id=?", (uid,))[0]
    assert b"RT-SEGREDO" not in bytes(row["secret"])  # token de renovação cifrado no cofre
    res = m.azure_discover(uid)
    assert [r["name"] for r in res] == ["meu-recurso"]  # recurso de visão ignorado
    assert set(res[0]["endpoints"]) == {"azure-openai", "azure-foundry"}
    assert {d["name"]: d["state"] for d in res[0]["deployments"]} == {"sim-azure-gpt-a": "Succeeded", "quebrada": "Failed"}
    assert "RT-SEGREDO" not in json.dumps(res) and "AT-ARM" not in json.dumps(res)
    monkeypatch.setattr(orchestrator, "azure_endpoint", lambda u: sim.base_url("azure-openai"))  # endpoint → simulador
    c = m.azure_connect(uid, ACC, "azure-openai")
    assert c["status"] == "conectada" and c["label"] == "meu-recurso"
    assert "quebrada" not in [x["id"] for x in c["models"]]  # implantação com falha não entra
    acts = [a["action"] for a in m.ops_status(uid)["audit"]]
    assert {"azure.login_start", "azure.linked", "azure.discover", "azure.connect"} <= set(acts)
    FakeMicrosoft.revoked = True
    with pytest.raises(PlatformError, match="revogado"):
        m.azure_discover(uid)
    m.azure_unlink(uid)
    assert m.azure_status(uid)["linked"] is False and not m.store.q("SELECT 1 FROM azure_links")
    with pytest.raises(PlatformError, match="não conectada"):
        m.azure_discover(uid)


def test_github_oidc_federation_without_stored_secret(ms, monkeypatch):
    class GH(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            assert "audience=api://AzureADTokenExchange" in self.path and self.headers["authorization"] == "Bearer REQ"
            b = b'{"value": "OIDC-GH"}'
            self.send_response(200)
            self.send_header("content-length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
    s = ThreadingHTTPServer(("127.0.0.1", 0), GH)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_URL", f"http://127.0.0.1:{s.server_address[1]}/token?x=1")
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "REQ")
    tok = azure.client_token("tenant", "app", azure.COGNITIVE_SCOPE, assertion=azure.github_oidc_token())
    assert tok == "AT-COG"
    s.shutdown()
    monkeypatch.delenv("ACTIONS_ID_TOKEN_REQUEST_URL")
    with pytest.raises(azure.AzureError, match="id-token: write"):
        azure.github_oidc_token()


def test_router_treats_azure_deployments_by_their_own_stats():
    c = lambda p, mo, n, ok, cost: {"credential_id": 1, "credential": "c", "provider": p, "model": mo,  # noqa: E731
                                    "credential_status": "conectada", "stats": {"calls": n, "ok": ok, "mean_cost": cost,
                                                                                "mean_latency": 1.0}, "prefs": {}}
    r = rt.rank([c("azure-openai", "dep-a", 10, 10, 0.001), c("openai", "gpt", 10, 5, 0.001)], "reliable")
    assert r["ranking"][0]["provider"] == "azure-openai"
    time.sleep(0)


# -- modalidade MANUAL ---------------------------------------------------------------------------------
def test_manual_mode_validates_each_informed_deployment(m, sim):
    uid = m.store.create_user("man@x.io", "senha-forte-123")
    c = m.connect(uid, "azure-foundry", "fdy", "sim-key-az-0009", sim.base_url("azure-foundry"), trusted_base=True,
                  deployments="sim-azure-gpt-a, inexistente", verify=True)
    assert c["status"] == "conectada" and [x["id"] for x in c["models"]] == ["sim-azure-gpt-a"]
    assert "verificada" in c["models"][0]["source"] and "inexistente (não existe)" in c["status_detail"]
    allbad = m.connect(uid, "azure-foundry", "x", "sim-key-az-0009", sim.base_url("azure-foundry"), trusted_base=True,
                       deployments="nada", verify=True)
    assert allbad["status"] == "falha de conexão" and allbad["models"] == [] and "nada" in allbad["status_detail"]
    badkey = m.connect(uid, "azure-foundry", "y", "sim-bad-key-AZ99", sim.base_url("azure-foundry"), trusted_base=True,
                       deployments="sim-azure-gpt-a", verify=True)
    assert badkey["status"] == "credencial recusada" and "sim-bad" not in badkey["status_detail"]
    r = m.run(uid, {"mode": "single", "prompt": "6 * 7", "confirm_unknown_cost": True,
                    "targets": [{"credential_id": c["id"], "model": "sim-azure-gpt-a"}]})
    assert r["steps"][0]["status"] == "ok" and "42" in r["steps"][0]["text"]  # inferência pela conexão manual
    with pytest.raises(PlatformError, match="sem IP"):
        m.connect(uid, "azure-foundry", "z", "sim-key-az-0009", "https://192.168.0.10", deployments="a", verify=True)
    assert not m.azure_status(uid)["linked"]  # manual não cria vínculo Microsoft nem guarda tokens


# -- modalidade AUTOMÁTICA: catálogo atualizado a cada descoberta ---------------------------------------
def test_automatic_mode_catalog_refresh_adds_and_removes(m, sim, ms, monkeypatch):
    uid = m.store.create_user("auto@x.io", "senha-forte-123")
    monkeypatch.setenv("MAESTRO_AZURE_CLIENT_ID", "app-teste")
    m.azure_device_start(uid)
    m.azure_device_poll(uid)
    m.azure_device_poll(uid)
    monkeypatch.setattr(orchestrator, "azure_endpoint", lambda u: sim.base_url("azure-openai"))
    c = m.azure_connect(uid, ACC, "azure-openai")
    ids = [x["id"] for x in c["models"]]
    assert "sim-azure-gpt-a" in ids and "quebrada" not in ids
    r = m.run(uid, {"mode": "single", "prompt": "6 * 7", "confirm_unknown_cost": True,
                    "targets": [{"credential_id": c["id"], "model": "sim-azure-gpt-a"}]})
    assert "42" in r["steps"][0]["text"]  # inferência pela conexão automática
    # sincronização compara o endereço do recurso: aponta a conexão para o endereço oficial descoberto
    m.store.x("UPDATE credentials SET base_url=? WHERE id=?", ("https://meu-recurso.openai.azure.com", c["id"]))
    monkeypatch.setattr(orchestrator, "azure_endpoint", azure_endpoint)
    FakeMicrosoft.extra = [{"name": "nova-implantacao", "properties": {"provisioningState": "Succeeded",
                                                                       "model": {"format": "OpenAI", "name": "gpt-4.1-mini"}}}]
    res = m.azure_discover(uid)
    assert res[0]["connected"] == [c["id"]]
    cur = [x["id"] for x in m.credentials(uid)[0]["models"]]
    assert cur == ["nova-implantacao", "sim-azure-gpt-a"]
    FakeMicrosoft.extra = []
    m.azure_discover(uid)
    assert [x["id"] for x in m.credentials(uid)[0]["models"]] == ["sim-azure-gpt-a"]  # removida sai do catálogo
    other = m.store.create_user("outro@x.io", "senha-forte-123")
    with pytest.raises(PlatformError, match="não conectada"):
        m.azure_discover(other)  # vínculo Microsoft é por usuário
    # reconectar (atualizar permissões) substitui o vínculo sem duplicar
    m.azure_device_start(uid)
    FakeMicrosoft.polls = 5
    assert m.azure_device_poll(uid) == {"state": "conectado"}
    assert len(m.store.q("SELECT 1 FROM azure_links WHERE user_id=?", (uid,))) == 1


def test_manual_verify_calls_are_capped_and_audited(m, sim):  # N-25
    from maestro.platform.orchestrator import MAX_VERIFY_CALLS
    uid = m.store.create_user("ver@x.io", "senha-forte-123")
    many = ", ".join(f"d{i}" for i in range(MAX_VERIFY_CALLS + 1))
    with pytest.raises(PlatformError, match="limitada"):
        m.connect(uid, "azure-foundry", "v", "sim-key-az-0009", sim.base_url("azure-foundry"), trusted_base=True,
                  deployments=many, verify=True)
    m.connect(uid, "azure-foundry", "w", "sim-key-az-0009", sim.base_url("azure-foundry"), trusted_base=True,
              deployments="sim-azure-gpt-a, inexistente", verify=True)
    rows = m.store.q("SELECT detail FROM audit WHERE user_id = ? AND action = 'credential.verify_call'", (uid,))
    assert len(rows) == 2 and all("desconhecido" in r["detail"] for r in rows)


# -- contrato: max_tokens x max_completion_tokens (Azure OpenAI) -------------------------------------------------
class _AzureReasoningStub(BaseHTTPRequestHandler):
    """Imita o contrato documentado: implantação de modelo de raciocínio recusa max_tokens com HTTP 400."""
    seen: list = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).seen.append((self.path.split("/")[3], sorted(k for k in body if "tokens" in k)))
        if "o-dep" in self.path and "max_tokens" in body:
            out, code = {"error": {"code": "unsupported_parameter", "param": "max_tokens", "message": "Unsupported "
                         "parameter: 'max_tokens' is not supported with this model. Use 'max_completion_tokens' instead."}}, 400
        else:
            out, code = {"id": "x", "model": "m", "choices": [{"message": {"content": "OK"}, "finish_reason": "stop"}],
                         "usage": {"prompt_tokens": 3, "completion_tokens": 1}}, 200
        raw = json.dumps(out).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def test_azure_reasoning_deployment_gets_max_completion_tokens_once_then_remembered(monkeypatch):
    from maestro.platform import providers as pv
    monkeypatch.setattr(pv, "_AZURE_MCT", set())
    _AzureReasoningStub.seen = []
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _AzureReasoningStub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        p = Provider(PROVIDERS["azure-openai"], "sim-key-az-0009", f"http://127.0.0.1:{srv.server_address[1]}")
        assert p.chat("o-dep", "s", "p", max_tokens=5).text == "OK"
        assert p.chat("o-dep", "s", "p", max_tokens=5).text == "OK"   # memorizado: sem nova recusa
        assert p.chat("gpt-dep", "s", "p", max_tokens=5).text == "OK"  # outra implantação: segue max_tokens
        assert _AzureReasoningStub.seen == [("o-dep", ["max_tokens"]), ("o-dep", ["max_completion_tokens"]),
                                            ("o-dep", ["max_completion_tokens"]), ("gpt-dep", ["max_tokens"])]
    finally:
        srv.shutdown()
        srv.server_close()


def test_azure_other_400_is_not_retried(monkeypatch):
    from maestro.platform import providers as pv
    monkeypatch.setattr(pv, "_AZURE_MCT", set())
    calls = []

    def fake(*a, **k):
        calls.append(1)
        e = ProviderError("HTTP 400 content_filter")
        e.status = 400
        raise e
    p = Provider(PROVIDERS["azure-openai"], "sim-key-az-0009", "http://127.0.0.1:9")
    with pytest.raises(ProviderError):
        p._send_chat(fake, "d", {"max_tokens": 5}, 5)
    assert calls == [1]
