"""Tipos fundamentais compartilhados por todos os componentes do Maestro.

Todos os tipos são dataclasses simples e serializáveis, para que decisões,
resultados e experiências possam ser auditados e persistidos.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class Task:
    """Uma unidade de trabalho a ser resolvida por um especialista.

    ``category`` segue a convenção hierárquica ``"dominio.operacao"``
    (ex.: ``"math.arith"``). O domínio é usado para casar capacidades e
    para o compartilhamento estatístico do roteador adaptativo.

    ``expected`` é o resultado de referência. Em produção ele normalmente
    não existe; nesse caso a execução ocorre, mas nenhuma avaliação (e
    portanto nenhum aprendizado) é produzida.
    """

    id: str
    category: str
    payload: Any
    expected: Any = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def domain(self) -> str:
        return domain_of(self.category)


def domain_of(category: str) -> str:
    """Retorna o domínio (prefixo antes do primeiro ponto) de uma categoria."""
    return category.split(".", 1)[0]


@dataclass
class SpecialistOutput:
    """Saída bruta de um especialista, com custo e latência observados."""

    value: Any
    cost: float
    latency: float


@dataclass
class Evaluation:
    """Julgamento de uma saída contra critérios previamente estabelecidos."""

    success: bool
    quality: float  # em [0, 1]
    detail: str = ""


@dataclass
class Decision:
    """Registro auditável de uma decisão de roteamento."""

    task_id: str
    category: str
    router: str
    chosen: str
    scores: dict[str, float]
    attempt: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Outcome:
    """Resultado final de uma tarefa após todas as tentativas.

    ``success`` significa "avaliado e aprovado" quando ``evaluated`` é
    verdadeiro, e apenas "concluído sem erro" quando a tarefa não tinha
    referência (``evaluated=False``).
    """

    task_id: str
    category: str
    specialist: str | None
    success: bool
    quality: float
    cost: float
    latency: float
    attempts: int
    error: str | None = None
    value: Any = None
    routing_overhead_s: float = 0.0
    first_attempt_success: bool = False
    evaluated: bool = False
    error_kind: str | None = None  # timeout | error | invalid_input | unsupported | budget | no_candidate | busy | crash | ipc | unavailable

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
