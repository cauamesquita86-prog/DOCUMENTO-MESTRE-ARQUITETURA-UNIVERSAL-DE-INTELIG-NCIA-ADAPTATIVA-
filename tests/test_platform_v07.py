"""v0.7: roteamento automático, decomposição, workflows, memória, conta/2FA, retentativas, migração.
Provedores SIMULADOS (maestro.platform.simulator): valida a lógica da plataforma, não a qualidade de IAs reais."""
import json
import sqlite3
import time

import pytest

pytest.importorskip("cryptography")
from maestro.platform import planner, router, totp, workflows  # noqa: E402
from maestro.platform.memory import retrieve  # noqa: E402
from maestro.platform.orchestrator import NeedsConfirmation, PlatformError  # noqa: E402
from maestro.platform.services import Maestro  # noqa: E402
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


@pytest.fixture()
def ready(m, sim):
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    o = m.connect(uid, "openai", "oa", "sim-key-aaaaaa", sim.base_url("openai"), trusted_base=True)
    a = m.connect(uid, "anthropic", "an", "sim-key-bbbbbb", sim.base_url("anthropic"), trusted_base=True)
    m.set_budget(uid, None, None, None, confirm_unknown=False)
    return uid, o, a


# -- roteamento ---------------------------------------------------------------------------------------

def test_router_strategies_explain_and_respect_constraints(m, ready):
    uid, o, a = ready
    m.set_price(uid, "openai", "sim-gpt-a", 1, 1)
    m.set_price(uid, "openai", "sim-gpt-b", 50, 50)
    m.set_price(uid, "anthropic", "sim-claude-a", 10, 10)
    r = m.route(uid, {"strategy": "cheapest"}, 100, 100)
    assert [x["model"] for x in r["ranking"]][:3] == ["sim-gpt-a", "sim-claude-a", "sim-gpt-b"]
    assert r["ranking"][0]["sources"]["cost"] == "estimado com preço informado"
    assert r["ranking"][0]["sources"]["quality"].startswith("desconhecido")  # nada inventado
    m.set_model_prefs(uid, "openai", "sim-gpt-a", ["codigo"], excluded=True)
    r2 = m.route(uid, {"strategy": "cheapest"})
    assert "sim-gpt-a" not in [x["model"] for x in r2["ranking"]]
    assert any(e["reason"] == "excluído por você" for e in r2["excluded"])
    m.set_model_prefs(uid, "anthropic", "sim-claude-a", ["codigo"], excluded=False)
    r3 = m.route(uid, {"strategy": "balanced", "tag": "codigo"})
    assert [x["model"] for x in r3["ranking"]] == ["sim-claude-a"]
    with pytest.raises(PlatformError):
        m.route(uid, {"strategy": "inexistente"})


def test_router_learns_from_ratings_and_failures(m, ready, sim):
    uid, o, a = ready
    run = m.run(uid, {"mode": "parallel", "prompt": "17 * 23 + 4", "targets": [
        {"credential_id": o["id"], "model": "sim-gpt-b"}, {"credential_id": a["id"], "model": "sim-claude-a"}]})
    by = {s["model"]: s["call_id"] for s in run["steps"]}
    m.rate(uid, by["sim-gpt-b"], 0.0)  # errou o cálculo
    m.rate(uid, by["sim-claude-a"], 1.0)
    r = m.route(uid, {"strategy": "quality"})
    assert r["ranking"][0]["model"] == "sim-claude-a" and "2 notas" not in r["ranking"][0]["sources"]["quality"]
    bad = m.connect(uid, "gemini", "ruim", "sim-bad-cccccc", sim.base_url("gemini"), trusted_base=True)
    assert bad["status"] == "credencial recusada"
    assert all(x["credential_id"] != bad["id"] for x in m.route(uid, {})["ranking"])
    with pytest.raises(PlatformError):
        m.rate(uid, 999999, 1)


def test_router_pick_prefers_distinct_providers():
    rows = [{"provider": "a", "model": "1"}, {"provider": "a", "model": "2"}, {"provider": "b", "model": "3"}]
    assert [r["model"] for r in router.pick(rows, 2)] == ["1", "3"]
    assert [r["model"] for r in router.pick(rows, 2, diverse=False)] == ["1", "2"]


