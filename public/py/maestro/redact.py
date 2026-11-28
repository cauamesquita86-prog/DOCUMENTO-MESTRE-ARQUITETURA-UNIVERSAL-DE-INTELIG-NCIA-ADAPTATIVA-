"""Redação de segredos em textos que vão para logs, memória ou auditoria.

Aplicada pelo núcleo a toda mensagem de erro antes de registrá-la: um
provedor pode ecoar cabeçalhos, URLs ou chaves numa exceção. A lista de
padrões cobre formatos conhecidos; não é garantia contra formatos novos.
"""

from __future__ import annotations

import os
import re

_PATTERNS = [
    re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}"),
    re.compile(r"sk-(?:proj-)?[A-Za-z0-9_-]{16,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]{12,}"),
    re.compile(r"(?i)((?:api[_-]?key|x-api-key|authorization|token|secret|password)\s*[:=]\s*)['\"]?[^\s'\",;]{6,}"),
    re.compile(r"([a-z][a-z0-9+.-]*://[^\s/:@]+:)[^\s/@]+(@)"),
]
MASK = "***REDACTED***"


def redact(text: str, extra_secrets: tuple[str, ...] = ()) -> str:
    if not text:
        return text
    out = str(text)
    for s in extra_secrets:
        if s and len(s) >= 6:
            out = out.replace(s, MASK)
    for p in _PATTERNS:
        out = p.sub(lambda m: (m.group(1) if m.lastindex and m.lastindex >= 1 else "") + MASK
                    + (m.group(2) if m.lastindex and m.lastindex >= 2 else ""), out)
    return out


def secret_values_from_env(names: tuple[str, ...] = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY")) -> tuple[str, ...]:
    """Valores das variáveis de segredo presentes, para redação literal (nunca registrados)."""
    return tuple(v for v in (os.environ.get(n) for n in names) if v)
