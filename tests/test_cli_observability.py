"""CLI do visitante e logs estruturados."""
import io
import json
import logging
import os
import subprocess
import sys
from pathlib import Path

from maestro import Coordinator, FixedRouter, FunctionSpecialist, Task
from maestro.observability import configure_logging

SRC = str(Path(__file__).resolve().parents[1] / "src")
ENV = dict(os.environ, PYTHONPATH=SRC + os.pathsep + os.environ.get("PYTHONPATH", ""), PYTHONIOENCODING="utf-8")


def run(*args, timeout=120):
    return subprocess.run([sys.executable, "-m", "maestro", *args], capture_output=True, text=True,
                          encoding="utf-8", env=ENV, timeout=timeout)


def test_doctor_passes():
    r = run("doctor")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "isolamento por processo" in r.stdout and "Ambiente pronto." in r.stdout


def test_demo_runs_real_failures_and_is_quiet_on_stderr():
    r = run("demo", "--tasks", "12")
    assert r.returncode == 0, r.stderr
    assert "12 tarefas" in r.stdout and "travado" in r.stdout and "'chain': True" in r.stdout
    assert "falha técnica" not in r.stderr  # biblioteca não imprime sem configuração de logging


def test_cli_rejects_bad_arguments():
    assert run("demo", "--tasks", "0").returncode != 0
    assert run("nao-existe").returncode != 0


def test_structured_json_logs_with_redaction(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-proj-" + "Z" * 30)  # fictícia
    buf = io.StringIO()
    configure_logging("INFO", json_format=True, stream=buf)
    try:
        def leaky(t):
            raise RuntimeError("falhou com chave sk-proj-" + "Z" * 30)
        Coordinator([FunctionSpecialist("f", ("*",), leaky)], FixedRouter("f"), breaker_threshold=1).run(Task("1", "x", None, 1))
    finally:
        logging.getLogger("maestro").handlers = [h for h in logging.getLogger("maestro").handlers
                                                 if not getattr(h, "_maestro", False)]
    lines = [json.loads(line) for line in buf.getvalue().splitlines()]
    assert {"falha técnica", "evento circuit_open"} <= {r["message"] for r in lines}
    tech = next(r for r in lines if r["message"] == "falha técnica")
    assert tech["specialist"] == "f" and tech["error_kind"] == "error" and tech["maestro_execution"]
    assert "Z" * 30 not in buf.getvalue()


def test_status_snapshot():
    c = Coordinator([FunctionSpecialist("a", ("*",), lambda t: 1)], FixedRouter("a"))
    c.run(Task("1", "x", None, 1))
    st = c.status()
    assert st["counters"]["runs"] == 1 and st["counters"]["successes"] == 1
    assert st["specialists"][0]["circuit"]["state"] == "closed"


def test_regression_cli_works_without_platform_extra():
    """Regressão (v0.6, CI): o CLI importava a plataforma (cryptography) em todo comando e quebrava a instalação básica."""
    import subprocess
    import sys
    code = ("import sys; sys.modules['cryptography'] = None\n"
            "from maestro.__main__ import main\n"
            "assert main(['scenario', 'failure', '--json']) == 0\n"
            "assert main(['platform', '--port', '1']) == 2  # mensagem clara pedindo o extra\n")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-800:]
    assert 'extra "platform"' in r.stdout


def test_doctor_detects_broken_integrity_even_with_python_O(tmp_path):
    # Com assert, "python -O" pularia a verificação e o doctor diria OK. Força falha de integridade e roda com -O.
    import subprocess
    import sys
    code = ("import sys; from maestro import memory; "
            "memory.ExperienceStore.check_integrity = lambda self: {'sqlite': True, 'chain': False}; "
            "from maestro.__main__ import main; sys.exit(main(['doctor']))")
    r = subprocess.run([sys.executable, "-O", "-c", code], capture_output=True, text=True, timeout=120)
    assert r.returncode != 0 and "integridade falhou" in r.stdout, r.stdout + r.stderr
