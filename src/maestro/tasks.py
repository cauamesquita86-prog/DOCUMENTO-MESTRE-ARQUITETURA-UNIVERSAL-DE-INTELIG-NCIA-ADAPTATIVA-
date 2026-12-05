"""Gerador de tarefas com verdade de referência.

A resposta esperada é construída junto com a tarefa (a partir dos valores
sorteados), por um caminho independente dos solucionadores dos
especialistas, para evitar circularidade na avaliação.
"""

from __future__ import annotations

import random
import string
from typing import Callable

from .types import Task


def _arith(rng: random.Random) -> tuple[str, int]:
    nums = [rng.randint(-20, 50) for _ in range(rng.randint(2, 4))]
    ops = [rng.choice("+-*") for _ in range(len(nums) - 1)]
    # Constrói a expressão e calcula o valor respeitando a precedência de *.
    terms: list[int] = [nums[0]]
    signs: list[int] = [1]
    for op, n in zip(ops, nums[1:], strict=True):
        if op == "*":
            terms[-1] *= n
        else:
            terms.append(n)
            signs.append(1 if op == "+" else -1)
    value = sum(s * t for s, t in zip(signs, terms, strict=True))
    expr = str(nums[0]) + "".join(f" {op} ({n})" if n < 0 else f" {op} {n}" for op, n in zip(ops, nums[1:], strict=True))
    if nums[0] < 0:
        expr = f"({nums[0]})" + expr[len(str(nums[0])):]
    return expr, value


def _sort(rng):
    xs = [rng.randint(-100, 100) for _ in range(rng.randint(3, 9))]
    return xs, sorted(xs)


def _word(rng, lo=4, hi=12):
    return "".join(rng.choice(string.ascii_lowercase) for _ in range(rng.randint(lo, hi)))


def _reverse(rng):
    w = _word(rng)
    return w, w[::-1]


def _upper(rng):
    w = _word(rng)
    return w, w.upper()


def _vowels(rng):
    w = _word(rng, 6, 16)
    return w, sum(w.count(v) for v in "aeiou")


def _bool(rng, depth=0):
    if depth >= 2 or rng.random() < 0.3:
        v = rng.random() < 0.5
        return str(v), v
    kind = rng.choice(["and", "or", "not"])
    if kind == "not":
        e, v = _bool(rng, depth + 1)
        return f"(not {e})", not v
    (e1, v1), (e2, v2) = _bool(rng, depth + 1), _bool(rng, depth + 1)
    return f"({e1} {kind} {e2})", (v1 and v2) if kind == "and" else (v1 or v2)


GENERATORS: dict[str, Callable[[random.Random], tuple[object, object]]] = {
    "math.arith": _arith,
    "math.sort": _sort,
    "text.reverse": _reverse,
    "text.upper": _upper,
    "text.vowels": _vowels,
    "logic.bool": _bool,
}


def make_task(category: str, rng: random.Random, task_id: str) -> Task:
    payload, expected = GENERATORS[category](rng)
    return Task(id=task_id, category=category, payload=payload, expected=expected)
