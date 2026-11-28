"""v0.8: streaming, cancelamento, execução em segundo plano e retomada de workflows (provedores SIMULADOS)."""
import json
import threading
import time

import pytest

pytest.importorskip("cryptography")
from maestro.platform.orchestrator import PlatformError  # noqa: E402
from maestro.platform.providers import PROVIDERS, Cancelled, Provider  # noqa: E402
from maestro.platform.services import MAX_JOBS_PER_USER, Maestro  # noqa: E402
from maestro.platform.simulator import Simulator  # noqa: E402


@pytest.fixture(scope="module")
def sim():
    s = Simulator()
    yield s
    s.close()


@pytest.fixture()
def m(tmp_path, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    return Maestro(str(tmp_path))


def _wait(m, uid, jid, timeout=20):
    t = time.time()
    while time.time() - t < timeout:
        j = m.job(uid, jid).view()
        if j["finished"]:
            return j
        time.sleep(0.05)
    raise AssertionError("job não terminou")


@pytest.mark.parametrize("pid", ["openai", "anthropic", "gemini", "deepseek", "xai"])
def test_streaming_protocols(sim, pid):
    p = Provider(PROVIDERS[pid], "sim-key-abcdef", sim.base_url(pid))
    deltas = []
    r = p.chat_stream(p.list_models()[0].id, "s", "Quanto é 6 * 7?", deltas.append)
    assert len(deltas) > 1 and "".join(deltas) == r.text and "42" in r.text
    assert r.tokens_in is not None and r.tokens_out is not None


def test_stream_cancel_closes_connection_and_keeps_partial(sim):
    ev = threading.Event()
    threading.Timer(0.5, ev.set).start()
    t0 = time.time()
    with pytest.raises(Cancelled) as e:
        Provider(PROVIDERS["anthropic"], "sim-drip-abcdef", sim.base_url("anthropic")).chat_stream(
            "sim-claude-a", "s", "Quanto é 6 * 7?", lambda t: None, cancel=ev)
    assert time.time() - t0 < 2.0 and e.value.partial


def test_background_run_streams_and_records(m, sim):
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    o = m.connect(uid, "openai", "o", "sim-key-aaaaaa", sim.base_url("openai"), trusted_base=True)
    a = m.connect(uid, "gemini", "g", "sim-key-bbbbbb", sim.base_url("gemini"), trusted_base=True)
    j = m.submit_run(uid, {"mode": "parallel", "prompt": "6 * 7", "confirm_unknown_cost": True,
                           "targets": [{"credential_id": o["id"], "model": "sim-gpt-a"}, {"credential_id": a["id"], "model": "sim-gemini-a"}]})
    done = _wait(m, uid, j["id"])
    assert done["status"] == "concluída" and len(done["streams"]) == 2 and all("42" in s["text"] for s in done["streams"])
    assert done["result"]["comparison"] and m.run_detail(uid, done["result"]["run_id"])["status"] == "concluída"


def test_cancel_running_job_marks_unknown_cost_not_zero(m, sim):
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    o = m.connect(uid, "openai", "o", "sim-drip-aaaaaa", sim.base_url("openai"), trusted_base=True)
    m.set_price(uid, "openai", "sim-gpt-a", 1, 1)
    j = m.submit_run(uid, {"mode": "sequential", "prompt": "6 * 7", "confirm_unknown_cost": True,
                           "targets": [{"credential_id": o["id"], "model": "sim-gpt-a"}, {"credential_id": o["id"], "model": "sim-gpt-b"}]})
    time.sleep(0.6)
    m.cancel_job(uid, j["id"])
    done = _wait(m, uid, j["id"])
    steps = done["result"]["steps"]
    assert done["status"] == "cancelada" and done["result"]["status"] == "cancelada"
    assert steps[0]["status"] == "cancelled" and steps[0]["cost_usd"] is None and "não zero" in steps[0]["error"]
    assert steps[1]["status"] == "cancelled" and "não foi chamado" in steps[1]["error"]  # 2ª etapa nem foi enviada
    calls = m.store.q("SELECT status, cost_known FROM calls WHERE user_id=?", (uid,))
    assert all(c["status"] == "cancelled" and c["cost_known"] == 0 for c in calls)


def test_job_limits_and_isolation(m, sim):
    a, b = m.store.create_user("a@x.io", "senha-forte-123"), m.store.create_user("b@x.io", "senha-forte-123")
    o = m.connect(a, "openai", "o", "sim-drip-aaaaaa", sim.base_url("openai"), trusted_base=True)
    req = {"mode": "single", "prompt": "6 * 7", "confirm_unknown_cost": True, "targets": [{"credential_id": o["id"], "model": "sim-gpt-a"}]}
    ids = [m.submit_run(a, req)["id"] for _ in range(MAX_JOBS_PER_USER)]
    with pytest.raises(PlatformError, match="em andamento"):
        m.submit_run(a, req)
    with pytest.raises(PlatformError, match="não encontrada"):
        m.job(b, ids[0])
    with pytest.raises(PlatformError, match="não encontrada"):
        m.cancel_job(b, ids[0])
    assert m.jobs(b) == []
    for i in ids:
        m.cancel_job(a, i)
    for i in ids:
        _wait(m, a, i)


def test_job_flag_cannot_be_injected_from_json(m, sim):
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    o = m.connect(uid, "openai", "o", "sim-key-aaaaaa", sim.base_url("openai"), trusted_base=True)
    r = m.run(uid, {"mode": "single", "prompt": "1+1", "_job": {"cancel": 1, "delta": 2}, "confirm_unknown_cost": True,
                    "targets": [{"credential_id": o["id"], "model": "sim-gpt-a"}]})
    assert r["status"] == "concluída"


def test_workflow_background_persists_and_resumes_after_restart(tmp_path, sim, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    m = Maestro(str(tmp_path))
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    o = m.connect(uid, "openai", "o", "sim-key-aaaaaa", sim.base_url("openai"), trusted_base=True)
    spec = {"steps": [{"id": "a", "type": "model", "target": {"credential_id": o["id"], "model": "sim-gpt-a"}, "prompt": "{input}"},
                      {"id": "b", "type": "model", "target": {"credential_id": o["id"], "model": "sim-gpt-a"}, "prompt": "{steps.a}"}]}
    w = m.save_workflow(uid, "W", spec)
    r = m.start_workflow(uid, w["id"], "6 * 7", {"confirm_unknown_cost": True, "background": True})
    done = _wait(m, uid, r["job_id"])
    assert done["status"] == "concluída" and m.wf_run(uid, r["id"])["status"] == "concluída"
    # simula queda: execução marcada "executando" com a etapa 'a' feita
    st = json.loads(m.store.q("SELECT state FROM wf_runs WHERE id=?", (r["id"],))[0]["state"])
    st["pos"], st["outputs"] = 1, {"a": st["outputs"]["a"]}
    st["log"] = st["log"][:1]
    m.store.x("UPDATE wf_runs SET state=?, status='executando' WHERE id=?", (json.dumps(st), r["id"]))
    m2 = Maestro(str(tmp_path))  # "reinício"
    assert m2.wf_run(uid, r["id"])["status"] == "interrompida"
    res = m2.resume_workflow(uid, r["id"])
    assert res["status"] == "concluída" and [e["step"] for e in res["log"]] == ["a", "b"]
    with pytest.raises(PlatformError, match="não pode ser retomada"):
        m2.resume_workflow(uid, r["id"])  # não executa de novo


def test_resume_is_atomic_under_concurrency(tmp_path, sim, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    m = Maestro(str(tmp_path))
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    o = m.connect(uid, "openai", "o", "sim-key-aaaaaa", sim.base_url("openai"), trusted_base=True)
    w = m.save_workflow(uid, "W", {"steps": [{"id": "a", "type": "model", "target": {"credential_id": o["id"], "model": "sim-gpt-a"},
                                              "prompt": "{input}"}]})
    rid = m.store.x("INSERT INTO wf_runs(user_id, workflow_id, input, state, status, created, updated) VALUES (?,?,?,?,?,?,?)",
                    (uid, w["id"], "1+1", json.dumps({"pos": 0, "outputs": {}, "log": [], "executed": 0,
                                                      "opts": {"confirm_unknown_cost": True}, "spec": w["spec"]}),
                     "interrompida", time.time(), time.time()))
    results = []

    def go():
        try:
            results.append(m.resume_workflow(uid, rid)["status"])
        except PlatformError:
            results.append("recusada")
    ths = [threading.Thread(target=go) for _ in range(8)]
    for t in ths:
        t.start()
    for t in ths:
        t.join(30)
    assert sorted(results).count("concluída") == 1 and results.count("recusada") == 7
    assert m.store.q("SELECT COUNT(*) AS n FROM calls")[0]["n"] == 1  # a etapa rodou uma única vez


def test_http_jobs_endpoints(tmp_path, sim, monkeypatch):
    from maestro.platform import app as A
    from test_platform import Client
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    s = A.PlatformServer(("127.0.0.1", 0), Maestro(str(tmp_path)), sim)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        c = Client(s)
        c.req("POST", "/api/auth/register", {"email": "a@x.io", "password": "senha-forte-123"})
        cid = c.req("POST", "/api/credentials", {"provider": "openai", "label": "o", "api_key": "sim-drip-aaaaaa",
                                                 "use_simulator": True})[2]["credential"]["id"]
        st, _, js, _ = c.req("POST", "/api/jobs", {"mode": "single", "prompt": "6 * 7", "confirm_unknown_cost": True,
                                                   "targets": [{"credential_id": cid, "model": "sim-gpt-a"}]})
        jid = js["job"]["id"]
        time.sleep(0.5)
        partial = c.req("GET", f"/api/jobs/{jid}")[2]["job"]["streams"][0]["text"]
        assert partial  # texto parcial visível durante a execução
        assert c.req("POST", f"/api/jobs/{jid}/cancel", {})[0] == 200
        other = Client(s)
        other.req("POST", "/api/auth/register", {"email": "b@x.io", "password": "senha-forte-123"})
        assert other.req("GET", f"/api/jobs/{jid}")[0] == 404
        for _ in range(100):
            j = c.req("GET", f"/api/jobs/{jid}")[2]["job"]
            if j["finished"]:
                break
            time.sleep(0.1)
        assert j["status"] == "cancelada"
    finally:
        s.shutdown()
        s.server_close()
