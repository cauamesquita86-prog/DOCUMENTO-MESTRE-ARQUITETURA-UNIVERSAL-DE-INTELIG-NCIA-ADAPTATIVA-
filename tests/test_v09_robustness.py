"""Regressões da auditoria v0.9: falhas encontradas executando o sistema real (provedores SIMULADOS)."""
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time

import pytest

pytest.importorskip("cryptography")
from maestro.platform.services import Maestro  # noqa: E402
from maestro.platform.simulator import Simulator  # noqa: E402
from maestro.platform.vault import VaultError  # noqa: E402


@pytest.fixture(scope="module")
def sim():
    s = Simulator()
    yield s
    s.close()


@pytest.fixture()
def d(tmp_path, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    return str(tmp_path)


def test_regression_lost_master_key_is_refused_not_silently_replaced(d, sim):
    m = Maestro(d)
    u = m.store.create_user("a@x.io", "senha-forte-123")
    m.connect(u, "openai", "o", "sim-key-abcdef", sim.base_url("openai"), trusted_base=True)
    m.store.close()
    os.remove(os.path.join(d, "master.key"))
    with pytest.raises(VaultError, match="forget-credentials"):
        Maestro(d)
    assert not os.path.exists(os.path.join(d, "master.key"))  # nenhuma chave nova criada em silêncio


def test_fresh_install_still_creates_master_key(d):
    Maestro(d)
    assert os.path.exists(os.path.join(d, "master.key"))


def test_forget_credentials_recovers_from_lost_key(d, sim, monkeypatch):
    from maestro.__main__ import main
    m = Maestro(d)
    u = m.store.create_user("a@x.io", "senha-forte-123")
    m.connect(u, "openai", "o", "sim-key-abcdef", sim.base_url("openai"), trusted_base=True)
    m.store.close()
    os.remove(os.path.join(d, "master.key"))
    monkeypatch.setattr("builtins.input", lambda prompt="": "APAGAR")
    assert main(["platform-admin", "forget-credentials", "--data", d]) == 0
    m2 = Maestro(d)
    assert m2.credentials(u) == [] and m2.store.authenticate("a@x.io", "senha-forte-123") == u


def test_regression_runs_interrupted_by_process_exit_are_marked(d, sim):
    m = Maestro(d)
    u = m.store.create_user("a@x.io", "senha-forte-123")
    c = m.connect(u, "openai", "o", "sim-drip-abcdef", sim.base_url("openai"), trusted_base=True)
    m.submit_run(u, {"mode": "single", "prompt": "6 * 7", "confirm_unknown_cost": True,
                     "targets": [{"credential_id": c["id"], "model": "sim-gpt-a"}]})
    time.sleep(0.3)
    m2 = Maestro(d)  # novo processo
    assert [r["status"] for r in m2.runs(u)] == ["interrompida (processo encerrado)"]


def test_regression_budget_is_reserved_atomically_under_concurrency(d, sim):
    m = Maestro(d)
    u = m.store.create_user("a@x.io", "senha-forte-123")
    c = m.connect(u, "openai", "o", "sim-drip-zzzzzz", sim.base_url("openai"), trusted_base=True)
    m.set_price(u, "openai", "sim-gpt-b", 1000, 1000)
    m.set_budget(u, None, 0.6, None, True)  # cabe 1 execução estimada em ~0,51
    req = {"mode": "single", "prompt": "1+1", "max_tokens": 500, "targets": [{"credential_id": c["id"], "model": "sim-gpt-b"}]}
    out = []

    def go():
        try:
            out.append(m.run(u, dict(req))["status"])
        except Exception as e:
            out.append("recusada" if "orçamento daily" in str(e) else repr(e))
    ths = [threading.Thread(target=go) for _ in range(4)]
    for t in ths:
        t.start()
    for t in ths:
        t.join(30)
    assert sorted(out) == ["concluída", "recusada", "recusada", "recusada"], out
    assert all(not v for v in m._reserved.values())  # reservas liberadas ao fim
    # depois da execução, o gasto real (não a reserva) conta: nova execução continua bloqueada pelo valor registrado
    assert m.usage(u)["spent_24h_usd"] > 0


def test_budget_reservation_released_on_failure(d, sim):
    m = Maestro(d)
    u = m.store.create_user("a@x.io", "senha-forte-123")
    c = m.connect(u, "openai", "o", "sim-429-zzzzzz", sim.base_url("openai"), trusted_base=True)
    import maestro.platform.orchestrator as O
    O.RETRY_BASE, old = 0.01, O.RETRY_BASE
    try:
        m.set_price(u, "openai", "sim-gpt-a", 1, 1)
        m.run(u, {"mode": "single", "prompt": "x", "targets": [{"credential_id": c["id"], "model": "sim-gpt-a"}]})
    finally:
        O.RETRY_BASE = old
    assert all(not v for v in m._reserved.values())


@pytest.mark.parametrize("cmd", [["platform", "--data", "{d}"], ["serve"]])
def test_regression_port_in_use_gives_clear_message(d, cmd):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()
    port = s.getsockname()[1]
    try:
        args = [a.replace("{d}", d) for a in cmd] + ["--port", str(port)]
        r = subprocess.run([sys.executable, "-m", "maestro", *args], capture_output=True, text=True, timeout=60,
                           env={**os.environ, "PYTHONPATH": os.path.abspath("src")}, cwd=tempfile.gettempdir())
        assert r.returncode == 1 and "porta" in r.stdout and "Traceback" not in r.stderr, (r.stdout, r.stderr[-500:])
    finally:
        s.close()


def test_regression_delete_account_cancels_running_jobs(d, sim):
    m = Maestro(d)
    u = m.store.create_user("a@x.io", "senha-forte-123")
    c = m.connect(u, "openai", "o", "sim-drip-abcdef", sim.base_url("openai"), trusted_base=True)
    j = m.submit_run(u, {"mode": "sequential", "prompt": "6 * 7", "confirm_unknown_cost": True,
                         "targets": [{"credential_id": c["id"], "model": "sim-gpt-a"}] * 3})
    time.sleep(0.3)
    m.delete_account(u, "senha-forte-123")
    time.sleep(0.5)
    for t in ("calls", "runs", "credentials", "users"):
        assert m.store.q(f"SELECT COUNT(*) AS n FROM {t}")[0]["n"] == 0, t  # nada sobra nem é gravado depois
    assert j["id"] not in m._jobs
