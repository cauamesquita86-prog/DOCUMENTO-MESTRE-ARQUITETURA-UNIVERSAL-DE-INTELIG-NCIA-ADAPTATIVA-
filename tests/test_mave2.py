"""MAVE 2.0 — arquitetura, diagnóstico causal, correção proporcional/reversível, ambiente, memória, cenários adversariais.
Tudo verificado por efeitos observáveis (arquivos, git, saídas), não pelo que o motor declara."""
import json
import subprocess
import sys
import time

import pytest

pytest.importorskip("cryptography")
from maestro.platform import mave  # noqa: E402
from maestro.platform.mave_arch import ArchModel  # noqa: E402
from maestro.platform.mave_diag import diagnose  # noqa: E402
from maestro.platform.services import Maestro  # noqa: E402

GIT = "git -c user.email=a@b -c user.name=t"


def repo(tmp_path, files: dict, name="proj"):
    root = tmp_path / name
    for rel, txt in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(txt, encoding="utf-8")
    subprocess.run(f"git init -q && git add -A && {GIT} commit -qm i", shell=True, cwd=root, check=True)
    return root


PY = "[project]\nname='p'\nversion='0'\n[tool.pytest.ini_options]\npythonpath=['.']\n[tool.ruff.lint]\nselect=['F401']\n"


@pytest.fixture()
def m(tmp_path, monkeypatch):
    monkeypatch.delenv("MAESTRO_MASTER_KEY", raising=False)
    monkeypatch.setenv("MAESTRO_MAVE_LOCAL_ROOTS", str(tmp_path))
    d = tmp_path / "dados"
    d.mkdir()
    return Maestro(str(d))


def run(m, uid, proj, objective, **perm):
    p = m.mave_save_project(uid, {"name": proj.name, "source": f"local:{proj}", **perm})
    rid = m.mave_start(uid, p["id"], objective)["run_id"]
    end = time.time() + 240
    while time.time() < end:
        r = m.mave_run_detail(uid, rid)
        if r["status"] not in ("na fila", "executando"):
            return p, r["report"]
        time.sleep(0.3)
    raise AssertionError("não terminou")


def res(rep, cid):
    return next(r for r in rep["results"] if r["id"] == cid)


# -- inteligência arquitetural ------------------------------------------------------------------------------------
def test_architecture_model_is_evidence_based(tmp_path):
    root = repo(tmp_path, {
        "app/__init__.py": "", "app/a.py": "from app import b\n", "app/b.py": "import app.c\nimport numpy\n",
        "app/c.py": "x = 1\n", "app/d.py": "from app import e\n", "app/e.py": "from app import d\n",
        "app/f.py": "def g():\n    from app import a\n    return a\n", "tests/test_c.py": "from app import c\n"})
    am = ArchModel(root)
    assert am.edges["app.a"]["app.b"] == "app/a.py:1" and am.edges["app.b"]["app.c"] == "app/b.py:1"  # origem rastreável
    assert am.external["app.b"] == {"numpy"} and "numpy" not in am.modules  # dependência externa separada
    assert am.cycles() == [["app.d", "app.e"]]  # ciclo real; o import tardio de f não fecha ciclo
    assert ("app.f", "app.a") in am.lazy
    imp = am.impact("app.c")
    assert set(imp["direct_dependents"]) == {"app.b", "tests.test_c"} and "app.a" in am.dependents("app.c")
    assert imp["tests"] == ["tests.test_c"]
    assert am.impact("nao.existe") == {"module": "nao.existe", "known": False}  # nada inventado


