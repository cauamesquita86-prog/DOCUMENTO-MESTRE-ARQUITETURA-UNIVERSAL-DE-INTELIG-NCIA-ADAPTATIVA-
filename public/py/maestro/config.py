"""Validação de configuração na inicialização.

Lê variáveis de ambiente, valida o formato e reporta o estado SEM expor
valores. Use ``load_config()`` no início de uma aplicação que use o Maestro.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

ENVIRONMENTS = ("development", "staging", "production")
SECRET_VARS = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    env: str
    db_path: str
    secrets_present: dict[str, bool]

    def describe(self) -> dict:
        """Resumo seguro para logs: só diz SE cada segredo existe."""
        return {"env": self.env, "db_path": self.db_path, "secrets_present": dict(self.secrets_present)}


def load_config(environ: dict | None = None, require: tuple[str, ...] = ()) -> Config:
    e = os.environ if environ is None else environ
    env = e.get("MAESTRO_ENV", "development")
    if env not in ENVIRONMENTS:
        raise ConfigError(f"MAESTRO_ENV inválido: use um de {ENVIRONMENTS}")
    db = e.get("MAESTRO_DB_PATH", ":memory:" if env == "development" else "")
    if env != "development" and not db:
        raise ConfigError("MAESTRO_DB_PATH é obrigatório fora de development")
    present = {k: bool(e.get(k)) for k in SECRET_VARS}
    for k in require:
        if not e.get(k):
            raise ConfigError(f"variável obrigatória ausente: {k}")
    for k in SECRET_VARS:
        v = e.get(k)
        if v and (len(v) < 16 or any(c.isspace() for c in v)):
            raise ConfigError(f"{k} tem formato inválido (valor não exibido)")
    if env == "production" and os.path.abspath(db).startswith(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))):
        raise ConfigError("em produção o banco não pode ficar dentro do diretório do código")
    return Config(env, db, present)