def test_auto_mode_runs_with_routing_explanation(m, ready):
    uid, _, _ = ready
    r = m.run(uid, {"mode": "auto", "prompt": "6 * 7", "auto": {"strategy": "balanced", "n": 2, "then": "consolidate"}})
    assert r["status"] == "concluída" and len(r["routing"]["chosen"]) == 2 and r["consolidated"]
    assert len({c["provider"] for c in r["routing"]["chosen"]}) == 2  # diversidade de provedores


# -- decomposição ---------------------------------------------------------------------------------------

def test_plan_validation_rejects_cycles_and_bad_structures():
    ok = planner.validate({"subtasks": [{"id": "a", "instructions": "x"}, {"id": "b", "instructions": "y", "depends_on": ["a"]}]})
    assert [[s["id"] for s in lv] for lv in planner.levels(ok["subtasks"])] == [["a"], ["b"]]
    for bad in ({"subtasks": []}, {"subtasks": [{"id": "a", "instructions": "x", "depends_on": ["a"]}]},
                {"subtasks": [{"id": "a", "instructions": "x", "depends_on": ["b"]}, {"id": "b", "instructions": "y", "depends_on": ["a"]}]},
                {"subtasks": [{"id": "A B", "instructions": "x"}]}, {"subtasks": [{"id": "a"}]},
                {"subtasks": [{"id": f"s{i}", "instructions": "x"} for i in range(9)]}, "texto"):
        with pytest.raises(planner.PlanError):
            planner.validate(bad)
    with pytest.raises(planner.PlanError):
        planner.parse("não é json")


def test_plan_propose_review_and_execute(m, ready):
    uid, _, _ = ready
    prop = m.propose_plan(uid, {"prompt": "Estude 17 * 23 + 4 e seus riscos"})
    assert prop["levels"] == [["s1", "s3"], ["s2"]]  # independentes em paralelo, dependente depois
    edited = prop["plan"]
    edited["subtasks"] = edited["subtasks"][:2]  # usuário remove a subtarefa de riscos antes de aprovar
    r = m.execute_plan(uid, prop["plan_id"], {"plan": edited})
    assert r["status"] == "concluída" and [s["step"].split(" ")[1] for s in r["steps"]] == ["s1", "s2"]
    assert r["consolidated"]["status"] == "ok"
    with pytest.raises(PlatformError, match="já está"):
        m.execute_plan(uid, prop["plan_id"], {})


# -- workflows --------------------------------------------------------------------------------------------

def _wf(o):
    return {"max_steps": 10, "steps": [
        {"id": "rascunho", "type": "model", "target": {"credential_id": o["id"], "model": "sim-gpt-a"}, "prompt": "Calcule {input}"},
        {"id": "confere", "type": "condition", "check": {"step": "rascunho", "op": "contains", "value": "395"},
         "then": "aprovar", "else": "fim"},
        {"id": "aprovar", "type": "approval", "message": "Publicar?"},
        {"id": "final", "type": "model", "target": "auto", "prompt": "Formate: {steps.rascunho}"},
        {"id": "fim", "type": "end"}]}


def test_workflow_condition_approval_and_resume(m, ready):
    uid, o, _ = ready
    w = m.save_workflow(uid, "Fluxo", _wf(o))
    run = m.start_workflow(uid, w["id"], "17 * 23 + 4")
    assert run["status"] == "aguardando aprovação" and run["waiting"] == "aprovar"
    done = m.decide_workflow(uid, run["id"], "approve")
    assert done["status"] == "concluída" and set(done["outputs"]) == {"rascunho", "final"}
    assert [e["type"] for e in done["log"]] == ["model", "condition", "approval", "approval", "model"]
    other = m.start_workflow(uid, w["id"], "2 + 2")  # condição falsa -> fim
    assert other["status"] == "concluída" and "final" not in other["outputs"]
    rej = m.start_workflow(uid, w["id"], "17 * 23 + 4")
    assert m.decide_workflow(uid, rej["id"], "reject")["status"] == "rejeitada"
    with pytest.raises(PlatformError):
        m.decide_workflow(uid, rej["id"], "approve")