# -- diagnóstico causal ------------------------------------------------------------------------------------------
def test_causal_diagnosis_correlates_and_never_overclaims():
    lines = ["app/config.py:12: KeyError",
             "FAILED tests/test_api.py::test_a - KeyError: 'DATABASE_URL'",
             "FAILED tests/test_api.py::test_b - KeyError: 'DATABASE_URL'",
             "FAILED tests/test_api.py::test_c - KeyError: 'DATABASE_URL'",
             "FAILED tests/test_x.py::test_d - AssertionError",
             "E   ModuleNotFoundError: No module named 'requests'",
             "ERROR tests/test_net.py - ModuleNotFoundError: No module named 'requests'"]
    issues = diagnose(lines, "pytest -q")
    common = next(i for i in issues if i["affected_count"] == 3)
    assert "causa comum" in common["probable_cause"] and common["status"] == "HIPÓTESE" and common["location"] == "app/config.py:12"
    assert common["alternatives"] and common["proof_needed"]
    dep = next(i for i in issues if "ausente" in i["description"])
    assert "requests" in dep["probable_cause"] and dep["severity"] == "alta"
    lone = next(i for i in issues if i["affected"] == ["tests/test_x.py::test_d"])
    assert lone["status"] == "INCONCLUSIVO" and lone["confidence"] == "nenhuma"  # sem mensagem: não chuta causa
    assert all(i["status"] in ("HIPÓTESE", "INCONCLUSIVO") for i in issues)  # nada nasce "confirmado"


def test_failure_diagnosis_end_to_end_with_component_mapping(m, tmp_path):
    proj = repo(tmp_path, {"pyproject.toml": PY, "svc.py": "def cfg():\n    return {}['URL']\n",
                           "tests/test_svc.py": "from svc import cfg\n\ndef test_1():\n    cfg()\n\ndef test_2():\n    cfg()\n"})
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    _p, rep = run(m, uid, proj, "testes", allow_exec=True)
    assert res(rep, "testes.suite")["status"] == mave.FAIL
    it = next(i for i in rep["issues"] if i["affected_count"] == 2)
    assert it["component"] == "svc" and it["location"].startswith("svc.py:")  # liga a falha ao componente real
    assert rep["architecture"]["modules"] >= 1


# -- integridade (P0) --------------------------------------------------------------------------------------------
def test_lint_count_comes_from_tool_summary_not_truncated_evidence():
    ev = mave.Evidence("ruff", 1, 0.1, time.time(), "x.py:1:1: F401 ...\n[… trecho omitido …]\nFound 1369 errors.", "", 0, None,
                       {"lint_count": 3})
    assert mave.Verifier.passed("ruff", ev) == (False, "1369 apontamentos")


def test_report_version_flags_uncommitted_changes(m, tmp_path):
    proj = repo(tmp_path, {"pyproject.toml": PY, "a.py": "x = 1\n"})
    (proj / "a.py").write_text("x = 2\n")
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    _p, rep = run(m, uid, proj, "estrutura")
    assert "alteração(ões) não commitada(s)" in rep["version"] and rep["worktree"]["dirty"] == 1


def test_no_project_lint_config_means_conservative_rules(tmp_path):
    root = repo(tmp_path, {"pyproject.toml": "[project]\nname='p'\nversion='0'\n", "a.py": "import os\n"})
    c = next(c for c in mave.plan(mave.discover(root), "qualidade", {}) if c.id == "qualidade.ruff")
    assert "--isolated" in c.cmd and "E9,F63,F7,F82" in c.cmd and "conservadoras" in c.title


# -- correção proporcional, reversível, que preserva terceiros ----------------------------------------------------
def _lint_proj(tmp_path, n=3, extra=None):
    files = {"pyproject.toml": PY, **{f"m{i}.py": "import os\n\ndef f():\n    return 1\n" for i in range(n)},
             "tests/test_m.py": "".join(f"import m{i}\n" for i in range(n)) + "\ndef test_ok():\n    assert m0.f() == 1\n"}
    files.update(extra or {})
    return repo(tmp_path, files)


def test_broad_fix_becomes_proposal_and_changes_nothing(m, tmp_path):
    proj = _lint_proj(tmp_path, 3)
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    _p, rep = run(m, uid, proj, "qualidade e testes", allow_exec=True, allow_fix=True, max_fix_files=1)
    f = rep["fixes"][0]
    assert f["state"] == "AGUARDANDO AUTORIZAÇÃO" and len(f["proposal_files"]) == 3 and "limite" in f["reason"]
    assert subprocess.run(["git", "status", "--porcelain"], cwd=proj, capture_output=True, text=True).stdout == ""


