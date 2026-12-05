"""Suíte INDEPENDENTE do MAVE: confere a partir de efeitos observáveis (arquivos, saídas, hashes), não do que o motor diz."""
import copy
import secrets
import sys
import subprocess
import time

import pytest

pytest.importorskip("cryptography")
from maestro.platform import mave  # noqa: E402
from maestro.platform.orchestrator import PlatformError  # noqa: E402
from maestro.platform.services import Maestro  # noqa: E402


def make_project(tmp_path, failing=False, lint=False, secret=False, marker=None, prints_env=None, ruff_cfg=False):
    proj = tmp_path / "proj"
    (proj / "tests").mkdir(parents=True)
    (proj / "calc.py").write_text(("import os\n\n" if lint else "") + "def soma(a, b):\n    return a + b\n")
    body = "from calc import soma\n\n\ndef test_soma():\n    assert soma(2, 3) == %s\n" % ("6" if failing else "5")
    if marker:  # prova de execução real: o teste grava um valor imprevisível
        body += f"\n\ndef test_marker():\n    open({str(marker)!r}, 'w').write(open({str(marker) + '.nonce'!r}).read())\n"
    if prints_env:
        body += f"\n\ndef test_env():\n    import os\n    print('VALOR=' + os.environ.get({prints_env!r}, 'AUSENTE'))\n    " \
                f"print('MK=' + os.environ.get('MAESTRO_MASTER_KEY', 'AUSENTE'))\n    assert False\n"
    (proj / "tests" / "test_calc.py").write_text(body)
    (proj / "pyproject.toml").write_text("[project]\nname='p'\nversion='0'\n[tool.pytest.ini_options]\npythonpath=['.']\n"
                                         + ("[tool.ruff.lint]\nselect=['F401']\n" if ruff_cfg else ""))
    if secret:
        (proj / "config.py").write_text("TOKEN = 'ghp_" + "a1B2c3D4" * 5 + "'\n")
    subprocess.run("git init -q && git add -A && git -c user.email=a@b -c user.name=t commit -qm i", shell=True, cwd=proj, check=True)
    return proj


