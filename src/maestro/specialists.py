"""Módulos especialistas.

Um especialista é qualquer componente que declare domínios de atuação,
um custo nominal e saiba resolver tarefas através de ``solve``.

Nesta prova de conceito os especialistas são **simulados**: cada um usa um
solucionador determinístico correto e injeta ruído calibrado (taxa de acerto,
falhas, custo e latência). Isso modela a heterogeneidade de modelos reais
sem depender de APIs externas, e permite medir algoritmos de roteamento sob
condições controladas e reprodutíveis. Eles NÃO representam inteligência real.
"""

from __future__ import annotations

import ast
import hashlib
import operator
import random
from abc import ABC, abstractmethod
from typing import Any, Callable

from .types import SpecialistOutput, Task, domain_of


class SpecialistError(RuntimeError):
    """Falha durante a execução de um especialista."""


class UnsupportedTask(SpecialistError):
    """O especialista não possui solucionador para a categoria."""


# ---------------------------------------------------------------------------
# Solucionadores determinísticos (implementação independente do gerador de
# tarefas, para que a verdade de referência não seja circular).
# ---------------------------------------------------------------------------

_ARITH_OPS: dict[type, Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
}


def _eval_arith(node: ast.AST) -> int:
    if isinstance(node, ast.Expression):
        return _eval_arith(node.body)
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _ARITH_OPS:
        return _ARITH_OPS[type(node.op)](_eval_arith(node.left), _eval_arith(node.right))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_eval_arith(node.operand)
    raise SpecialistError(f"expressão aritmética não suportada: {ast.dump(node)}")


def solve_arith(expr: str) -> int:
    """Avalia com segurança expressões inteiras com +, -, * (sem ``eval``)."""
    return _eval_arith(ast.parse(expr, mode="eval"))


def _eval_bool(node: ast.AST) -> bool:
    if isinstance(node, ast.Expression):
        return _eval_bool(node.body)
    if isinstance(node, ast.Constant) and type(node.value) is bool:
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return not _eval_bool(node.operand)
    if isinstance(node, ast.BoolOp):
        values = [_eval_bool(v) for v in node.values]
        return all(values) if isinstance(node.op, ast.And) else any(values)
    raise SpecialistError(f"expressão lógica não suportada: {ast.dump(node)}")


def solve_bool(expr: str) -> bool:
    """Avalia com segurança expressões com True/False/and/or/not."""
    return _eval_bool(ast.parse(expr, mode="eval"))


def solve_sort(values: list[int]) -> list[int]:
    # Ordenação por inserção: implementação própria, independente de sorted().
    out: list[int] = []
    for v in values:
        i = len(out)
        while i > 0 and out[i - 1] > v:
            i -= 1
        out.insert(i, v)
    return out


SOLVERS: dict[str, Callable[[Any], Any]] = {
    "math.arith": solve_arith,
    "math.sort": solve_sort,
    "text.reverse": lambda s: "".join(reversed(s)),
    "text.upper": lambda s: s.upper(),
    "text.vowels": lambda s: sum(1 for ch in s.lower() if ch in "aeiou"),
    "logic.bool": solve_bool,
}


def corrupt(value: Any, rng: random.Random) -> Any:
    """Produz uma resposta plausível porém errada (simula um erro do modelo)."""
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return value + rng.choice([-2, -1, 1, 2])
    if isinstance(value, str):
        if len(value) > 1:
            chars = list(value)
            i = rng.randrange(len(chars) - 1)
            chars[i], chars[i + 1] = chars[i + 1], chars[i]
            candidate = "".join(chars)
            if candidate != value:
                return candidate
        return value + "?"
    if isinstance(value, list):
        if len(value) > 1:
            out = list(value)
            out[0], out[-1] = out[-1], out[0]
            if out != value:
                return out
        return list(value) + [0]
    return ("<erro>", value)


def stable_rng(*parts: Any) -> random.Random:
    """RNG determinístico derivado de partes arbitrárias (estável entre processos)."""
    key = "|".join(str(p) for p in parts).encode()
    return random.Random(int.from_bytes(hashlib.sha256(key).digest()[:8], "big"))