def test_fix_preserves_third_party_changes_and_skips_untested_files(m, tmp_path):
    proj = _lint_proj(tmp_path, 2, {"orphan.py": "import os\n"})  # orphan: nenhum teste o importa
    (proj / "m1.py").write_text("import os\n\ndef f():\n    return 1  # edição de outra pessoa\n", encoding="utf-8")
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    _p, rep = run(m, uid, proj, "qualidade e testes", allow_exec=True, allow_fix=True)
    f = rep["fixes"][0]
    assert f["files"] == ["m0.py"] and f["state"] == "PARCIALMENTE VALIDADA"  # resolveu m0; restam apontamentos excluídos
    assert "m1.py" in f["excluded"]["alterados por terceiros antes da correção"]
    assert "orphan.py" in f["excluded"]["sem testes que exercitem o arquivo (regressão não detectável)"]
    # o arquivo de terceiros fica EXATAMENTE como a pessoa deixou (nem a parte que o MAVE "corrigiria" é tocada)
    assert (proj / "m1.py").read_text(encoding="utf-8") == "import os\n\ndef f():\n    return 1  # edição de outra pessoa\n"
    assert "import os" in (proj / "orphan.py").read_text()
    assert "import os" not in (proj / "m0.py").read_text()


def test_fix_that_causes_regression_is_reverted_only_for_its_files(m, tmp_path):
    proj = repo(tmp_path, {"pyproject.toml": PY, "calc.py": "import os\n\ndef f():\n    return 1\n",
                           "tests/test_calc.py": "import calc\n\ndef test_reexporta_os():\n    assert hasattr(calc, 'os')\n"})
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    _p, rep = run(m, uid, proj, "qualidade e testes", allow_exec=True, allow_fix=True)
    f = rep["fixes"][0]
    assert f["state"] == "REVERTIDA" and "regressão" in f["reason"]
    assert "import os" in (proj / "calc.py").read_text()  # estado anterior restaurado
    assert res(rep, "qualidade.ruff")["regression"]["status"] == mave.FAIL
    assert rep["independent_report_check"] == "ok"


def test_verify_report_rejects_approved_fix_without_regression():
    rep = {"results": [{"id": "qualidade.ruff", "status": mave.LOCAL, "level": mave.LEVELS["static"], "evidence": None}],
           "fixes": [{"check": "qualidade.ruff", "state": "APROVADA", "files": ["a.py"], "diff_sha256": "x"}], "issues": []}
    body = dict(rep)
    import hashlib
    rep["report_sha256"] = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()
    probs = mave.verify_report(rep)
    assert any("sem regressão" in p for p in probs) and any("sem evidência" in p for p in probs)


# -- ambiente reproduzível ---------------------------------------------------------------------------------------
def test_missing_dependency_detected_and_installed_only_with_permission(m, tmp_path):
    dep = tmp_path / "localdep"
    (dep / "localdep_mave").mkdir(parents=True)
    (dep / "localdep_mave" / "__init__.py").write_text("VALOR = 42\n")
    (dep / "pyproject.toml").write_text("[build-system]\nrequires=['setuptools']\nbuild-backend='setuptools.build_meta'\n"
                                        "[project]\nname='localdep-mave'\nversion='0.1'\n")
    proj = repo(tmp_path, {"pyproject.toml": "[project]\nname='p'\nversion='0'\n[tool.pytest.ini_options]\npythonpath=['.']\n",
                           "requirements.txt": f"localdep-mave @ file://{dep}\n",
                           "tests/test_dep.py": "def test_dep():\n    import localdep_mave\n    assert localdep_mave.VALOR == 42\n"})
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    _p, rep = run(m, uid, proj, "testes", allow_exec=True)
    env = res(rep, "ambiente.dependencias")
    assert env["status"] == mave.INCOMPLETE and "localdep-mave" in env["detail"] and "autorize" in env["detail"], env
    assert any("localdep" in i["probable_cause"] for i in rep["issues"])  # diagnóstico liga a falha à dependência
    _p, rep = run(m, uid, proj, "testes", allow_exec=True, allow_install=True)
    assert res(rep, "ambiente.dependencias")["status"] == mave.LOCAL, res(rep, "ambiente.dependencias")["evidence"]["output_tail"]
    assert res(rep, "testes.suite")["status"] == mave.LOCAL and rep["environment"]["freeze_sha256"]
    assert "mave-venv-" in rep["environment"]["python"]  # instalado em ambiente isolado, não no Python do sistema
    import importlib.util
    assert importlib.util.find_spec("localdep_mave") is None