def test_workflow_loop_is_bounded(m, ready):
    uid, o, _ = ready
    spec = {"max_steps": 7, "steps": [
        {"id": "a", "type": "model", "target": {"credential_id": o["id"], "model": "sim-gpt-a"}, "prompt": "{input}"},
        {"id": "b", "type": "condition", "check": {"step": "a", "op": "contains", "value": "nunca"}, "then": "fim", "else": "a"},
        {"id": "fim", "type": "end"}]}
    w = m.save_workflow(uid, "Laço", spec)
    r = m.start_workflow(uid, w["id"], "x")
    assert r["status"] == "interrompida (limite de etapas)" and r["executed"] == 7


@pytest.mark.parametrize("bad", [
    {}, {"steps": []}, {"steps": [{"id": "a", "type": "shell", "cmd": "rm -rf /"}]},
    {"steps": [{"id": "a", "type": "model", "prompt": ""}]},
    {"steps": [{"id": "a", "type": "condition", "check": {"step": "zz", "op": "contains"}}]},
    {"steps": [{"id": "a", "type": "condition", "check": {"step": "a", "op": "regex", "value": "("}}]},
    {"steps": [{"id": "a", "type": "end", "next": "inexistente"}]}, {"max_steps": 999, "steps": [{"id": "a", "type": "end"}]}])
def test_workflow_validation(bad):
    with pytest.raises(workflows.WorkflowError):
        workflows.validate(bad)


def test_workflow_ops_and_duplicate(m, ready):
    uid, o, _ = ready
    outs = {"x": "abc 123"}
    assert workflows.check({"step": "x", "op": "regex", "value": r"\d+"}, outs)
    assert workflows.check({"step": "x", "op": "min_length", "value": 3}, outs)
    assert not workflows.check({"step": "x", "op": "max_length", "value": 2}, outs)
    w = m.save_workflow(uid, "F", _wf(o))
    d = m.duplicate_workflow(uid, w["id"])
    assert d["id"] != w["id"] and d["spec"] == w["spec"]


# -- memória -------------------------------------------------------------------------------------------

def test_memory_isolated_by_user_and_project_and_retrieved_selectively(m, ready, sim):
    uid, o, _ = ready
    p1, p2 = m.create_project(uid, "Romance"), m.create_project(uid, "Software")
    m.add_memory(uid, p1["id"], "A personagem Lúcia nasceu em Recife e é astrônoma.")
    m.add_memory(uid, p1["id"], "O capítulo 3 acontece em Lisboa.")
    m.add_memory(uid, p2["id"], "Usamos PostgreSQL 16 em produção.")
    r = m.run(uid, {"mode": "single", "prompt": "Onde nasceu Lúcia, a astrônoma?", "project_id": p1["id"], "use_memory": True,
                    "targets": [{"credential_id": o["id"], "model": "sim-gpt-a"}]})
    used = r["memory_used"]
    assert len(used) == 1 and used[0]["source"] == "nota manual"  # só o trecho relevante, do projeto certo
    b = m.store.create_user("b@x.io", "senha-forte-123")
    with pytest.raises(PlatformError, match="projeto não encontrado"):
        m.add_memory(b, p1["id"], "invasão")
    assert m.memories(b, None) == []
    m.run(uid, {"mode": "single", "prompt": "Resumo do capítulo", "project_id": p2["id"], "remember": True,
                "targets": [{"credential_id": o["id"], "model": "sim-gpt-a"}]})
    assert any(x["source"].startswith("execução #") for x in m.memories(uid, p2["id"]))


