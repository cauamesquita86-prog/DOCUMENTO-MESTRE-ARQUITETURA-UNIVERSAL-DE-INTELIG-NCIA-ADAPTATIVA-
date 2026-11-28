"""Nenhum segredo chega a logs, memória ou auditoria. Valores abaixo são fictícios."""
import io
import json

from maestro import AdaptiveRouter, Coordinator, ExperienceStore, FunctionSpecialist, Task
from maestro.redact import MASK, redact

FAKE = {
    "openai": "sk-proj-" + "A" * 30, "anthropic": "sk-ant-" + "b" * 30, "github": "ghp_" + "C" * 36,
    "aws": "AKIA" + "D" * 16, "bearer": "Bearer " + "e" * 30, "assign": "api_key=" + "f" * 20,
    "url": "postgres://user:" + "g" * 12 + "@host/db",
}


def test_patterns_are_masked():
    for k, v in FAKE.items():
        out = redact(f"erro: {v} fim")
        assert MASK in out, k
        assert v.split()[-1].split("=")[-1].split(":")[-1].split("@")[0][-10:] not in out, k
    assert redact("resultado 42 ok") == "resultado 42 ok"


def test_env_secret_literal_redaction(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "custom-format-secret-123")
    from maestro.redact import secret_values_from_env
    assert "custom-format" not in redact("vazou custom-format-secret-123", secret_values_from_env())


def test_coordinator_never_persists_secret_from_exception(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "zz-literal-key-987654")
    def leaky(task):
        raise RuntimeError(f"401 with header x-api-key: {FAKE['anthropic']} and zz-literal-key-987654")
    buf, mem = io.StringIO(), ExperienceStore()
    out = Coordinator([FunctionSpecialist("l", ("*",), leaky)], AdaptiveRouter(), memory=mem, audit_log=buf).run(Task("1", "x", None, 1))
    dump = buf.getvalue() + json.dumps([e.__dict__ for e in mem.episodes()]) + str(out.error)
    assert FAKE["anthropic"] not in dump and "zz-literal-key-987654" not in dump and MASK in dump
