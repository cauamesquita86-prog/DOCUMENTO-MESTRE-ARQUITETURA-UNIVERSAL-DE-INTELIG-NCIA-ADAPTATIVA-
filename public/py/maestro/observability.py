"""Observabilidade: logs estruturados (JSON por linha) com mascaramento de segredos.

O núcleo emite eventos em ``logging.getLogger("maestro")`` (circuito aberto,
mudança de regime, falhas técnicas, erros de verificador/avaliador). Para
vê-los em formato estruturado::

    from maestro.observability import configure_logging
    configure_logging(level="INFO", json_format=True)

Cada linha é um objeto JSON com ``ts``, ``level``, ``logger``, ``message`` e
os campos de contexto (``maestro_event``, ``maestro_execution``,
``specialist``, ``error_kind``, ``task_id``). Mensagens passam por
``maestro.redact`` antes de serem escritas.
"""

from __future__ import annotations

import json
import logging
import sys
import time
from typing import Any

from .redact import redact, secret_values_from_env

_CONTEXT_FIELDS = ("maestro_event", "maestro_execution", "specialist", "error_kind", "task_id")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out: dict[str, Any] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)) + f".{int(record.msecs):03d}Z",
            "level": record.levelname, "logger": record.name,
            "message": redact(record.getMessage(), secret_values_from_env()),
        }
        for k in _CONTEXT_FIELDS:
            if hasattr(record, k):
                out[k] = getattr(record, k)
        if record.exc_info:
            out["exception"] = redact(self.formatException(record.exc_info), secret_values_from_env())
        return redact(json.dumps(out, ensure_ascii=False, default=str), secret_values_from_env())


def configure_logging(level: str | int = "INFO", json_format: bool = True, stream=None) -> logging.Logger:
    """Configura o logger ``maestro`` (idempotente: substitui o handler anterior)."""
    logger = logging.getLogger("maestro")
    for h in list(logger.handlers):
        if getattr(h, "_maestro", False):
            logger.removeHandler(h)
    handler = logging.StreamHandler(stream or sys.stderr)
    handler._maestro = True  # type: ignore[attr-defined]
    handler.setFormatter(JsonFormatter() if json_format else logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
    return logger