def test_memory_retention_and_retrieval_limits(m, ready):
    uid, _, _ = ready
    p = m.create_project(uid, "Curto", retention_days=1)
    m.add_memory(uid, p["id"], "segredo temporário sobre cometas")
    m.store.x("UPDATE memories SET expires=? WHERE project_id=?", (time.time() - 1, p["id"]))
    assert m.purge_expired() == 1 and m.memories(uid, p["id"]) == []
    items = [{"id": i, "text": f"cometa {i} " * 300, "source": "n", "created": time.time()} for i in range(20)]
    got = retrieve(items, "cometa", k=5, max_chars=1000)
    assert len(got) <= 5 and sum(len(g["text"]) for g in got) <= 1000


# -- conta e segurança ----------------------------------------------------------------------------------

def test_password_change_revokes_sessions_and_local_reset(m):
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    tok = m.store.new_session(uid)
    with pytest.raises(PlatformError):
        m.change_password(uid, "errada-errada", "outra-senha-456")
    with pytest.raises(PlatformError, match="fraca"):
        m.change_password(uid, "senha-forte-123", "aaaaaaaaaaaa")
    m.change_password(uid, "senha-forte-123", "outra-senha-456")
    assert m.store.session_user(tok) is None
    m.admin_reset_password("A@X.IO", "terceira-senha-789")
    assert m.store.authenticate("a@x.io", "terceira-senha-789") == uid


def test_totp_rfc_vectors_and_login_flow(m):
    import base64
    s = base64.b32encode(b"12345678901234567890").decode()
    assert totp.code_at(s, 59, digits=8) == "94287082" and totp.code_at(s, 1111111109, digits=8) == "07081804"
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    sec = m.totp_begin(uid)["secret"]
    with pytest.raises(PlatformError):
        m.totp_enable(uid, "000000")
    m.totp_enable(uid, totp.code_at(sec, time.time()))
    with pytest.raises(NeedsConfirmation):
        m.login("a@x.io", "senha-forte-123", None)
    code = totp.code_at(sec, time.time() + 30)
    assert m.login("a@x.io", "senha-forte-123", code) == uid
    with pytest.raises(NeedsConfirmation):
        m.login("a@x.io", "senha-forte-123", code)  # mesmo código não vale duas vezes
    raw = m.store.q("SELECT totp_secret FROM users WHERE id=?", (uid,))[0]["totp_secret"]
    assert sec.encode() not in raw  # segredo cifrado


def test_rotate_key_keeps_old_on_failure_and_delete_account(m, ready, sim):
    uid, o, _ = ready
    with pytest.raises(PlatformError, match="antiga foi mantida"):
        m.rotate_key(uid, o["id"], "sim-bad-zzzzzzzz")
    assert m.rotate_key(uid, o["id"], "sim-key-NOVA-9999")["hint"] == "…9999"
    exp = m.export_data(uid)
    assert "sim-key" not in json.dumps(exp)
    with pytest.raises(PlatformError):
        m.delete_account(uid, "errada-errada")
    m.delete_account(uid, "senha-forte-123")
    assert m.store.q("SELECT COUNT(*) AS n FROM credentials")[0]["n"] == 0


def test_bool_is_not_a_credential_id(m, ready):
    uid, o, _ = ready
    with pytest.raises(PlatformError, match="credential_id"):
        m.run(uid, {"mode": "single", "prompt": "x", "targets": [{"credential_id": True, "model": "sim-gpt-a"}]})


def test_transient_errors_are_retried_with_limit(m, sim, monkeypatch):
    import maestro.platform.orchestrator as O
    monkeypatch.setattr(O, "RETRY_BASE", 0.01)
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    c = m.connect(uid, "openai", "x", "sim-429-aaaaaa", sim.base_url("openai"), trusted_base=True)
    r = m.run(uid, {"mode": "single", "prompt": "1", "confirm_unknown_cost": True, "targets": [{"credential_id": c["id"], "model": "sim-gpt-a"}]})
    st = r["steps"][0]
    assert st["status"] == "rate_limited" and st["attempts"] == O.RETRIES + 1 and st["cost_usd"] is None


