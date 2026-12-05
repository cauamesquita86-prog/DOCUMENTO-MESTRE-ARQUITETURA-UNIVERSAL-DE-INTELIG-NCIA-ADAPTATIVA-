"""Controle de degradação: portão de validação de políticas.

Uma política nova (estado do roteador) só substitui a estável depois de
avaliada num **conjunto de validação separado**, em modo determinístico
(``greedy``, sem aprendizado durante a avaliação), com comparação pareada
por tarefa:

    d_i = U_candidata(i) − U_estável(i)
    promove  ⇔  média(d) − 1,96·EP(d) ≥ −tolerância

Ou seja, a candidata é rejeitada se houver evidência estatística de que é
pior que a estável por mais que ``tolerância``. Toda decisão é registrada em
``policy_audit``. A rejeição mantém a estável e permite rollback.

Custo: a validação executa especialistas de verdade. Com modelos pagos isso
custa dinheiro; dimensione o conjunto de validação conscientemente.
"""

from __future__ import annotations

import math
import statistics
from typing import Callable, Sequence

from .evaluation import Evaluator
from .memory import ExperienceStore
from .routing import Router
from .specialists import Specialist
from .types import Task


def policy_utilities(router: Router, specialists: Sequence[Specialist], tasks: Sequence[Task],
                     evaluator: Evaluator | None = None, cost_weight: float = 0.05,
                     latency_weight: float = 0.1) -> list[float]:
    """Utilidade por tarefa da política, sem aprendizado (avaliação congelada)."""
    """Não altera o roteador recebido: o modo guloso é ligado só durante a
    avaliação e o valor original é restaurado (auditoria 2026-11-28, F3)."""
    evaluator = evaluator or Evaluator()
    had_greedy = hasattr(router, "greedy")
    previous = getattr(router, "greedy", None)
    if had_greedy:
        router.greedy = True
    try:
        return _policy_utilities(router, specialists, tasks, evaluator, cost_weight, latency_weight)
    finally:
        if had_greedy:
            router.greedy = previous


def _policy_utilities(router, specialists, tasks, evaluator, cost_weight, latency_weight) -> list[float]:
    out = []
    for t in tasks:
        cands = [s for s in specialists if s.can_handle(t.category) and s.available()]
        name, _ = router.select(t, cands)
        spec = next((s for s in cands if s.name == name), None)
        if spec is None:
            out.append(0.0)
            continue
        try:
            o = spec.solve(t, 0)
            ev = evaluator.evaluate(t, o.value)
            ok = 1.0 if ev is not None and ev.success else 0.0
            out.append(ok - cost_weight * o.cost - latency_weight * o.latency)
        except Exception:
            out.append(-cost_weight * spec.nominal_cost - latency_weight * spec.nominal_latency)
    return out


class PolicyGate:
    def __init__(self, store: ExperienceStore, router_factory: Callable[[], Router],
                 specialists: Sequence[Specialist], validation_tasks: Sequence[Task],
                 tolerance: float = 0.01, cost_weight: float = 0.05, latency_weight: float = 0.1):
        if not validation_tasks:
            raise ValueError("conjunto de validação vazio")
        self.store = store
        self.factory = router_factory
        self.specialists = list(specialists)
        self.tasks = list(validation_tasks)
        self.tolerance = tolerance
        self.cw, self.lw = cost_weight, latency_weight

    def _utilities(self, state: dict) -> list[float]:
        r = self.factory()
        r.load_state_dict(state)
        return policy_utilities(r, self.specialists, self.tasks, cost_weight=self.cw, latency_weight=self.lw)

    def propose(self, candidate: Router, note: str = "") -> dict:
        """Avalia a candidata contra a política estável; promove ou rejeita."""
        cand_state = candidate.state_dict()
        version = self.store.save_snapshot(candidate, note=note or "candidata", validated=False)
        u_c = self._utilities(cand_state)
        try:
            stable = self.factory()
            stable_version = self.store.load_snapshot(stable, validated_only=True)
            u_s = self._utilities(stable.state_dict())
        except LookupError:
            stable_version, u_s = None, None

        if u_s is None:
            decision = {"action": "promoted", "reason": "bootstrap: não havia política estável",
                        "candidate_utility": statistics.fmean(u_c)}
        else:
            d = [a - b for a, b in zip(u_c, u_s, strict=True)]
            mean = statistics.fmean(d)
            se = statistics.stdev(d) / math.sqrt(len(d)) if len(d) > 1 else float("inf")
            lower = mean - 1.96 * se
            promote = lower >= -self.tolerance
            decision = {"action": "promoted" if promote else "rejected",
                        "reason": f"IC95 inferior da diferença = {lower:.4f} (tolerância −{self.tolerance})",
                        "mean_diff": mean, "ci_lower": lower, "candidate_utility": statistics.fmean(u_c),
                        "stable_utility": statistics.fmean(u_s), "stable_version": stable_version}
        decision["version"] = version
        decision["n_validation"] = len(self.tasks)
        if decision["action"] == "promoted":
            self.store.mark_validated(version, True, reason=decision["reason"])
        self.store.log_policy(decision["action"], version, decision)
        return decision

    def rollback(self, router: Router) -> int:
        """Restaura no roteador a política estável mais recente."""
        v = self.store.load_snapshot(router, validated_only=True)
        self.store.log_policy("rollback", v, {})
        return v