# ---------------------------------------------------------------------------
# Interface padronizada
# ---------------------------------------------------------------------------


class Specialist(ABC):
    """Interface mínima que todo especialista deve respeitar."""

    def __init__(self, name: str, domains: tuple[str, ...], nominal_cost: float, nominal_latency: float):
        if not name:
            raise ValueError("especialista precisa de nome")
        self.name = name
        self.domains = tuple(domains)
        self.nominal_cost = float(nominal_cost)
        self.nominal_latency = float(nominal_latency)

    def can_handle(self, category: str) -> bool:
        """Verdadeiro se algum domínio declarado cobre a categoria.

        Um domínio ``"*"`` cobre qualquer categoria; ``"math"`` cobre
        ``"math"`` e ``"math.*"``; uma categoria completa casa exatamente.
        """
        for d in self.domains:
            if d == "*" or d == category or category.startswith(d + "."):
                return True
        return False

    @abstractmethod
    def solve(self, task: Task, attempt: int = 0) -> SpecialistOutput:
        """Resolve a tarefa ou lança ``SpecialistError``."""

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.name!r}, domains={self.domains})"


class SimulatedSpecialist(Specialist):
    """Especialista simulado com confiabilidade, custo, latência e falhas.

    O ruído é uma função determinística de ``(seed, nome, task.id, attempt)``:
    a mesma tarefa enviada ao mesmo especialista produz o mesmo resultado em
    qualquer estratégia, o que permite comparações pareadas no benchmark.
    """

    def __init__(
        self,
        name: str,
        domains: tuple[str, ...],
        reliability: dict[str, float],
        cost: float,
        latency: float,
        failure_rate: float = 0.0,
        seed: int = 0,
    ):
        super().__init__(name, domains, cost, latency)
        for k, p in reliability.items():
            if not 0.0 <= p <= 1.0:
                raise ValueError(f"confiabilidade inválida para {k}: {p}")
        self._reliability = dict(reliability)
        self.failure_rate = failure_rate
        self.seed = seed

    def reliability_for(self, category: str) -> float:
        """Probabilidade verdadeira de acerto (conhecida só pelo simulador)."""
        if category in self._reliability:
            return self._reliability[category]
        dom = domain_of(category)
        if dom in self._reliability:
            return self._reliability[dom]
        return self._reliability.get("*", 0.0)

    def set_reliability(self, key: str, value: float) -> None:
        """Altera a confiabilidade (usado para simular deriva/degradação)."""
        if not 0.0 <= value <= 1.0:
            raise ValueError(value)
        self._reliability[key] = value

    def solve(self, task: Task, attempt: int = 0) -> SpecialistOutput:
        if not self.can_handle(task.category):
            raise UnsupportedTask(f"{self.name} não cobre {task.category}")
        solver = SOLVERS.get(task.category)
        if solver is None:
            raise UnsupportedTask(f"sem solucionador para {task.category}")
        rng = stable_rng(self.seed, self.name, task.id, attempt)
        latency = self.nominal_latency * rng.lognormvariate(0.0, 0.25)
        if rng.random() < self.failure_rate:
            raise SpecialistError(f"{self.name}: falha simulada")
        value = solver(task.payload)
        if rng.random() >= self.reliability_for(task.category):
            value = corrupt(value, rng)
        return SpecialistOutput(value=value, cost=self.nominal_cost, latency=latency)


class FunctionSpecialist(Specialist):
    """Adapta qualquer função Python como especialista (sem ruído)."""

    def __init__(self, name: str, domains: tuple[str, ...], fn: Callable[[Task], Any], cost: float = 1.0, latency: float = 0.0):
        super().__init__(name, domains, cost, latency)
        self._fn = fn

    def solve(self, task: Task, attempt: int = 0) -> SpecialistOutput:
        return SpecialistOutput(value=self._fn(task), cost=self.nominal_cost, latency=self.nominal_latency)