# -- serviço que inicia mas não responde ---------------------------------------------------------------------------
def test_declared_service_that_never_answers_is_reported(m, tmp_path):
    decl = {"start": [sys.executable, "-c", "import time; time.sleep(60)"], "health": "http://127.0.0.1:9/", "wait_s": 2,
            "routes": ["/"]}
    proj = repo(tmp_path, {"maestro-validate.json": json.dumps(decl), "a.py": "x = 1\n"})
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    _p, rep = run(m, uid, proj, "api", allow_exec=True)
    r = res(rep, "api_web.servico")
    assert r["status"] == mave.FAIL and "sem resposta" in r["evidence"]["output_tail"]


# -- memória técnica ---------------------------------------------------------------------------------------------
def test_technical_memory_records_with_confidence_and_can_be_invalidated(m, tmp_path):
    proj = repo(tmp_path, {"pyproject.toml": PY, "svc.py": "def cfg():\n    return {}['URL']\n",
                           "tests/test_svc.py": "from svc import cfg\n\ndef test_1():\n    cfg()\n"})
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    p, rep1 = run(m, uid, proj, "testes", allow_exec=True)
    rid2 = m.mave_start(uid, p["id"], "testes")["run_id"]
    while m.mave_run_detail(uid, rid2)["status"] in ("na fila", "executando"):
        time.sleep(0.3)
    rep2 = m.mave_run_detail(uid, rid2)["report"]
    kn = m.mave_knowledge(uid, p["id"])
    assert kn and kn[0]["kind"] == "hipótese" and kn[0]["seen"] == 2  # recorrência contada, nunca promovida a fato
    assert any(i.get("memory") for i in rep2["issues"])  # usada como contexto, não como regra
    m.mave_invalidate_knowledge(uid, kn[0]["id"])
    assert m.mave_knowledge(uid, p["id"]) == []
    other = m.store.create_user("b@x.io", "senha-forte-123")
    from maestro.platform.orchestrator import PlatformError
    with pytest.raises(PlatformError):
        m.mave_knowledge(other, p["id"])  # isolamento entre usuários
    assert rep1["issues"]


def test_plan_detail_declares_uncertainty_instead_of_guessing():
    d = mave.plan_detail("xyzzy plugh", [])
    assert d["uncertainty"] and d["areas"] == ["estrutura", "testes", "seguranca"]
    assert mave.plan_detail("validar a segurança", [])["uncertainty"] is None


def test_architecture_paths_are_posix_and_accept_windows_separators(tmp_path):
    """No Windows o ruff e o sistema devolvem caminhos com '\\'; o modelo deve casar os dois formatos."""
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("")
    (tmp_path / "pkg" / "m.py").write_text("X = 1\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_m.py").write_text("from pkg import m\n")
    arch = ArchModel(tmp_path)
    assert all("\\" not in i["file"] for i in arch.modules.values())
    assert arch.owner_of("pkg\\m.py") == arch.owner_of("pkg/m.py") == "pkg.m"
    assert arch.tests_covering("pkg.m") == ["tests.test_m"]


def test_architecture_evidence_is_first_line_and_lazy_rules(tmp_path):
    """A evidência de cada dependência é a PRIMEIRA linha que a cria; import em função só é 'tardio' se não houver
    o mesmo import no nível do módulo (em qualquer posição, inclusive dentro de if/try/with/class)."""
    (tmp_path / "p").mkdir()
    for n in ("__init__", "a", "b", "c"):
        (tmp_path / "p" / f"{n}.py").write_text("", encoding="utf-8")
    (tmp_path / "p" / "m.py").write_text(
        "def f():\n    from p import a\n"                     # linha 2: só em função → tardio
        "def g():\n    import p.b\n"                          # linha 4: em função…
        "try:\n    import p.b\nexcept ImportError:\n    pass\n"  # linha 6: …mas também no módulo → não tardio
        "class K:\n    if True:\n        from p import c\n",  # linha 11: corpo de classe = carga
        encoding="utf-8")
    arch = ArchModel(tmp_path)
    e = arch.edges["p.m"]
    assert e["p.a"] == "p/m.py:2" and e["p.b"] == "p/m.py:4" and e["p.c"] == "p/m.py:11"
    assert arch.lazy == {("p.m", "p.a")}


