import json
import re
import subprocess
from pathlib import Path

import pytest

from maestro.config import ConfigError, load_config

ROOT = Path(__file__).resolve().parents[1]


def test_config_validation_never_echoes_values():
    secret = "sk-" + "x" * 40  # pragma: allowlist secret (valor fictício de teste)
    c = load_config({"OPENAI_API_KEY": secret})
    assert c.secrets_present["OPENAI_API_KEY"] and secret not in json.dumps(c.describe())
    with pytest.raises(ConfigError) as e:
        load_config({"ANTHROPIC_API_KEY": "short key"})  # pragma: allowlist secret (valor fictício de teste)
    assert "short key" not in str(e.value)
    with pytest.raises(ConfigError):
        load_config({"MAESTRO_ENV": "prod"})
    with pytest.raises(ConfigError):
        load_config({"MAESTRO_ENV": "production"})
    with pytest.raises(ConfigError):
        load_config({}, require=("OPENAI_API_KEY",))


def test_public_site_has_no_secret_like_content():
    """Nada enviado ao navegador pode conter padrões de credencial ou referência a variáveis de segredo."""
    pat = re.compile(r"sk-(ant-|proj-)?[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY")
    for f in (ROOT / "public").rglob("*"):
        if f.is_file() and f.suffix in (".html", ".js", ".json", ".md", ".py", ".css", ".svg"):
            assert not pat.search(f.read_text(errors="ignore")), f


def test_env_files_ignored_by_git():
    out = subprocess.run(["git", "check-ignore", ".env", ".env.local", "x.pem", ".vercel/project.json"],
                         cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert set(out) == {".env", ".env.local", "x.pem", ".vercel/project.json"}
    assert subprocess.run(["git", "check-ignore", ".env.example"], cwd=ROOT).returncode == 1