def test_schema_migration_from_v06_database(tmp_path, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    db = sqlite3.connect(tmp_path / "platform.sqlite3")
    db.executescript("CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, pw TEXT NOT NULL, "
                     "plan TEXT NOT NULL DEFAULT 'free', created REAL NOT NULL);"
                     "CREATE TABLE sessions (token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires REAL NOT NULL);"
                     "CREATE TABLE calls (id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, user_id INTEGER NOT NULL, step TEXT NOT NULL,"
                     " provider TEXT NOT NULL, model TEXT NOT NULL, status TEXT NOT NULL, error TEXT, latency REAL, tokens_in INTEGER,"
                     " tokens_out INTEGER, cost_est REAL, created REAL NOT NULL);"
                     "INSERT INTO users(email, pw, created) VALUES ('velho@x.io', 'scrypt$00$00', 1);")
    db.commit()
    db.close()
    m = Maestro(str(tmp_path))
    assert m.store.user(1)["email"] == "velho@x.io" and m.store.user(1)["totp_enabled"] == 0
    from maestro.platform.store import SCHEMA_VERSION
    assert m.store.q("SELECT value FROM meta WHERE key='schema'")[0]["value"] == str(SCHEMA_VERSION)
    assert m.store.q("SELECT name FROM sqlite_master WHERE name='azure_links'")  # v3 aplicada sobre banco antigo
    Maestro(str(tmp_path))  # reabrir não reaplica a migração


def test_sessions_are_capped_and_expired_are_cleaned(m):
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    toks = [m.store.new_session(uid) for _ in range(25)]
    assert m.store.q("SELECT COUNT(*) AS n FROM sessions")[0]["n"] == 20
    assert m.store.session_user(toks[-1]) == uid and m.store.session_user(toks[0]) is None


# -- HTTP: novas rotas, isolamento e 2FA ------------------------------------------------------------------

def test_http_new_resources_isolated_and_totp_login(tmp_path, sim, monkeypatch):
    import threading

    from maestro.platform import app as A
    from test_platform import Client
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    s = A.PlatformServer(("127.0.0.1", 0), Maestro(str(tmp_path)), sim)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        a, b = Client(s), Client(s)
        a.req("POST", "/api/auth/register", {"email": "a@x.io", "password": "senha-forte-123"})
        b.req("POST", "/api/auth/register", {"email": "b@x.io", "password": "senha-forte-123"})
        cid = a.req("POST", "/api/credentials", {"provider": "openai", "label": "o", "api_key": "sim-key-aaaaaa",
                                                 "use_simulator": True})[2]["credential"]["id"]
        pid = a.req("POST", "/api/projects", {"name": "P"})[2]["project"]["id"]
        a.req("POST", f"/api/projects/{pid}/memories", {"text": "nota secreta de A"})
        wf = a.req("POST", "/api/workflows", {"name": "W", "spec": {"steps": [{"id": "x", "type": "model", "prompt": "{input}",
                                                                             "target": {"credential_id": cid, "model": "sim-gpt-a"}}]}})[2]["workflow"]
        st, _, js, _ = a.req("POST", f"/api/workflows/{wf['id']}/run", {"input": "2 + 2", "confirm_unknown_cost": True})
        assert st == 200 and js["run"]["status"] == "concluída"
        for path in (f"/api/projects/{pid}/memories", f"/api/workflow-runs/{js['run']['id']}"):
            assert b.req("GET", path)[0] == 404
        for path, body in ((f"/api/projects/{pid}/memories", {"text": "x"}), (f"/api/workflows/{wf['id']}/run", {"input": "x"}),
                           (f"/api/credentials/{cid}/rotate", {"api_key": "sim-key-bbbbbbbb"}), (f"/api/projects/{pid}/delete", {})):
            assert b.req("POST", path, body)[0] == 400, path
        assert b.req("GET", "/api/projects")[2]["projects"] == [] and b.req("GET", "/api/workflows")[2]["workflows"] == []
        assert b"nota secreta" not in b.req("GET", "/api/account/export")[3]
        sec = a.req("POST", "/api/account/totp/begin", {})[2]["totp"]["secret"]
        assert a.req("POST", "/api/account/totp/enable", {"code": totp.code_at(sec, time.time())})[0] == 200
        c = Client(s)
        st, _, js, _ = c.req("POST", "/api/auth/login", {"email": "a@x.io", "password": "senha-forte-123"})
        assert st == 409 and js["detail"]["totp_required"]
        st, _, _, _ = c.req("POST", "/api/auth/login", {"email": "a@x.io", "password": "senha-forte-123",
                                                        "totp": totp.code_at(sec, time.time() + 30)})
        assert st == 200
        assert a.req("POST", "/api/account/logout-all", {})[0] == 200 and c.req("GET", "/api/me")[0] == 401
    finally:
        s.shutdown()
        s.server_close()


def test_admin_cli_backup_restore_reset_check(tmp_path, monkeypatch, capsys):
    from maestro.__main__ import main
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    d = str(tmp_path / "dados")
    import os
    os.makedirs(d)
    m = Maestro(d)
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    m.store.new_session(uid)
    bk = str(tmp_path / "b.sqlite3")
    assert main(["platform-admin", "backup", "--data", d, "--dest", bk]) == 0
    m.store.create_user("depois@x.io", "senha-forte-123")
    m.store.close()  # restauração exige a plataforma parada
    assert main(["platform-admin", "restore", "--data", d, "--src", bk]) == 0
    m2 = Maestro(d)
    assert [u["email"] for u in m2.store.q("SELECT email FROM users")] == ["a@x.io"]
    m2.store.close()
    assert any(n.startswith("platform.sqlite3.antes-da-restauracao") for n in os.listdir(d))
    (tmp_path / "ruim.sqlite3").write_bytes(b"lixo" * 100)
    assert main(["platform-admin", "restore", "--data", d, "--src", str(tmp_path / "ruim.sqlite3")]) == 1
    answers = iter(["nova-senha-forte-9", "nova-senha-forte-9"])
    monkeypatch.setattr("getpass.getpass", lambda prompt="": next(answers))
    assert main(["platform-admin", "reset-password", "--data", d, "--email", "a@x.io"]) == 0
    assert Maestro(d).store.authenticate("a@x.io", "nova-senha-forte-9") is not None
    assert main(["platform-admin", "check", "--data", d]) == 0


def test_regression_provider_error_echoing_key_is_redacted():
    """Achado na validação real (OpenAI 401): o provedor ecoa a chave recebida na mensagem de erro.
    Com chave injetada por proxy (valor desconhecido pelo código) a redação literal não bastava."""
    import http.server
    import threading

    from maestro.platform.providers import PROVIDERS, AuthError, Provider

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            b = b'{"error":{"message":"Incorrect API key provided: Segredo123Xyz. You can find your API key at x."}}'
            self.send_response(401)
            self.send_header("content-length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with pytest.raises(AuthError) as e:
            Provider(PROVIDERS["openai"], "outro-valor-qualquer", f"http://127.0.0.1:{srv.server_address[1]}").list_models()
        assert "Segredo123Xyz" not in str(e.value) and "provided: ***" in str(e.value)
    finally:
        srv.shutdown()


def test_v8_to_v9_migration_keeps_data_and_survives_interruption(tmp_path, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    m = Maestro(str(tmp_path))
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    m.store.x("INSERT INTO calls(run_id, user_id, step, provider, model, status, cost_est, created, attempts, cost_known) "
              "VALUES (1,?,'resposta','openai','x','ok',0.5,1,1,1)", (uid,))
    m.store.x("DROP TABLE inflight_calls")
    m.store.x("UPDATE meta SET value='8' WHERE key='schema'")
    db = sqlite3.connect(tmp_path / "platform.sqlite3")
    db.execute("BEGIN")
    db.execute("CREATE TABLE inflight_calls (id INTEGER PRIMARY KEY)")  # migração interrompida: nunca confirmada
    db.close()  # sem COMMIT: o SQLite descarta
    m2 = Maestro(str(tmp_path))
    from maestro.platform.store import SCHEMA_VERSION
    assert m2.store.q("SELECT value FROM meta WHERE key='schema'")[0]["value"] == str(SCHEMA_VERSION)
    assert m2.store.q("SELECT name FROM sqlite_master WHERE name='budget_reservations'")  # v10 também aplicada
    cols = {r["name"] for r in m2.store.q("PRAGMA table_info(inflight_calls)")}
    assert {"user_id", "provider", "model", "est_usd", "started"} <= cols
    assert m2.store.spent_since(uid, 0) == 0.5  # dado antigo intacto


def _to_v10(m, uid, costs):
    for t in ("calls_nusd_ins", "calls_nusd_upd", "resv_nusd_ins"):
        m.store.x(f"DROP TRIGGER {t}")
    m.store.x("ALTER TABLE calls DROP COLUMN cost_nusd")
    m.store.x("ALTER TABLE budget_reservations DROP COLUMN nusd")
    for c in costs:
        m.store.x("INSERT INTO calls(run_id, user_id, step, provider, model, status, cost_est, created, attempts, "
                  "cost_known) VALUES (1,?,'r','openai','x','ok',?,1,1,1)", (uid, c))
    m.store.x("INSERT INTO budget_reservations VALUES ('t', ?, 0.3, 1, 'outra-maquina:1:x')", (uid,))
    m.store.x("UPDATE meta SET value='10' WHERE key='schema'")


@pytest.mark.parametrize("costs,nano", [
    ([0.1, 0.2], 300_000_000),                       # fracionários clássicos: soma exata
    ([0.1] * 10, 1_000_000_000),                     # soma de floats daria 0.9999999999999999
    ([1e-9, 2e-9, 3e-9], 6),                         # extremamente pequenos (resolução de 1 nano)
    ([4_999_999.123456789, 0.000000001], 4_999_999_123_456_790),  # grandes quantias, sem perder o nano
    ([-0.25, 0.5], 250_000_000)])                    # negativo (estorno/ajuste) somado corretamente
def test_v10_to_v11_migration_converts_money_to_exact_nano(tmp_path, monkeypatch, costs, nano):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    m = Maestro(str(tmp_path))
    uid = m.store.create_user("n@x.io", "senha-forte-123")
    _to_v10(m, uid, costs)
    m2 = Maestro(str(tmp_path))
    assert m2.store.spent_nusd_since(0, uid) == nano
    assert m2.store.reserved_nusd(uid) == 300_000_000  # reserva de outra máquina preservada e convertida
    assert m2.store.q("SELECT COUNT(*) AS n FROM calls WHERE cost_nusd IS NULL")[0]["n"] == 0


def test_every_write_path_keeps_the_integer_in_sync(tmp_path, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    m = Maestro(str(tmp_path))
    uid = m.store.create_user("w@x.io", "senha-forte-123")
    cid = m.store.x("INSERT INTO calls(run_id, user_id, step, provider, model, status, cost_est, created, attempts, "
                    "cost_known) VALUES (1,?,'r','openai','x','ok',0.7,1,1,1)", (uid,))
    m.store.x("UPDATE calls SET cost_est = 0.123456789 WHERE id = ?", (cid,))
    assert m.store.spent_nusd_since(0, uid) == 123_456_789 and m.store.spent_since(uid, 0) == 0.123456789


def test_failed_commit_rolls_back_and_store_stays_usable(tmp_path, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    m = Maestro(str(tmp_path))
    real = m.store._db

    class Flaky:  # o COMMIT falha uma vez (ex.: SQLITE_BUSY além do tempo, disco cheio)
        fail = True

        def __getattr__(self, k):
            return getattr(real, k)

        def execute(self, sql, *a):
            if sql == "COMMIT" and Flaky.fail:
                Flaky.fail = False
                raise sqlite3.OperationalError("database is locked")
            return real.execute(sql, *a)
    m.store._db = Flaky()
    with pytest.raises(sqlite3.OperationalError):
        with m.store.tx():
            m.store.x("INSERT INTO budget_reservations(token, user_id, usd, created, owner) VALUES ('z', 1, 9, 1, 'o')")
    assert not real.in_transaction
    with m.store.tx():  # antes: "cannot start a transaction within a transaction"
        pass
    assert m.store.reserved_nusd() == 0  # a reserva do COMMIT recusado NÃO ficou