# -- decisão explícita sobre propostas e painel ----------------------------------------------------------------
def _wait(m, uid, rid):
    end = time.time() + 240
    while time.time() < end:
        r = m.mave_run_detail(uid, rid)
        if r["status"] not in ("na fila", "executando"):
            return r
        time.sleep(0.3)
    raise AssertionError("não terminou")


def test_approved_proposal_applies_only_to_approved_files_and_is_decided_once(m, tmp_path):
    from maestro.platform.services import PlatformError
    proj = _lint_proj(tmp_path, 3)
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    p, rep = run(m, uid, proj, "qualidade e testes", allow_exec=True, allow_fix=True, max_fix_files=1)
    first = m.mave_state(uid)["runs"][0]["id"]
    assert rep["fixes"][0]["state"] == "AGUARDANDO AUTORIZAÇÃO"
    ov = m.mave_overview(uid)
    assert [(x["run"], x["index"], x["files"]) for x in ov["pending_proposals"]] == [(first, 0, 3)]
    # a proposta no relatório guardado é editada para aprovar só 2 dos 3 (simula proposta parcial): o 3º fica fora
    r = m.mave_run_detail(uid, first)
    r["report"]["fixes"][0]["proposal_files"] = ["m0.py", "m1.py"]
    m.store.x("UPDATE mave_runs SET report=? WHERE id=?", (json.dumps(r["report"]), first))
    out = m.mave_decide_fix(uid, first, 0, "aprovar")
    new = _wait(m, uid, out["run_id"])["report"]
    fix = new["fixes"][0]
    assert sorted(fix["files"]) == ["m0.py", "m1.py"] and fix["approved_scope"]["outside_scope_skipped"] == ["m2.py"]
    assert "import os" in (proj / "m2.py").read_text(encoding="utf-8")       # fora do escopo: intocado
    assert "import os" not in (proj / "m0.py").read_text(encoding="utf-8")
    with pytest.raises(PlatformError, match="já foi decidida"):
        m.mave_decide_fix(uid, first, 0, "rejeitar")
    ov = m.mave_overview(uid)
    assert ov["pending_proposals"] == [] and ov["decisions"][0]["decision"] == "aprovar"
    assert ov["decisions"][0]["new_run"] == out["run_id"]
    assert any(a["action"] == "mave.fix_aprovar" for a in m.store.q("SELECT action FROM audit WHERE user_id=?", (uid,)))


def test_rejected_proposal_changes_nothing_and_is_remembered(m, tmp_path):
    from maestro.platform.services import PlatformError
    proj = _lint_proj(tmp_path, 3)
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    p, _rep = run(m, uid, proj, "qualidade e testes", allow_exec=True, allow_fix=True, max_fix_files=1)
    rid = m.mave_state(uid)["runs"][0]["id"]
    with pytest.raises(PlatformError, match="aprovar' ou 'rejeitar"):
        m.mave_decide_fix(uid, rid, 0, "talvez")
    with pytest.raises(PlatformError, match="não encontrada"):
        m.mave_decide_fix(uid, rid, 9, "rejeitar")
    assert m.mave_decide_fix(uid, rid, 0, "rejeitar") == {"decision": "rejeitar"}
    assert len(m.mave_state(uid)["runs"]) == 1  # nada novo foi executado
    assert subprocess.run(["git", "status", "--porcelain"], cwd=proj, capture_output=True, text=True).stdout == ""
    k = m.mave_knowledge(uid, p["id"])
    assert any(x["kind"] == "estratégia rejeitada" and x["confidence"] == "decisão humana" for x in k)
    other = m.store.create_user("b@x.io", "senha-forte-123")  # outra conta não decide propostas alheias
    with pytest.raises(PlatformError, match="não encontrada"):
        m.mave_decide_fix(other, rid, 0, "aprovar")


def test_only_waiting_proposals_can_be_decided(m, tmp_path):
    from maestro.platform.services import PlatformError
    proj = _lint_proj(tmp_path, 1)
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    _p, rep = run(m, uid, proj, "qualidade e testes", allow_exec=True, allow_fix=True)
    assert rep["fixes"][0]["state"] != "AGUARDANDO AUTORIZAÇÃO"
    rid = m.mave_state(uid)["runs"][0]["id"]
    with pytest.raises(PlatformError, match="só propostas AGUARDANDO"):
        m.mave_decide_fix(uid, rid, 0, "aprovar")
    ov = m.mave_overview(uid)
    assert ov["projects"][0]["run"] == rid and ov["totals"]["execuções"] == 1 and ov["integrations"] == []


