"""Estratégias de roteamento.

Três estratégias do *Intelligence Routing Challenge*:

* ``FixedRouter``      — A. modelo único: sempre o mesmo especialista.
* ``RuleBasedRouter``  — B. roteamento convencional por regras estáticas.
* ``AdaptiveRouter``   — C. maestro adaptativo (Thompson sampling descontado
  com compartilhamento hierárquico e penalização de custo/latência).

A formulação matemática está em ``docs/MODELOS_MATEMATICOS.md``.
"""

from __future__ import annotations

import random
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from typing import Any, Sequence

from .specialists import Specialist
from .types import Task, domain_of


class Router(ABC):
    """Interface de roteamento.

    ``select`` devolve ``(nome_escolhido | None, scores)``. ``None`` significa
    que a estratégia se recusa a escolher entre os candidatos oferecidos.
    """

    name: str = "router"

    @abstractmethod
    def select(self, task: Task, candidates: Sequence[Specialist]) -> tuple[str | None, dict[str, float]]:
        ...

    def update(self, category: str, specialist: str, quality: float, cost: float, latency: float) -> None:
        """Recebe o retorno de uma execução. Estratégias estáticas ignoram."""

    def state_dict(self) -> dict[str, Any]:
        return {}

    def load_state_dict(self, state: dict[str, Any]) -> None:
        pass


class FixedRouter(Router):
    """Estratégia A: um único especialista resolve tudo."""

    def __init__(self, specialist: str):
        self.target = specialist
        self.name = f"fixed[{specialist}]"

    def select(self, task, candidates):
        names = {c.name for c in candidates}
        if self.target in names:
            return self.target, {self.target: 1.0}
        return None, {}


class RuleBasedRouter(Router):
    """Estratégia B: tabela estática categoria/domínio -> especialista.

    Procura primeiro a categoria exata, depois o domínio, depois ``default``.
    """

    name = "rule_based"

    def __init__(self, rules: dict[str, str], default: str | None = None):
        self.rules = dict(rules)
        self.default = default

    def select(self, task, candidates):
        names = {c.name for c in candidates}
        for key in (task.category, task.domain):
            target = self.rules.get(key)
            if target in names:
                return target, {target: 1.0}
        if self.default in names:
            return self.default, {self.default: 1.0}
        return None, {}


@dataclass
class ArmStats:
    """Estatísticas descontadas de um par (contexto, especialista)."""

    a: float = 0.0  # sucessos acumulados (descontados)
    b: float = 0.0  # fracassos acumulados (descontados)
    cost: float | None = None  # média móvel exponencial do custo
    latency: float | None = None  # média móvel exponencial da latência
    n: int = 0  # número bruto de observações


class AdaptiveRouter(Router):
    """Estratégia C: maestro adaptativo.

    Para cada candidato *k* na tarefa de categoria *c* (domínio *d*):

    * posterior de qualidade ``Beta(α, β)`` com
      ``α = 1 + a[c,k] + η·a[d,k]`` e ``β = 1 + b[c,k] + η·b[d,k]``;
    * amostra ``θ ~ Beta(α, β)`` (Thompson sampling);
    * utilidade ``U = θ − λc·ĉ − λl·l̂``;
    * escolhe ``argmax U``.

    A cada atualização, todos os braços do contexto são multiplicados por
    ``γ`` (desconto), o que dá uma janela efetiva de ~``1/(1−γ)``
    observações e permite reagir a deriva (degradação de um especialista).
    """

    name = "adaptive"

    def __init__(
        self,
        cost_weight: float = 0.05,
        latency_weight: float = 0.1,
        discount: float = 0.98,
        backoff_weight: float = 0.5,
        ema: float = 0.2,
        seed: int = 0,
        greedy: bool = False,
    ):
        if not 0.0 < discount <= 1.0:
            raise ValueError("discount deve estar em (0, 1]")
        if not 0.0 < ema <= 1.0:
            raise ValueError("ema deve estar em (0, 1]")
        self.cost_weight = cost_weight
        self.latency_weight = latency_weight
        self.discount = discount
        self.backoff_weight = backoff_weight
        self.ema = ema
        self.seed = seed
        self.greedy = greedy
        self._rng = random.Random(seed)
        self._stats: dict[tuple[str, str], ArmStats] = {}

    # -- estimativas ---------------------------------------------------------
    def _contexts(self, category: str) -> tuple[str, ...]:
        dom = domain_of(category)
        return (category,) if dom == category else (category, dom)

    def posterior(self, category: str, specialist: str) -> tuple[float, float]:
        """Parâmetros (α, β) da posterior de qualidade."""
        ctxs = self._contexts(category)
        alpha, beta = 1.0, 1.0
        for i, ctx in enumerate(ctxs):
            st = self._stats.get((ctx, specialist))
            if st is None:
                continue
            w = 1.0 if i == 0 else self.backoff_weight
            alpha += w * st.a
            beta += w * st.b
        return alpha, beta

    def _estimate(self, category: str, spec: Specialist, attr: str, nominal: float) -> float:
        for ctx in self._contexts(category):
            st = self._stats.get((ctx, spec.name))
            if st is not None and getattr(st, attr) is not None:
                return getattr(st, attr)
        return nominal

    def expected_utility(self, category: str, spec: Specialist) -> float:
        """Utilidade esperada (média da posterior), sem amostragem."""
        a, b = self.posterior(category, spec.name)
        return a / (a + b) - self._penalty(category, spec)

    def _penalty(self, category: str, spec: Specialist) -> float:
        cost = self._estimate(category, spec, "cost", spec.nominal_cost)
        lat = self._estimate(category, spec, "latency", spec.nominal_latency)
        return self.cost_weight * cost + self.latency_weight * lat

    # -- interface -----------------------------------------------------------
    def select(self, task, candidates):
        if not candidates:
            return None, {}
        scores: dict[str, float] = {}
        for spec in sorted(candidates, key=lambda s: s.name):
            a, b = self.posterior(task.category, spec.name)
            theta = a / (a + b) if self.greedy else self._rng.betavariate(a, b)
            scores[spec.name] = theta - self._penalty(task.category, spec)
        chosen = max(scores, key=lambda k: (scores[k], k))
        return chosen, scores

    def update(self, category, specialist, quality, cost, latency):
        q = min(1.0, max(0.0, float(quality)))
        for ctx in self._contexts(category):
            for (c, _), st in self._stats.items():
                if c == ctx:
                    st.a *= self.discount
                    st.b *= self.discount
            st = self._stats.setdefault((ctx, specialist), ArmStats())
            st.a += q
            st.b += 1.0 - q
            st.cost = cost if st.cost is None else (1 - self.ema) * st.cost + self.ema * cost
            st.latency = latency if st.latency is None else (1 - self.ema) * st.latency + self.ema * latency
            st.n += 1

    def stats(self) -> dict[tuple[str, str], ArmStats]:
        return dict(self._stats)

    # -- persistência / reversibilidade -------------------------------------
    def state_dict(self):
        return {
            "params": {
                "cost_weight": self.cost_weight,
                "latency_weight": self.latency_weight,
                "discount": self.discount,
                "backoff_weight": self.backoff_weight,
                "ema": self.ema,
                "seed": self.seed,
                "greedy": self.greedy,
            },
            "stats": [[ctx, name, asdict(st)] for (ctx, name), st in sorted(self._stats.items())],
        }

    def load_state_dict(self, state):
        params = state.get("params", {})
        for k, v in params.items():
            if k != "seed":
                setattr(self, k, v)
        self._stats = {(ctx, name): ArmStats(**st) for ctx, name, st in state.get("stats", [])}
