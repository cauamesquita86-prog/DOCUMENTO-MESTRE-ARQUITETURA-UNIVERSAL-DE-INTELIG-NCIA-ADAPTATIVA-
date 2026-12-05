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
import time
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


# Limites de entrada: impedem estouro de recursão e consumo abusivo de CPU
# (auditoria v0.1: expressão com 3000 termos causava RecursionError).
MAX_EXPR_CHARS = 400
MAX_LIST_LEN = 1000
MAX_TEXT_CHARS = 10_000
MAX_INT_DIGITS = 60


class InvalidInput(SpecialistError):
    """Entrada fora dos limites ou do formato aceito."""


def _check_expr(expr: object) -> str:
    if not isinstance(expr, str):
        raise InvalidInput("expressão deve ser texto")
    if len(expr) > MAX_EXPR_CHARS:
        raise InvalidInput(f"expressão excede {MAX_EXPR_CHARS} caracteres")
    return expr


def _parse(expr: str) -> ast.AST:
    try:
        return ast.parse(_check_expr(expr), mode="eval")
    except SyntaxError as exc:
        raise InvalidInput(f"sintaxe inválida: {exc.msg}") from None


def solve_arith(expr: str) -> int:
    """Avalia com segurança expressões inteiras com +, -, * (sem ``eval``)."""
    value = _eval_arith(_parse(expr))
    if len(str(abs(value))) > MAX_INT_DIGITS:
        raise InvalidInput("resultado excede o limite de dígitos")
    return value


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
    return _eval_bool(_parse(expr))


def solve_sort(values: list[int]) -> list[int]:
    if not isinstance(values, list) or len(values) > MAX_LIST_LEN:
        raise InvalidInput(f"esperada lista de até {MAX_LIST_LEN} inteiros")
    if not all(type(v) is int and abs(v) < 10**MAX_INT_DIGITS for v in values):
        raise InvalidInput("a lista deve conter apenas inteiros")
    # Ordenação por inserção: implementação própria, independente de sorted().
    out: list[int] = []
    for v in values:
        i = len(out)
        while i > 0 and out[i - 1] > v:
            i -= 1
        out.insert(i, v)
    return out


def _text(s: object) -> str:
    if not isinstance(s, str) or len(s) > MAX_TEXT_CHARS:
        raise InvalidInput(f"esperado texto de até {MAX_TEXT_CHARS} caracteres")
    return s


SOLVERS: dict[str, Callable[[Any], Any]] = {
    "math.arith": solve_arith,
    "math.sort": solve_sort,
    "text.reverse": lambda s: "".join(reversed(_text(s))),
    "text.upper": lambda s: _text(s).upper(),
    "text.vowels": lambda s: sum(1 for ch in _text(s).lower() if ch in "aeiou"),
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
    """Interface mínima que todo especialista deve respeitar.

    Metadados obrigatórios (``describe()``): identificador, capacidades,
    versão, tipo, disponibilidade, limites, custo e latência estimados.

    ``kind`` classifica a natureza do componente, para que nenhum resultado
    de um componente simulado seja confundido com o de um modelo real:

    * ``"simulated"`` — ruído injetado artificialmente (benchmark);
    * ``"tool"``      — componente determinístico real (solucionador);
    * ``"llm"``       — modelo de linguagem acessado por adaptador;
    * ``"function"``  — função Python arbitrária fornecida pelo usuário.
    """

    kind: str = "function"

    def __init__(
        self,
        name: str,
        domains: tuple[str, ...],
        nominal_cost: float,
        nominal_latency: float,
        version: str = "0",
        timeout: float | None = None,
        limits: dict[str, Any] | None = None,
    ):
        if not name:
            raise ValueError("especialista precisa de nome")
        if nominal_cost < 0 or nominal_latency < 0:
            raise ValueError("custo e latência nominais não podem ser negativos")
        self.name = name
        self.domains = tuple(domains)
        self.nominal_cost = float(nominal_cost)
        self.nominal_latency = float(nominal_latency)
        self.version = version
        self.timeout = timeout
        self.limits = dict(limits or {})
        self._available = True

    def available(self) -> bool:
        """Disponibilidade declarada (adaptadores podem sobrescrever com health-check)."""
        return self._available

    def set_available(self, value: bool) -> None:
        self._available = bool(value)

    def describe(self) -> dict[str, Any]:
        return {
            "id": self.name, "kind": self.kind, "version": self.version, "capabilities": list(self.domains),
            "available": self.available(), "limits": dict(self.limits), "timeout_s": self.timeout,
            "estimated_cost": self.nominal_cost, "estimated_latency_s": self.nominal_latency,
        }

    def can_handle(self, category: str) -> bool:
        """Verdadeiro se algum domínio declarado cobre a categoria.

        Um domínio ``"*"`` cobre qualquer categoria; ``"math"`` cobre
        ``"math"`` e ``"math.*"``; uma categoria completa casa exatamente.
        """
        doms = self.domains
        if getattr(self, "_dom_src", None) is not doms:  # ``domains`` pode ser reatribuído: refaz o índice
            self._dom_set, self._dom_src = frozenset(doms), doms
        ds = self._dom_set
        if "*" in ds or category in ds:
            return True
        # "d" cobre a categoria sse d + "." é prefixo dela, i.e. d é um prefixo que termina antes de um ponto:
        # O(profundidade) em vez de O(nº de domínios) (antes: 86% do tempo com 2048 categorias declaradas).
        i = category.find(".")
        while i != -1:
            if category[:i] in ds:
                return True
            i = category.find(".", i + 1)
        return False

    @abstractmethod
    def solve(self, task: Task, attempt: int = 0) -> SpecialistOutput:
        """Resolve a tarefa ou lança ``SpecialistError``."""

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.name!r}, domains={self.domains})"


