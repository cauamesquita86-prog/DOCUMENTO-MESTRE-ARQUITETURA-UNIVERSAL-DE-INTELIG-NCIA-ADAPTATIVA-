"""Avaliação de resultados e agregação de métricas."""

from __future__ import annotations

import math
import statistics
from typing import Any, Callable, Iterable, Sequence

from .types import Evaluation, Outcome, Task

Comparator = Callable[[Any, Any], float]


def exact_match(value: Any, expected: Any) -> float:
    return 1.0 if value == expected else 0.0


def numeric_tolerance(tol: float) -> Comparator:
    def cmp(value: Any, expected: Any) -> float:
        try:
            return 1.0 if abs(float(value) - float(expected)) <= tol else 0.0
        except (TypeError, ValueError):
            return 0.0

    return cmp


class Evaluator:
    """Compara a saída com o resultado esperado.

    Comparadores podem ser registrados por categoria exata ou por domínio.
    Uma saída é considerada sucesso quando ``quality >= threshold``.
    """

    def __init__(self, comparators: dict[str, Comparator] | None = None, threshold: float = 1.0):
        self.comparators = dict(comparators or {})
        self.threshold = threshold

    def evaluate(self, task: Task, value: Any) -> Evaluation | None:
        """Retorna ``None`` se a tarefa não possui referência para comparação."""
        if task.expected is None:
            return None
        cmp = self.comparators.get(task.category) or self.comparators.get(task.domain) or exact_match
        quality = float(cmp(value, task.expected))
        return Evaluation(success=quality >= self.threshold, quality=quality)


def percentile(values: Sequence[float], p: float) -> float:
    if not values:
        return 0.0
    xs = sorted(values)
    k = (len(xs) - 1) * p
    lo, hi = math.floor(k), math.ceil(k)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def summarize(outcomes: Iterable[Outcome], cost_weight: float = 0.05, latency_weight: float = 0.1) -> dict[str, float]:
    """Métricas padronizadas de uma sequência de resultados.

    ``utility`` usa a mesma função de utilidade do roteador adaptativo:
    ``U = sucesso − λc·custo − λl·latência`` (média por tarefa).
    """
    outs = list(outcomes)
    n = len(outs)
    if n == 0:
        return {"n": 0}
    acc = sum(o.success for o in outs) / n
    cost = sum(o.cost for o in outs)
    lat = [o.latency for o in outs]
    errors = sum(1 for o in outs if o.error) / n
    first_fail = [o for o in outs if not o.first_attempt_success]
    recovered = sum(1 for o in first_fail if o.success)
    return {
        "n": n,
        "accuracy": acc,
        "mean_quality": sum(o.quality for o in outs) / n,
        "cost_per_task": cost / n,
        "total_cost": cost,
        "mean_latency": statistics.fmean(lat),
        "p95_latency": percentile(lat, 0.95),
        "error_rate": errors,
        "first_attempt_accuracy": sum(o.first_attempt_success for o in outs) / n,
        "recovery_rate": recovered / len(first_fail) if first_fail else 0.0,
        "mean_attempts": sum(o.attempts for o in outs) / n,
        "utility": acc - cost_weight * (cost / n) - latency_weight * statistics.fmean(lat),
        "routing_overhead_us": 1e6 * sum(o.routing_overhead_s for o in outs) / n,
    }


# Valores críticos bicaudais t de Student (95%) para gl = 1..30.
_T95 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
        2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
        2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042]


def mean_ci95(values: Sequence[float]) -> tuple[float, float]:
    """Média e meia-largura do intervalo de confiança de 95% (t de Student)."""
    n = len(values)
    if n == 0:
        return 0.0, 0.0
    m = statistics.fmean(values)
    if n == 1:
        return m, float("nan")
    t = _T95[n - 2] if n - 1 <= len(_T95) else 1.96
    return m, t * statistics.stdev(values) / math.sqrt(n)
