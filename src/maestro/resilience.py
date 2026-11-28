"""Mecanismos de resiliência: timeout e circuit breaker.

Ambos tratam apenas **falhas técnicas** (exceção, tempo esgotado,
indisponibilidade). Uma resposta errada não é falha técnica e não abre o
circuito — ela é tratada pelo aprendizado do roteador.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable


class SpecialistTimeout(TimeoutError):
    """O especialista não respondeu dentro do prazo."""


def run_with_timeout(fn: Callable[[], Any], timeout: float | None) -> Any:
    """Executa ``fn`` com prazo.

    Limitação conhecida: Python não permite interromper uma thread. Em caso
    de timeout o resultado é descartado e a thread (daemon) pode continuar
    executando até terminar. Para isolamento forte use especialistas em
    processo separado (adaptadores HTTP já respeitam o timeout do socket).
    """
    if timeout is None:
        return fn()
    if timeout <= 0:
        raise ValueError("timeout deve ser positivo")
    box: dict[str, Any] = {}

    def target() -> None:
        try:
            box["value"] = fn()
        except BaseException as exc:  # repassado ao chamador
            box["error"] = exc

    th = threading.Thread(target=target, daemon=True)
    th.start()
    th.join(timeout)
    if th.is_alive():
        raise SpecialistTimeout(f"tempo esgotado após {timeout:.3f}s")
    if "error" in box:
        raise box["error"]
    return box.get("value")


class CircuitBreaker:
    """Circuit breaker clássico: fechado → aberto → semiaberto.

    * ``closed``: chamadas permitidas; ``failure_threshold`` falhas técnicas
      consecutivas abrem o circuito.
    * ``open``: chamadas bloqueadas até passarem ``reset_after`` unidades de
      tempo (segundos de relógio, ou passos, conforme o ``clock``).
    * ``half_open``: uma chamada de teste; sucesso fecha, falha reabre.
    """

    def __init__(self, failure_threshold: int = 5, reset_after: float = 30.0, clock: Callable[[], float] = time.monotonic):
        if failure_threshold < 1:
            raise ValueError("failure_threshold >= 1")
        self.failure_threshold = failure_threshold
        self.reset_after = reset_after
        self.clock = clock
        self.state = "closed"
        self.failures = 0
        self.opened_at: float | None = None
        self.trips = 0
        self._lock = threading.RLock()

    def allow(self) -> bool:
        with self._lock:
            return self._allow()

    def _allow(self) -> bool:
        if self.state == "open":
            if self.clock() - (self.opened_at or 0.0) >= self.reset_after:
                self.state = "half_open"
                return True
            return False
        return True

    def record_success(self) -> None:
        with self._lock:
            self._record_success()

    def _record_success(self) -> None:
        self.failures = 0
        self.state = "closed"
        self.opened_at = None

    def record_failure(self) -> bool:
        """Registra falha técnica. Retorna True se o circuito acabou de abrir."""
        with self._lock:
            return self._record_failure()

    def _record_failure(self) -> bool:
        self.failures += 1
        if self.state == "half_open" or self.failures >= self.failure_threshold:
            opened = self.state != "open"
            self.state = "open"
            self.opened_at = self.clock()
            if opened:
                self.trips += 1
            return opened
        return False

    def snapshot(self) -> dict[str, Any]:
        return {"state": self.state, "failures": self.failures, "trips": self.trips}