def test_simultaneous_decisions_on_the_same_proposal_accept_exactly_one(m, tmp_path):
    """Duas decisões ao mesmo tempo (o servidor atende em paralelo) não podem ser aceitas as duas: antes, 'aprovar' e
    'rejeitar' simultâneos passavam, a correção era aplicada E a memória registrava a proposta como rejeitada."""
    import threading

    from maestro.platform.services import PlatformError
    proj = _lint_proj(tmp_path, 3)
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    p, _rep = run(m, uid, proj, "qualidade e testes", allow_exec=True, allow_fix=True, max_fix_files=1)
    rid = m.mave_state(uid)["runs"][0]["id"]
    results, bar = [], threading.Barrier(2)

    def decide(d):
        bar.wait()
        try:
            results.append(("ok", d, m.mave_decide_fix(uid, rid, 0, d)))
        except PlatformError as exc:
            results.append(("erro", d, str(exc)))
    threads = [threading.Thread(target=decide, args=(d,)) for d in ("aprovar", "rejeitar")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    ok = [r for r in results if r[0] == "ok"]
    assert len(ok) == 1 and "já foi decidida" in next(r for r in results if r[0] == "erro")[2]
    winner = ok[0][1]
    assert m.mave_run_detail(uid, rid)["report"]["fixes"][0]["decision"]["decision"] == winner
    rejected = [k for k in m.mave_knowledge(uid, p["id"]) if k["kind"] == "estratégia rejeitada"]
    runs = m.mave_state(uid)["runs"]
    if winner == "aprovar":
        assert rejected == [] and len(runs) == 2
        _wait(m, uid, runs[0]["id"])
    else:
        assert len(rejected) == 1 and len(runs) == 1


def test_approval_that_cannot_start_leaves_the_proposal_pending(m, tmp_path, monkeypatch):
    from maestro.platform.services import PlatformError
    proj = _lint_proj(tmp_path, 3)
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    _p, _rep = run(m, uid, proj, "qualidade e testes", allow_exec=True, allow_fix=True, max_fix_files=1)
    rid = m.mave_state(uid)["runs"][0]["id"]

    def busy(*a, **k):
        raise PlatformError("já existe uma validação em andamento para este projeto (proteção contra execução duplicada)")
    monkeypatch.setattr(m, "mave_start", busy)
    with pytest.raises(PlatformError, match="em andamento"):
        m.mave_decide_fix(uid, rid, 0, "aprovar")
    assert "decision" not in m.mave_run_detail(uid, rid)["report"]["fixes"][0]   # nada ficou "aprovado" sem execução
    assert m.mave_overview(uid)["pending_proposals"][0]["run"] == rid
    monkeypatch.undo()
    assert m.mave_decide_fix(uid, rid, 0, "rejeitar") == {"decision": "rejeitar"}  # continua decidível


def test_deleting_a_project_deletes_its_memory_so_a_new_project_cannot_inherit_it(m):
    """O SQLite reaproveita o id do último projeto apagado: sem apagar a memória técnica junto, o projeto NOVO passava
    a mostrar as hipóteses do ANTIGO (contaminação de memória entre projetos)."""
    uid = m.store.create_user("a@x.io", "senha-forte-123")
    old = m.mave_save_project(uid, {"name": "antigo", "source": "maestro"})
    m.store.x("INSERT INTO mave_knowledge(user_id, project_id, kind, signature, summary, evidence_run, confidence, created, "
              "updated) VALUES (?,?,?,?,?,?,?,?,?)", (uid, old["id"], "hipótese", "P-x", "do antigo", 1, "baixa", 0, 0))
    m.mave_delete_project(uid, old["id"])
    new = m.mave_save_project(uid, {"name": "novo", "source": "maestro"})
    assert m.mave_knowledge(uid, new["id"], include_invalid=True) == []
    assert m.store.q("SELECT COUNT(*) n FROM mave_knowledge WHERE user_id=?", (uid,))[0]["n"] == 0
