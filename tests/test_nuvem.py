"""Operação em nuvem/celular: painel de Operação, script do Actions para provedores e partida no Codespaces."""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

import pytest

pytest.importorskip("cryptography")
from maestro.platform.services import Maestro  # noqa: E402
from maestro.platform.simulator import Simulator  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="module")
def sim():
    s = Simulator()
    yield s
    s.close()


def test_ops_status_health_alerts_and_audit_without_secrets(tmp_path, sim, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    m = Maestro(str(tmp_path))
    uid = m.store.create_user("o@x.io", "senha-forte-123")
    m.store.new_session(uid)
    m.connect(uid, "openai", "ok", "sim-key-SEGREDO123", sim.base_url("openai"), trusted_base=True)
    m.connect(uid, "anthropic", "ruim", "sim-bad-SEGREDO456", sim.base_url("anthropic"), trusted_base=True)
    other = m.store.create_user("outro@x.io", "senha-forte-123")
    m.store.audit(other, "evento.de.outro")
    o = m.ops_status(uid)
    assert o["database_ok"] and o["credentials_unreadable"] == 0 and o["sessions_active"] == 1
    assert any("não conectadas" in a for a in o["alerts"])
    acts = [a["action"] for a in o["audit"]]
    assert "credential.create" in acts and "evento.de.outro" not in acts  # isolamento entre usuários
    assert "SEGREDO" not in json.dumps(o)


def test_actions_providers_script_on_simulator(tmp_path, sim):
    pr = tmp_path / "p.json"
    pr.write_text(json.dumps({"precos": {"openai/sim-gpt-a": {"entrada": 1, "saida": 2}}}))
    summary = tmp_path / "sum.md"
    env = {**os.environ, "OPENAI_API_KEY": "sim-key-SEGREDO-X1", "ANTHROPIC_API_KEY": "", "GITHUB_STEP_SUMMARY": str(summary)}
    base = [sys.executable, os.path.join(ROOT, "scripts/cloud/actions_providers.py"), "--precos", str(pr),
            "--relatorio", str(tmp_path / "r.md"), "--base-url", "openai=" + sim.base_url("openai"), "--modelos", "openai=sim-gpt-a"]
    r = subprocess.run(base + ["validar"], capture_output=True, text=True, env=env, timeout=120, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    txt = summary.read_text(encoding="utf-8")
    assert "SIMULADOR (não conta como validação real)" in txt and "| tarefa real | APROVADO" in txt
    assert "cadastre o secret ANTHROPIC_API_KEY" in txt and "SEGREDO" not in txt + r.stdout + r.stderr
    r = subprocess.run(base + ["validar", "--max-usd", "50"], capture_output=True, text=True, env=env, timeout=60, encoding="utf-8")
    assert r.returncode == 1 and "Recusado" in r.stdout  # teto máximo de 2 dólares
    r = subprocess.run(base + ["benchmark"], capture_output=True, text=True, env=env, timeout=60, encoding="utf-8")
    assert r.returncode == 1  # exige 2+ modelos e confirmação


@pytest.mark.skipif(os.name == "nt" or not shutil.which("curl") or not shutil.which("bash"), reason="script de Codespaces (Linux)")
def test_codespace_start_script_is_idempotent_and_accepts_forwarded_host(tmp_path):
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    env = {**os.environ, "MAESTRO_DATA": str(tmp_path / "dados"), "MAESTRO_PORT": str(port), "CODESPACE_NAME": "cs-teste",
           "GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN": "app.github.dev", "PYTHON": sys.executable}
    env.pop("MAESTRO_MASTER_KEY", None)
    script = os.path.join(ROOT, "scripts/cloud/codespace_start.sh")
    try:
        r1 = subprocess.run(["bash", script], capture_output=True, text=True, env=env, timeout=120)
        assert r1.returncode == 0 and "cs-teste" in r1.stdout, r1.stdout + r1.stderr
        r2 = subprocess.run(["bash", script], capture_output=True, text=True, env=env, timeout=60)
        assert "já está rodando" in r2.stdout
        host = f"cs-teste-{port}.app.github.dev"
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/auth/register", method="POST",
                                     data=json.dumps({"email": "c@x.io", "password": "senha-forte-123"}).encode(),
                                     headers={"Host": host, "Origin": f"https://{host}", "X-Maestro-Request": "1",
                                              "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            assert resp.status == 200 and "Secure" in resp.headers["Set-Cookie"]
        assert oct(os.stat(tmp_path / "dados").st_mode)[-3:] == "700"
    finally:
        # "--" antes do padrão: sem ele o pkill lia "--port N" como opção, falhava e deixava o servidor órfão
        subprocess.run(["pkill", "-f", "--", f"--port {port}"], check=False)
        for _ in range(50):
            if subprocess.run(["pgrep", "-f", "--", f"--port {port}"], capture_output=True).returncode != 0:
                break
            time.sleep(0.1)
        else:
            raise AssertionError(f"servidor da porta {port} continua rodando depois do teste")


def test_ui_has_operations_panel_wired_to_api():
    html = open(os.path.join(ROOT, "src/maestro/web/platform.html"), encoding="utf-8").read()
    js = open(os.path.join(ROOT, "src/maestro/web/platform.js"), encoding="utf-8").read()
    assert 'id="operacao"' in html and 'href="#operacao"' in html and 'api("/api/ops")' in js


def test_actions_providers_azure_by_key_on_simulator(tmp_path, sim):
    summary = tmp_path / "s.md"
    env = {**os.environ, "AZURE_OPENAI_ENDPOINT": "https://meu.openai.azure.com", "AZURE_OPENAI_API_KEY": "sim-key-SEGREDO-AZ",
           "AZURE_FOUNDRY_ENDPOINT": "", "GITHUB_STEP_SUMMARY": str(summary)}
    for k in ("AZURE_CLIENT_ID", "AZURE_TENANT_ID", "OPENAI_API_KEY"):
        env.pop(k, None)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts/cloud/actions_providers.py"), "verificar-chaves",
                        "--relatorio", str(tmp_path / "r.md"), "--base-url", "azure-openai=" + sim.base_url("azure-openai")],
                       capture_output=True, text=True, env=env, timeout=60, encoding="utf-8")
    txt = summary.read_text(encoding="utf-8")
    assert r.returncode == 0 and "| azure-openai | conectada |" in txt and "sim-azure-gpt-a" in txt, r.stdout + r.stderr
    assert "| azure-foundry | não configurado |" in txt and "SEGREDO" not in txt + r.stdout + r.stderr
