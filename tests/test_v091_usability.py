"""v0.9.1 — experiência do primeiro uso, exploração do roteador, diagnóstico sem segredos, cenários multimodelo."""
import json
import os
import subprocess
import sys
import time

import pytest

pytest.importorskip("cryptography")
from maestro.platform import router  # noqa: E402
from maestro.platform.services import Maestro  # noqa: E402
from maestro.platform.simulator import Simulator  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="module")
def sim():
    s = Simulator()
    yield s
    s.close()


@pytest.fixture()
def m(tmp_path, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    return Maestro(str(tmp_path))


def _cand(model, calls, ok, cost):
    return {"credential_id": 1, "credential": "c", "provider": model, "model": model, "credential_status": "conectada",
            "stats": {"calls": calls, "ok": ok, "mean_cost": cost, "mean_latency": 1.0} if calls else {}, "prefs": {}}


def test_router_explore_default_off_and_opt_in_puts_untried_first():
    cs = [_cand("barato", 10, 10, 0.0001), _cand("novo", 0, 0, None), _cand("pouco", 1, 1, 0.01)]
    assert router.rank(cs, "balanced")["ranking"][0]["model"] == "barato"  # comportamento anterior preservado
    r = router.rank(cs, "balanced", explore_min_calls=3)
    assert [x["model"] for x in r["ranking"]][:2] == ["novo", "pouco"] and r["ranking"][0]["exploring"]
    assert "exploração ativa" in r["note"]


def test_job_needs_confirmation_detail_reaches_the_interface(m, sim):
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    o = m.connect(uid, "openai", "o", "sim-key-aaaaaa", sim.base_url("openai"), trusted_base=True)
    j = m.submit_run(uid, {"mode": "single", "prompt": "1 + 1", "targets": [{"credential_id": o["id"], "model": "sim-gpt-a"}]})
    t = time.time()
    while not m.job(uid, j["id"]).view()["finished"] and time.time() - t < 10:
        time.sleep(0.05)
    v = m.job(uid, j["id"]).view()
    assert v["status"] == "falhou" and v["error_detail"]["needs_confirmation"]
    assert v["error_detail"]["detail"]["unknown_price"] == ["openai/sim-gpt-a"]


def test_connection_detail_grammar(m, sim):
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    c = m.connect(uid, "anthropic", "a", "sim-key-aaaaaa", sim.base_url("anthropic"), trusted_base=True)
    assert c["status_detail"] == "1 modelo acessível"


def test_diagnostic_report_has_no_secrets(tmp_path, sim, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    d = str(tmp_path / "data")
    os.makedirs(d)
    mm = Maestro(d)
    uid = mm.store.create_user("pessoa@empresa.example", "senha-forte-123")
    o = mm.connect(uid, "openai", "conexao-secreta", "sim-key-SEGREDO1234", sim.base_url("openai"), trusted_base=True)
    mm.run(uid, {"mode": "single", "prompt": "tarefa confidencial 2 + 2", "confirm_unknown_cost": True,
                 "targets": [{"credential_id": o["id"], "model": "sim-gpt-a"}]})
    mm.store.close()
    out = tmp_path / "rep.json"
    r = subprocess.run([sys.executable, "-m", "maestro", "platform-admin", "report", "--data", d, "--out", str(out)],
                       capture_output=True, text=True, cwd=ROOT, env={**os.environ, "PYTHONPATH": os.path.join(ROOT, "src")})
    assert r.returncode == 0, r.stdout + r.stderr
    txt = out.read_text()
    for secret in ("SEGREDO", "1234", "pessoa@", "empresa", "confidencial", "conexao-secreta"):
        assert secret not in txt
    rep = json.loads(txt)
    assert rep["accounts"] == 1 and rep["calls_by_provider"][0]["calls"] == 1 and rep["database_ok"]


def test_ui_has_explore_field_and_preflight_messages():
    js = open(os.path.join(ROOT, "src/maestro/web/platform.js"), encoding="utf-8").read()
    html = open(os.path.join(ROOT, "src/maestro/web/platform.html"), encoding="utf-8").read()
    assert 'name="explore"' in html and "explore:" in js
    assert "Marque pelo menos um modelo" in js and "Executar mesmo assim" in js
    assert "parts.filter(" in js  # regressão: nulos viravam o texto "null"


def test_multimodel_scenarios_script_all_pass(tmp_path):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts/multimodel_scenarios.py"), "--out", str(tmp_path)],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout[-2000:]
    data = json.loads((tmp_path / "scenarios.json").read_text())
    assert data["simulated"] is True and data["passed"] == data["total"] >= 57


def test_modes_benchmark_reproducible(tmp_path):
    outs = []
    for _ in range(2):
        subprocess.run([sys.executable, os.path.join(ROOT, "scripts/modes_benchmark.py"), "--tasks", "60", "--out", str(tmp_path)],
                       check=True, capture_output=True, timeout=120)
        outs.append(json.loads((tmp_path / "modes.json").read_text()))
    assert outs[0] == outs[1] and outs[0]["simulated"] is True


def test_workflow_approval_is_decided_once_under_concurrency(m):
    import threading
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    wf = m.save_workflow(uid, "w", {"max_steps": 6, "steps": [{"id": "h", "type": "approval", "message": "ok?"},
                                                              {"id": "fim", "type": "end"}]})
    run = m.start_workflow(uid, wf["id"], "x", {})
    assert run["status"] == "aguardando aprovação"
    res = []

    def go(d):
        try:
            res.append(m.decide_workflow(uid, run["id"], d)["status"])
        except Exception as exc:  # noqa: BLE001
            res.append("recusada: " + str(exc))
    ts = [threading.Thread(target=go, args=(d,)) for d in ("approve", "approve", "reject", "approve")]
    [t.start() for t in ts]
    [t.join() for t in ts]
    decided = [r for r in res if not r.startswith("recusada")]
    assert len(decided) == 1, res
    final = m.wf_run(uid, run["id"])
    decisions = [x for x in final["log"] if x.get("type") == "approval" and x["result"] in ("aprovado pelo usuário", "rejeitado")]
    assert len(decisions) == 1, final["log"]


def test_workflow_approval_stale_check_cannot_decide_twice(m, monkeypatch):
    """Determinístico: a 2ª aprovação viu o estado ANTIGO (corrida entre verificação e escrita) e deve ser recusada."""
    uid = m.store.create_user("b@x.io", "senha-forte-123")
    wf = m.save_workflow(uid, "w", {"max_steps": 6, "steps": [{"id": "h", "type": "approval", "message": "ok?"},
                                                              {"id": "fim", "type": "end"}]})
    run = m.start_workflow(uid, wf["id"], "x", {})
    stale = m.wf_run(uid, run["id"])
    assert m.decide_workflow(uid, run["id"], "approve")["status"] == "concluída"
    monkeypatch.setattr(m, "wf_run", lambda u, r: stale)
    with pytest.raises(Exception, match="já foi decidida"):
        m.decide_workflow(uid, run["id"], "approve")
    with pytest.raises(Exception, match="já foi decidida"):
        m.decide_workflow(uid, run["id"], "reject")


def _rated(model, n, s, cost=0.001):
    c = _cand(model, n, n, cost)
    if n:
        c["stats"].update(ratings=n, rating_sum=s)
    return c


def test_router_ucb_tries_unrated_then_trusts_evidence():
    # sem UCB, modelo sem notas fica "na média" e o barato bem avaliado vence; com UCB o sem notas é experimentado
    cs = [_rated("conhecido", 3, 2.0), _rated("novo", 0, 0.0)]
    assert router.rank(cs, "quality")["ranking"][0]["model"] == "conhecido"
    r = router.rank(cs, "quality", ucb=0.2)
    assert r["ranking"][0]["model"] == "novo" and "UCB" in r["ranking"][0]["sources"]["quality"] and "UCB" in r["note"]
    # com muitas notas, vence quem acerta mais, mesmo com UCB
    cs = [_rated("bom", 200, 180.0), _rated("ruim", 200, 100.0)]
    assert router.rank(cs, "quality", ucb=0.2)["ranking"][0]["model"] == "bom"


def test_auto_mode_accepts_ucb_option(m, sim):
    uid = m.store.create_user("u@x.io", "senha-forte-123")
    o = m.connect(uid, "openai", "o", "sim-key-aaaaaa", sim.base_url("openai"), trusted_base=True)
    rt = m.route(uid, {"strategy": "quality", "ucb": 0.2})
    assert "UCB" in rt["note"] and len(rt["ranking"]) == 2
    from maestro.platform.orchestrator import PlatformError
    with pytest.raises(PlatformError):
        m.route(uid, {"strategy": "quality", "ucb": "abc"})
    assert o


def test_validate_real_flow_against_simulator_is_labeled_not_real(m, sim):
    from maestro.platform.realcheck import run_validation, to_markdown
    uid = m.store.create_user("v@x.io", "senha-forte-123")
    o = m.connect(uid, "openai", "o", "sim-drip-key-SEGREDO99", sim.base_url("openai"), trusted_base=True)
    a = m.connect(uid, "anthropic", "a", "sim-drip-key-SEGREDO88", sim.base_url("anthropic"), trusted_base=True)
    m.set_price(uid, "openai", "sim-gpt-a", 1.0, 2.0)
    m.set_budget(uid, 9.0, 50.0, None, True)
    assert run_validation(m, uid, 0.05)["providers"] == []  # sem --include-local, simulador nunca entra
    rep = run_validation(m, uid, 0.05, {"anthropic": "sim-claude-a"}, include_local=True)
    assert rep["real"] is False
    by = {p["provider"]: {c["check"]: c["ok"] for c in p["checks"]} for p in rep["providers"]}
    for prov in ("openai", "anthropic"):
        for k in ("autenticação", "consulta de modelos", "tarefa real", "streaming", "cancelamento", "tratamento de erro"):
            assert by[prov][k] is True, (prov, k, rep)
    assert by["openai"]["custo registrado"] is True and by["anthropic"]["custo registrado"] is False  # sem preço = desconhecido
    assert rep["parallel"]["ok"] and rep["budget_check"]["ok"]
    assert m.store.budget(uid)["per_run"] == 9.0  # orçamento original restaurado
    md = to_markdown(rep)
    assert "SIMULADOR" in md and "SEGREDO" not in md and "v@x.io" not in md and "…" not in md
    assert o and a


def test_real_benchmark_tasks_have_programmatic_answers():
    import contextlib
    import io
    import re as _re
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import real_benchmark as rb
    cal, ev = rb.gen_tasks(100, 1), rb.gen_tasks(1, 3)
    assert {t["prompt"] for t in cal}.isdisjoint({t["prompt"] for t in ev})  # calibração ≠ avaliação
    assert sorted({t["cat"] for t in ev}) == sorted(["programacao", "analise_documentos", "raciocinio",
                                                      "pesquisa_estruturada", "resolucao_problemas", "planejamento"])
    for t in ev:
        if t["cat"] == "programacao":  # o gabarito é a saída real do programa
            code = _re.search(r"```python\n(.*?)```", t["prompt"], _re.S).group(1)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                exec(code, {})  # noqa: S102 — código gerado pelo próprio teste
            assert buf.getvalue().strip() == t["answer"]
    assert rb.correct({"answer": "Carla"}, "blá\nRESPOSTA: **carla**") and not rb.correct({"answer": "7"}, "RESPOSTA: 8")


def test_real_benchmark_end_to_end_on_simulator_is_labeled(tmp_path, sim, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    d = str(tmp_path / "d")
    os.makedirs(d)
    mm = Maestro(d)
    uid = mm.store.create_user("b@x.io", "senha-forte-123")
    mm.connect(uid, "openai", "o", "sim-key-aaaaaa", sim.base_url("openai"), trusted_base=True)
    mm.connect(uid, "gemini", "g", "sim-key-bbbbbb", sim.base_url("gemini"), trusted_base=True)
    for p, mo in (("openai", "sim-gpt-a"), ("gemini", "sim-gemini-a")):
        mm.set_price(uid, p, mo, 1, 2)
    mm.store.close()
    base = [sys.executable, os.path.join(ROOT, "scripts/real_benchmark.py"), "--email", "b@x.io", "--data", d,
            "--model", "openai=sim-gpt-a", "--model", "gemini=sim-gemini-a", "--out", str(tmp_path), "--per-cat", "1"]
    env = {**os.environ, "PWX": "senha-forte-123"}
    r = subprocess.run(base + ["--max-usd", "1", "--yes"], capture_output=True, text=True, input="senha-forte-123\n",
                       env=env, timeout=120, encoding="utf-8")
    assert r.returncode == 1 and "sem conexão real" in r.stdout  # sem --include-local o simulador nunca é usado
    r = subprocess.run(base + ["--max-usd", "1", "--yes", "--include-local", "--password-env", "PWX"],
                       capture_output=True, text=True, env=env, timeout=120, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    md = next(tmp_path.glob("SIMULADO_REAL_BENCH_*.md")).read_text(encoding="utf-8")
    assert "SIMULADOR (não conta como resultado real)" in md and "consolidação" in md and "roteamento" in md
    assert not list(tmp_path.glob("REAL_*.md"))


def test_enterprise_demo_runs_all_acts_labeled_simulated():
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts/demo_empresarial.py")], capture_output=True, text=True,
                       timeout=120, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert all(f"ATO {i} " in r.stdout for i in range(1, 11)) and "SIMULADOS" in r.stdout
    assert "RECUSADA antes de chamar" in r.stdout and "após reabrir: aguardando aprovação" in r.stdout
    cipher = r.stdout.split("como a chave fica no disco (início): ")[1].split("…")[0]
    assert "sim-key" not in cipher and cipher.startswith("b'gAAAA")  # token Fernet, não a chave


def test_validate_real_cli_end_to_end(tmp_path, sim, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    d = str(tmp_path / "d")
    os.makedirs(d)
    mm = Maestro(d)
    uid = mm.store.create_user("c@x.io", "senha-forte-123")
    mm.connect(uid, "openai", "o", "sim-drip-key-SEGREDO77", sim.base_url("openai"), trusted_base=True)
    mm.set_price(uid, "openai", "sim-gpt-a", 1, 2)
    mm.store.close()
    out = tmp_path / "v.md"
    cmd = [sys.executable, "-m", "maestro", "platform-admin", "validate-real", "--data", d, "--email", "c@x.io",
           "--max-usd", "0.05", "--out", str(out), "--yes"]
    env = {**os.environ, "PYTHONPATH": os.path.join(ROOT, "src"), "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run(cmd, input="senha-errada\n", capture_output=True, text=True, env=env, timeout=60, encoding="utf-8")
    assert r.returncode == 1 and "incorretos" in r.stdout
    r = subprocess.run(cmd + ["--include-local"], input="senha-forte-123\n", capture_output=True, text=True, env=env,
                       timeout=120, encoding="utf-8")
    txt = out.read_text(encoding="utf-8")
    assert "SIMULADOR" in txt and "SEGREDO" not in txt and "c@x.io" not in txt, r.stdout + r.stderr
    assert "| openai | sim-gpt-a | tarefa real | APROVADO" in txt
