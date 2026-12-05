"""Isolamento entre empresas (contas) por HTTP, com sondagem sistemática de IDs, reinício e concorrência.

Natureza: provedores SIMULADOS (servidor local); autenticação, banco, cifra e rotas são os reais.
A conta B tenta ler, alterar, executar e apagar recursos da conta A por TODAS as rotas com ID; nenhuma pode
devolver 200, e nada de A pode mudar nem aparecer nas listas, no export ou nos erros de B.
"""
import http.client
import json
import threading

import pytest

pytest.importorskip("cryptography")
from maestro.platform import app as A  # noqa: E402
from maestro.platform.services import Maestro  # noqa: E402
from maestro.platform.simulator import Simulator  # noqa: E402

MARK = "MARCA-EMPRESA-A-7731"
KEY = "sim-key-SEGREDO-EMPRESA-A-9911"


class Client:
    def __init__(self, port):
        self.port, self.cookie = port, None

    def req(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = {"Content-Type": "application/json", "X-Maestro-Request": "1"} if method == "POST" else {}
        if self.cookie:
            h["Cookie"] = self.cookie
        c.request(method, path, json.dumps(body if body is not None else {}) if method == "POST" else None, h)
        r = c.getresponse()
        raw = r.read()
        sc = r.getheader("Set-Cookie")
        if sc:
            self.cookie = sc.split(";")[0]
        return r.status, raw


@pytest.fixture(scope="module")
def sim():
    s = Simulator()
    yield s
    s.close()


def _start(path, sim):
    s = A.PlatformServer(("127.0.0.1", 0), Maestro(str(path)), sim)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def _populate(a):
    ids = {}
    st, raw = a.req("POST", "/api/credentials", {"provider": "openai", "label": "oa", "api_key": KEY, "use_simulator": True})
    assert st == 200, raw
    ids["cred"] = json.loads(raw)["credential"]["id"]
    tgt = {"credential_id": ids["cred"], "model": "sim-gpt-a"}
    st, raw = a.req("POST", "/api/run", {"mode": "single", "prompt": f"{MARK} 2+2", "targets": [tgt],
                                         "confirm_unknown_cost": True})
    assert st == 200, raw
    ids["run"] = json.loads(raw)["run"]["run_id"]
    st, raw = a.req("POST", "/api/projects", {"name": "proj-a"})
    assert st == 200, raw
    ids["project"] = json.loads(raw)["project"]["id"]
    st, raw = a.req("POST", f"/api/projects/{ids['project']}/memories", {"text": f"{MARK} segredo comercial"})
    assert st == 200, raw
    ids["memory"] = json.loads(raw)["memory"]["id"]
    st, raw = a.req("POST", "/api/teams", {"name": "time-a", "spec": {"steps": [tgt]}})
    ids["team"] = json.loads(raw)["team"]["id"] if st == 200 else 1
    spec = {"max_steps": 5, "steps": [{"id": "s1", "type": "approval", "message": MARK}, {"id": "fim", "type": "end"}]}
    st, raw = a.req("POST", "/api/workflows", {"name": "wf-a", "spec": spec})
    assert st == 200, raw
    ids["workflow"] = json.loads(raw)["workflow"]["id"]
    st, raw = a.req("POST", f"/api/workflows/{ids['workflow']}/run", {"input": MARK})
    assert st == 200, raw
    ids["wfrun"] = json.loads(raw)["run"]["id"]
    return ids


def _attack(b, ids):
    """Todas as rotas com ID, com os IDs de A e vizinhos. Devolve as respostas 200 (devem ser zero)."""
    leaks = []
    rng = range(1, 8)
    gets = [f"/api/runs/{i}" for i in rng] + [f"/api/projects/{i}/memories" for i in rng] + \
           [f"/api/workflow-runs/{i}" for i in rng] + [f"/api/mave/runs/{i}" for i in rng] + \
           [f"/api/mave/projects/{i}/knowledge" for i in rng] + [f"/api/autonomy/tasks/{i}" for i in rng]
    posts = [f"/api/credentials/{ids['cred']}/{op}" for op in ("test", "rotate", "delete")] + \
            [f"/api/projects/{ids['project']}/memories", f"/api/projects/{ids['project']}/delete",
             f"/api/memories/{ids['memory']}/delete", f"/api/teams/{ids['team']}/delete",
             f"/api/workflows/{ids['workflow']}/run", f"/api/workflows/{ids['workflow']}/duplicate",
             f"/api/workflows/{ids['workflow']}/delete", f"/api/workflow-runs/{ids['wfrun']}/approve",
             f"/api/workflow-runs/{ids['wfrun']}/cancel", f"/api/workflow-runs/{ids['wfrun']}/resume",
             f"/api/plans/{ids['run']}/execute", f"/api/mave/runs/{ids['run']}/cancel",
             f"/api/trials/{ids['run']}/revoke"]
    for p in gets:
        st, raw = b.req("GET", p)
        if st == 200 or MARK.encode() in raw:
            leaks.append(("GET", p, st))
    for p in posts:
        st, raw = b.req("POST", p, {"text": "invasor", "api_key": "sim-key-x", "input": "x"})
        if st == 200 or MARK.encode() in raw or b"SEGREDO" in raw:
            leaks.append(("POST", p, st))
    # sobrescrever workflow de A passando o id dele
    st, raw = b.req("POST", "/api/workflows", {"name": "x", "id": ids["workflow"],
                                               "spec": {"steps": [{"id": "fim", "type": "end"}]}})
    if st == 200:
        leaks.append(("POST", "/api/workflows id=A", st))
    st, raw = b.req("POST", "/api/run", {"mode": "single", "prompt": "x", "confirm_unknown_cost": True,
                                         "targets": [{"credential_id": ids["cred"], "model": "sim-gpt-a"}]})
    if st == 200:
        leaks.append(("POST", "/api/run com credencial de A", st))
    for p in ("/api/credentials", "/api/models", "/api/runs", "/api/teams", "/api/usage", "/api/projects",
              "/api/workflows", "/api/workflow-runs", "/api/plans", "/api/jobs", "/api/mave", "/api/account/export",
              "/api/autonomy/history", "/api/autonomy/approvals", "/api/me"):
        st, raw = b.req("GET", p)
        if MARK.encode() in raw or b"SEGREDO" in raw or b"a@empresa-a.io" in raw:
            leaks.append(("GET", p, "conteúdo de A"))
    return leaks


def _a_intact(a, ids):
    st, raw = a.req("GET", f"/api/projects/{ids['project']}/memories")
    assert st == 200 and MARK.encode() in raw
    st, raw = a.req("GET", f"/api/runs/{ids['run']}")
    assert st == 200 and MARK.encode() in raw
    st, raw = a.req("GET", "/api/credentials")
    assert json.loads(raw)["credentials"][0]["id"] == ids["cred"]
    st, raw = a.req("GET", f"/api/workflow-runs/{ids['wfrun']}")
    assert st == 200


def test_cross_tenant_probe_all_id_routes_restart_and_concurrency(tmp_path, sim, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    srv = _start(tmp_path, sim)
    try:
        a, b = Client(srv.server_address[1]), Client(srv.server_address[1])
        assert a.req("POST", "/api/auth/register", {"email": "a@empresa-a.io", "password": "senha-forte-123"})[0] == 200
        assert b.req("POST", "/api/auth/register", {"email": "b@empresa-b.io", "password": "senha-forte-123"})[0] == 200
        ids = _populate(a)
        assert _attack(b, ids) == []
        _a_intact(a, ids)
        # concorrência: B ataca enquanto A trabalha
        errs = []

        def a_work():
            try:
                for i in range(5):
                    a.req("POST", f"/api/projects/{ids['project']}/memories", {"text": f"{MARK} {i}"})
            except Exception as e:  # pragma: no cover
                errs.append(e)
        t = threading.Thread(target=a_work)
        t.start()
        leaks = _attack(b, ids)
        t.join()
        assert leaks == [] and errs == []
        cookies = (a.cookie, b.cookie)
    finally:
        srv.shutdown()
        srv.server_close()
    # reinício: mesmo diretório, processo de servidor novo; sessões persistidas continuam isoladas
    srv = _start(tmp_path, sim)
    try:
        a, b = Client(srv.server_address[1]), Client(srv.server_address[1])
        a.cookie, b.cookie = cookies
        if a.req("GET", "/api/me")[0] != 200:  # sessão não sobreviveu: relogar
            a.req("POST", "/api/auth/login", {"email": "a@empresa-a.io", "password": "senha-forte-123"})
            b.req("POST", "/api/auth/login", {"email": "b@empresa-b.io", "password": "senha-forte-123"})
        assert _attack(b, ids) == []
        _a_intact(a, ids)
    finally:
        srv.shutdown()
        srv.server_close()


def test_experience_memory_namespaces_isolated_after_compaction_and_restart(tmp_path):
    from maestro.memory import Episode, ExperienceStore
    p = str(tmp_path / "m.db")
    sa = ExperienceStore(p, namespace="empresa_a", max_episodes=20, compact_slack=0.0)
    sb = ExperienceStore(p, namespace="empresa_b", max_episodes=20, compact_slack=0.0)
    for i in range(200):
        sa.record(Episode(f"a{i}", "fin.calc", "spec_a", 1, True, 0.9, 0.0, 0.0, None, {}))
    sb.record(Episode("b0", "txt.resumo", "spec_b", 1, True, 0.5, 0.0, 0.0, None, {}))
    sa.record_event("evento", {"x": MARK})
    for s in (sa, sb):
        s.close()
    sa, sb = ExperienceStore(p, namespace="empresa_a"), ExperienceStore(p, namespace="empresa_b")
    assert {r["specialist"] for r in sb.stats()} == {"spec_b"} and sb.summaries() == []
    assert all(e.task_id.startswith("b") for e in sb.episodes(limit=1000))
    assert all(MARK not in json.dumps(e) for e in sb.events())
    assert sum(r["n"] for r in sa.stats()) == 200 and sa.verify_chain() == (True, None)
    assert sb.verify_chain() == (True, None)


def test_account_deletion_leaves_no_residual_data_and_export_is_complete(tmp_path, monkeypatch):
    """Exclusão: nada da conta sobra no banco nem no disco (código clonado pelo MAVE ficava). Exportação: inclui
    planos, execuções de workflow, preços, orçamento, preferências, avaliações e MAVE (sem segredos)."""
    import sqlite3
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    monkeypatch.setenv("MAESTRO_MAVE_LOCAL_ROOTS", str(tmp_path))
    (tmp_path / "st").mkdir()
    m = Maestro(str(tmp_path / "st"))
    uid = m.store.create_user("a@empresa-a.io", "senha-forte-123")
    other = m.store.create_user("b@empresa-b.io", "senha-forte-123")
    p = m.mave_save_project(uid, {"name": "repo-a", "source": f"local:{tmp_path}"})
    m.mave_save_secret(uid, "GIT_TOKEN", "segredo-git-AAAA-1234", p["id"])
    ws = tmp_path / "st" / "mave" / str(p["id"]) / "repo"
    ws.mkdir(parents=True)
    (ws / "codigo_confidencial.py").write_text(MARK)
    m.set_price(uid, "openai", "gpt-x", 1.0, 2.0)
    pr = m.create_project(uid, "proj")
    m.add_memory(uid, pr["id"], MARK)
    exp = m.export_data(uid)
    for k in ("plans", "workflow_runs", "budget", "prices", "model_prefs", "ratings", "mave"):
        assert k in exp, k
    assert exp["mave"]["secret_names"] == ["GIT_TOKEN"] and "segredo-git" not in json.dumps(exp, default=str)
    assert exp["prices"][0]["model"] == "gpt-x"
    m.delete_account(uid, "senha-forte-123")
    assert not (tmp_path / "st" / "mave" / str(p["id"])).exists()
    db = sqlite3.connect(str(tmp_path / "st" / "platform.sqlite3"))
    for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        cols = [c[1] for c in db.execute(f"PRAGMA table_info({t})")]
        if "user_id" in cols and t != "audit":  # trilha de auditoria é mantida de propósito (registro da exclusão)
            assert db.execute(f"SELECT COUNT(*) FROM {t} WHERE user_id=?", (uid,)).fetchone()[0] == 0, t
    assert MARK not in json.dumps(m.export_data(other), default=str)
