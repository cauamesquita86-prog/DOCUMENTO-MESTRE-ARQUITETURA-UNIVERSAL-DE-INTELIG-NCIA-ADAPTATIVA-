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