class SimulatedSpecialist(Specialist):
    """Especialista **simulado** com confiabilidade, custo, latência e falhas.

    Não representa um modelo real: usa o solucionador correto e corrompe a
    resposta com probabilidade ``1 − confiabilidade``.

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
        version: str = "sim-1",
    ):
        super().__init__(name, domains, cost, latency, version=version)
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

    kind = "simulated"

    def set_reliability(self, key: str, value: float) -> None:
        """Altera a confiabilidade (usado para simular deriva/degradação)."""
        if not 0.0 <= value <= 1.0:
            raise ValueError(value)
        self._reliability[key] = value

    def reliability_table(self) -> dict[str, float]:
        return dict(self._reliability)

    def set_cost(self, value: float) -> None:
        if value < 0:
            raise ValueError(value)
        self.nominal_cost = float(value)

    def set_latency(self, value: float) -> None:
        if value < 0:
            raise ValueError(value)
        self.nominal_latency = float(value)

    def set_failure_rate(self, value: float) -> None:
        if not 0.0 <= value <= 1.0:
            raise ValueError(value)
        self.failure_rate = value

    def describe(self) -> dict[str, Any]:
        d = super().describe()
        d["simulated_reliability"] = self.reliability_table()
        d["simulated_failure_rate"] = self.failure_rate
        return d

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
    """Adapta qualquer função Python como especialista (sem ruído).

    A latência reportada é a medida (tempo de parede) somada à nominal.
    """

    kind = "function"

    def __init__(self, name: str, domains: tuple[str, ...], fn: Callable[[Task], Any], cost: float = 1.0,
                 latency: float = 0.0, version: str = "0", timeout: float | None = None):
        super().__init__(name, domains, cost, latency, version=version, timeout=timeout)
        self._fn = fn

    def solve(self, task: Task, attempt: int = 0) -> SpecialistOutput:
        t0 = time.perf_counter()
        value = self._fn(task)
        return SpecialistOutput(value=value, cost=self.nominal_cost,
                                latency=self.nominal_latency + (time.perf_counter() - t0))


class ToolSpecialist(Specialist):
    """Componente determinístico **real**: executa os solucionadores exatos.

    Não há ruído injetado. Útil como especialista confiável de baixo custo e
    como verificador independente em produção.
    """

    kind = "tool"

    def __init__(self, name: str = "exact_tools", domains: tuple[str, ...] = ("math", "text", "logic"),
                 cost: float = 0.1, version: str = "1"):
        super().__init__(name, domains, cost, 0.0, version=version,
                         limits={"max_expr_chars": MAX_EXPR_CHARS, "max_list_len": MAX_LIST_LEN,
                                 "max_text_chars": MAX_TEXT_CHARS})

    def solve(self, task: Task, attempt: int = 0) -> SpecialistOutput:
        if not self.can_handle(task.category):
            raise UnsupportedTask(f"{self.name} não cobre {task.category}")
        solver = SOLVERS.get(task.category)
        if solver is None:
            raise UnsupportedTask(f"sem solucionador para {task.category}")
        t0 = time.perf_counter()
        value = solver(task.payload)
        return SpecialistOutput(value=value, cost=self.nominal_cost, latency=time.perf_counter() - t0)
