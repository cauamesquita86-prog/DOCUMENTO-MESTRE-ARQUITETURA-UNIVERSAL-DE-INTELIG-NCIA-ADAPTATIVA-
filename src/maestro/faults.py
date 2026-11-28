"""Especialistas com falhas **injetadas de propósito**.

Servem para testar e demonstrar o isolamento por processo
(``maestro.isolation``): cada fábrica abaixo devolve um ``Specialist`` que
se comporta mal de um jeito específico. Nada aqui é "inteligente"; são
dublês de falha, rotulados ``kind = "fault"``.

Todas as fábricas são funções de nível de módulo, importáveis por caminho
(``"maestro.faults:hang"``), o que é exigido pelo modo ``spawn``.
"""

from __future__ import annotations

import os
import signal
import time
from typing import Any

from .specialists import SOLVERS, Specialist, SpecialistError, ToolSpecialist
from .types import SpecialistOutput, Task


class _Fault(Specialist):
    kind = "fault"

    def __init__(self, name: str, behavior, domains=("*",)):
        super().__init__(name, domains, nominal_cost=0.1, nominal_latency=0.01, version="fault-1")
        self._behavior = behavior

    def solve(self, task: Task, attempt: int = 0) -> SpecialistOutput:
        value = self._behavior(task)
        return SpecialistOutput(value=value, cost=self.nominal_cost, latency=0.0)


def _exact(task: Task) -> Any:
    return SOLVERS[task.category](task.payload)


def exact(name: str = "exact") -> Specialist:
    """Funciona normalmente (ferramenta exata real)."""
    return ToolSpecialist(name, domains=("math", "text", "logic"))


def raises(name: str = "raises") -> Specialist:
    def b(task):
        raise SpecialistError("falha injetada")
    return _Fault(name, b)


def crashes(name: str = "crashes") -> Specialist:
    """Encerra o processo abruptamente (simula segfault/OOM-kill)."""
    def b(task):
        os._exit(13)
    return _Fault(name, b)


def hang(name: str = "hang") -> Specialist:
    """Laço infinito ocupando CPU."""
    def b(task):
        while True:
            pass
    return _Fault(name, b)


def sleeps(name: str = "sleeps", seconds: float = 3600.0) -> Specialist:
    """Deixa de responder (bloqueado, sem CPU)."""
    def b(task):
        time.sleep(seconds)
        return _exact(task)
    return _Fault(name, b)


def ignores_sigterm(name: str = "ignores_sigterm") -> Specialist:
    """Ignora o pedido de encerramento (SIGTERM) e trava — exige escalada para SIGKILL."""
    def b(task):
        if hasattr(signal, "SIGTERM") and os.name == "posix":
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
        while True:
            time.sleep(0.01)
    return _Fault(name, b)


def memory_hog(name: str = "memory_hog", mb: int = 4096) -> Specialist:
    """Tenta alocar memória excessiva."""
    def b(task):
        blocks = [bytearray(1024 * 1024) for _ in range(mb)]
        return len(blocks)
    return _Fault(name, b)


def unserializable(name: str = "unserializable") -> Specialist:
    """Devolve um valor que não pode ser serializado em JSON."""
    return _Fault(name, lambda task: object())


def flaky_crash(name: str = "flaky_crash", every: int = 3) -> Specialist:
    """Funciona, mas o processo morre a cada ``every`` chamadas (testa reinício)."""
    state = {"n": 0}

    def b(task):
        state["n"] += 1
        if state["n"] % every == 0:
            os._exit(7)
        return _exact(task)
    return _Fault(name, b, domains=("math", "text", "logic"))


def slow_exact(name: str = "slow_exact", seconds: float = 0.05) -> Specialist:
    """Correto, porém lento (demonstra o custo de latência no roteamento)."""
    def b(task):
        time.sleep(seconds)
        return _exact(task)
    return _Fault(name, b, domains=("math", "text", "logic"))