@pytest.fixture()
def m(tmp_path, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    monkeypatch.setenv("MAESTRO_MAVE_LOCAL_ROOTS", str(tmp_path))
    d = tmp_path / "dados"
    d.mkdir()
    return Maestro(str(d))


def wait(m, uid, rid, t=240):
    end = time.time() + t
    while time.time() < end:
        r = m.mave_run_detail(uid, rid)
        if r["status"] not in ("na fila", "executando"):
            return r
        time.sleep(0.3)
    raise AssertionError("validação não terminou")


def by_id(rep):
    return {r["id"]: r for r in rep["results"]}


# -- planejamento -------------------------------------------------------------------------------------------
def test_planning_follows_objective_and_discovery(tmp_path):
    proj = make_project(tmp_path)
    disc = mave.discover(proj)
    assert disc["languages"]["Python"] >= 2 and disc["tests"]["runner"] == "pytest" and disc["commit"]
    assert mave.interpret("verificar a segurança") == ["seguranca"]
    assert set(mave.interpret("validar tudo")) == set(mave.AREAS)
    ids = [c.id for c in mave.plan(disc, "testes", {"allow_exec": True})]
    assert ids == ["ambiente.dependencias", "testes.suite"]  # 2.0: ambiente conferido antes de rodar testes
    plan = {c.id: c for c in mave.plan(disc, "tudo", {})}
    assert "exec" in plan["testes.suite"].needs  # sem autorização, executar o projeto vira pendência
    assert plan["api_web.servico"].reason_if_skipped and plan["provedores.reais"].level == "real"


# -- execução real e fidelidade -------------------------------------------------------------------------------
def test_execution_is_real_and_permission_is_respected(m, tmp_path):
    marker = tmp_path / "marker.txt"
    nonce = secrets.token_hex(16)
    (tmp_path / "marker.txt.nonce").write_text(nonce)
    proj = make_project(tmp_path, marker=marker)
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    locked = m.mave_save_project(uid, {"name": "travado", "source": f"local:{proj}", "allow_exec": False})
    r = wait(m, uid, m.mave_start(uid, locked["id"], "rodar os testes")["run_id"])
    assert by_id(r["report"])["testes.suite"]["status"] == mave.NEED_AUTH and not marker.exists()  # nada executou
    ok = m.mave_save_project(uid, {"name": "liberado", "source": f"local:{proj}", "allow_exec": True})
    r = wait(m, uid, m.mave_start(uid, ok["id"], "rodar os testes")["run_id"])
    res = by_id(r["report"])["testes.suite"]
    assert marker.read_text() == nonce  # o teste do projeto REALMENTE rodou
    assert res["status"] == mave.LOCAL and res["evidence"]["exit_code"] == 0 and "2 passed" in res["evidence"]["output_tail"]
    assert res["level"] == mave.LEVELS["local"] and r["report"]["independent_report_check"] == "ok"


def test_verifier_does_not_trust_the_executor():
    lying = mave.Evidence("pytest", 0, 1.0, time.time(), "== 3 passed, 2 failed ==", "", 0, None)  # código 0 mas falhas
    assert mave.Verifier.passed("pytest", lying)[0] is False
    empty = mave.Evidence("pytest", 0, 1.0, time.time(), "no tests ran", "", 0, None)
    assert mave.Verifier.passed("pytest", empty)[0] is not True
    killed = mave.Evidence("x", 0, 1.0, time.time(), "ok\n[MAVE] interrompido: tempo esgotado", "", 0, None)
    assert mave.Verifier.passed("exit", killed)[0] is None


def test_report_check_catches_tampering_and_false_approvals(m, tmp_path):
    proj = make_project(tmp_path, failing=True)
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    p = m.mave_save_project(uid, {"name": "falha", "source": f"local:{proj}", "allow_exec": True})
    rep = wait(m, uid, m.mave_start(uid, p["id"], "testes")["run_id"])["report"]
    assert by_id(rep)["testes.suite"]["status"] == mave.FAIL  # falha detectada
    rep.pop("independent_report_check")
    assert mave.verify_report(rep) == []
    forged = copy.deepcopy(rep)
    for x in forged["results"]:
        x["status"] = mave.LOCAL  # alguém "aprova" na mão
    assert any("hash" in e for e in mave.verify_report(forged))
    forged["report_sha256"] = mave.report({"name": "falha"}, rep["objective"], rep["discovery"], [], {}, [], 0, 0)["report_sha256"]
    body = {k: v for k, v in forged.items() if k != "report_sha256"}
    import hashlib
    import json
    forged["report_sha256"] = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()
    assert any("evidência não sustenta" in e for e in mave.verify_report(forged))  # hash refeito não engana a evidência
    sim_as_real = copy.deepcopy(forged)
    sim_as_real["results"][0]["status"] = mave.REAL
    assert any("'real' com nível" in e for e in mave.verify_report(sim_as_real))


# -- correção autorizada, regressão e proteção dos testes ------------------------------------------------------
def test_autofix_with_regression_never_touches_tests(m, tmp_path):
    proj = make_project(tmp_path, lint=True, ruff_cfg=True)  # regras do projeto: F401 é defeito para ele
    (proj / "tests" / "test_calc.py").write_text("import os\n" + (proj / "tests" / "test_calc.py").read_text())
    subprocess.run("git -c user.email=a@b -c user.name=t commit -qam lint", shell=True, cwd=proj, check=True)
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    nofix = m.mave_save_project(uid, {"name": "sem", "source": f"local:{proj}", "allow_exec": True, "allow_fix": False})
    rep = wait(m, uid, m.mave_start(uid, nofix["id"], "qualidade do código")["run_id"])["report"]
    assert by_id(rep)["qualidade.ruff"]["status"] == mave.FAIL and not rep["fixes"]
    assert subprocess.run(["git", "diff", "--quiet"], cwd=proj).returncode == 0  # sem permissão: nada mudou
    fix = m.mave_save_project(uid, {"name": "com", "source": f"local:{proj}", "allow_exec": True, "allow_fix": True})
    rep = wait(m, uid, m.mave_start(uid, fix["id"], "qualidade e testes")["run_id"])["report"]
    f = rep["fixes"][0]
    assert f["files"] == ["calc.py"] and f["tests_protected"] == ["tests/test_calc.py"]
    assert "import os" in (proj / "tests" / "test_calc.py").read_text()  # teste intocado
    assert "import os" not in (proj / "calc.py").read_text()
    r = by_id(rep)["qualidade.ruff"]
    assert "após correção" in r["detail"] and r["before"]["exit_code"] != 0
    assert r["regression"]["status"] == mave.LOCAL  # regressão rodou depois da correção


# -- segurança e custos -----------------------------------------------------------------------------------------
def test_secrets_detected_masked_and_isolated(m, tmp_path, monkeypatch):
    monkeypatch.setenv("MAESTRO_MASTER_KEY", "")
    proj = make_project(tmp_path, secret=True, prints_env="PROJ_TOKEN")
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    p = m.mave_save_project(uid, {"name": "seg", "source": f"local:{proj}", "allow_exec": True})
    m.mave_save_secret(uid, "proj_token", "valor-super-secreto-123", p["id"])
    st = m.mave_state(uid)
    assert st["secrets"][0]["name"] == "PROJ_TOKEN" and "valor" not in str(st)
    rep = wait(m, uid, m.mave_start(uid, p["id"], "segurança e testes")["run_id"])["report"]
    res = by_id(rep)
    assert res["seguranca.segredos"]["status"] == mave.FAIL and "config.py: token GitHub" in res["seguranca.segredos"]["evidence"]["output_tail"]
    out = res["testes.suite"]["evidence"]["output_tail"]
    assert "VALOR=***" in out and "valor-super-secreto" not in str(rep)  # injetada no projeto, mascarada na evidência
    assert "MK=AUSENTE" in out  # o projeto não enxerga variáveis do MAESTRO
    other = m.store.create_user("b@x.io", "senha-forte-123")
    with pytest.raises(PlatformError):
        m.mave_run_detail(other, rep["run_id"])  # isolamento entre usuários
    assert m.mave_state(other)["secrets"] == []


def test_real_tests_need_budget_and_credentials(m, tmp_path):
    proj = make_project(tmp_path)
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    p = m.mave_save_project(uid, {"name": "maestro", "source": "maestro", "budget_usd": 0})
    rep = wait(m, uid, m.mave_start(uid, p["id"], "provedores de IA reais")["run_id"], 600)["report"]
    r = by_id(rep)["provedores.reais"]
    assert r["status"] == mave.NEED_AUTH and "orçamento" in r["detail"] and rep["spent_usd"] == 0
    assert by_id(rep)["provedores.simulados"]["status"] == mave.NEED_AUTH  # sem permissão de executar
    p2 = m.mave_save_project(uid, {"name": "externo", "source": f"local:{proj}", "budget_usd": 1})
    rep = wait(m, uid, m.mave_start(uid, p2["id"], "provedores reais")["run_id"])["report"]
    assert by_id(rep)["provedores.reais"]["status"] == mave.NOT_TESTED  # nada é simulado como "real"


def test_engine_real_runner_budget_and_spend_tracking(tmp_path):
    calls = []

    def runner(max_usd):
        calls.append(max_usd)
        return {"real": True, "total_cost_usd": 0.004, "providers": [
            {"provider": "openai", "model": "x", "checks": [{"check": "tarefa real", "ok": True, "detail": "395"}]}]}
    chk = [mave.Check("provedores.reais", "real", "provedores", "real", builtin="real_providers", needs=["budget"], cost_usd=0.01)]
    eng = mave.Engine(str(tmp_path), {"budget_usd": 0.02}, {}, real_runner=runner)
    res = eng.run(chk)["provedores.reais"]
    assert res["status"] == mave.REAL and calls == [0.02] and eng.spent == 0.004
    eng2 = mave.Engine(str(tmp_path), {"budget_usd": 0.02}, {}, real_runner=lambda u: {"real": False, "providers": [
        {"provider": "openai", "checks": [{"check": "x", "ok": True}]}]})
    assert eng2.run(chk)["provedores.reais"]["status"] != mave.REAL  # resultado de simulador não vira "real"


# -- operação: duplicidade, cancelamento, origens -------------------------------------------------------------
def test_duplicates_cancel_and_source_validation(m, tmp_path, monkeypatch):
    proj = make_project(tmp_path)
    (proj / "tests" / "test_lento.py").write_text("import time\n\ndef test_lento():\n    time.sleep(30)\n")
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    p = m.mave_save_project(uid, {"name": "lento", "source": f"local:{proj}", "allow_exec": True})
    rid = m.mave_start(uid, p["id"], "testes")["run_id"]
    with pytest.raises(PlatformError, match="duplicada"):
        m.mave_start(uid, p["id"], "testes")
    time.sleep(1.5)
    t0 = time.time()
    m.mave_cancel(uid, rid)
    r = wait(m, uid, rid, 60)
    assert time.time() - t0 < 20 and r["status"] == "cancelada"
    assert by_id(r["report"])["testes.suite"]["status"] == mave.INCOMPLETE
    for bad in ("http://github.com/a/b", "https://evil.com/a/b", "https://10.0.0.1/a/b", "local:/etc", "/tmp/x", "git@github.com:a/b"):
        with pytest.raises(PlatformError):
            m.mave_save_project(uid, {"name": "x", "source": bad})
    assert m.mave_save_project(uid, {"name": "gh", "source": "https://github.com/org/repo.git"})["source"].startswith("https://github.com/")


def test_self_validation_static_on_maestro(m):
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    p = m.mave_save_project(uid, {"name": "MAESTRO", "source": "maestro"})
    rep = wait(m, uid, m.mave_start(uid, p["id"], "estrutura e segurança")["run_id"], 600)["report"]
    res = by_id(rep)
    assert res["estrutura.python"]["status"] == mave.LOCAL and res["seguranca.segredos"]["status"] == mave.LOCAL
    assert res["seguranca.env"]["status"] == mave.LOCAL and rep["independent_report_check"] == "ok"
    assert rep["discovery"]["tests"]["runner"] == "pytest" and rep["version"]


def test_regressions_found_by_self_validation():
    """Defeitos que a autovalidação do MAVE encontrou nele mesmo (2026-11-29)."""
    skipped = mave.Evidence("pytest", 0, 1.0, time.time(), "ssss\n10 skipped in 0.5s", "", 0, None)
    ok, why = mave.Verifier.passed("pytest", skipped)
    assert ok is None and "ignorados" in why  # tudo ignorado = INCOMPLETO, não reprovado nem aprovado
    big = "57/57 verificações aprovadas\n" + "x" * 20000
    env = mave.Engine(".", {}, {})._env()  # mesmo ambiente do motor (Windows precisa de SYSTEMROOT e UTF-8)
    ev = mave.run_cmd([sys.executable, "-c", f"print({big!r})"], ".", env, 30, [])
    assert mave.Verifier.passed("scenarios", ev)[0] is True and mave.Verifier.integrity(ev)  # resumo no início


def test_test_files_protected_including_portuguese_names():
    for f in ("tests/test_a.py", "testes/x.py", "pkg/teste_calc.py", "a/b_test.py", "web/app.spec.ts", "conftest.py",
              "mobile_lab/exemplos/ola_python/teste_calc.py", "src/__tests__/x.js"):
        assert mave.TEST_FILE.search(f), f
    for f in ("calc.py", "tradw/engine.py", "contest.py", "testador/x.py"):
        assert not mave.TEST_FILE.search(f), f


def test_engine_does_not_write_into_validated_project(tmp_path):
    proj = make_project(tmp_path)
    chk = [mave.Check("x", "x", "estrutura", "local", [sys.executable, "-c", "import sys, os; os.makedirs(sys.argv[1], exist_ok=True)",
                                                       "{tmp}"], "exit")]
    mave.Engine(str(proj), {"allow_exec": True}, {}).run(chk)
    assert subprocess.run(["git", "status", "--porcelain"], cwd=proj, capture_output=True, text=True).stdout == ""


# -- integridade da evidência: o marcador de truncamento não é mais passe livre ---------------------------------------
def _ev(text, shown=None):
    import hashlib
    shown = text if shown is None else shown
    return mave.Evidence("pytest", 0, 1.0, time.time(), shown, hashlib.sha256(text.encode()).hexdigest(), len(text), None,
                         {"shown_sha256": hashlib.sha256(shown.encode()).hexdigest()})


def test_integrity_rejects_forged_truncation_marker():
    real = _ev("x" * 9000 + "\n== 1 failed ==", shown="x" * 2000 + "\n[… trecho omitido …]\n" + "== 1 failed ==")
    assert mave.Verifier.integrity(real)
    forged = mave.Evidence(**{**real.__dict__, "output_tail": real.output_tail.replace("1 failed", "9 passed")})
    assert not mave.Verifier.integrity(forged)  # antes: passava por conter o marcador
    no_hash = mave.Evidence(**{**real.__dict__, "extra": {}})
    assert not mave.Verifier.integrity(no_hash)  # truncado sem hash do trecho: não verificável
    planted = _ev("ok\n[… trecho omitido …]\n== 3 passed ==")  # a própria saída do projeto traz o marcador
    tampered = mave.Evidence(**{**planted.__dict__, "output_tail": planted.output_tail + "\n== 5 passed =="})
    assert mave.Verifier.integrity(planted) and not mave.Verifier.integrity(tampered)


def test_run_cmd_evidence_is_self_consistent_even_when_truncated(tmp_path):
    import sys
    ev = mave.run_cmd([sys.executable, "-c", "print('a' * 20000)"], str(tmp_path), None, 30, [], None)
    assert ev.output_bytes > len(ev.output_tail) and mave.Verifier.integrity(ev)
