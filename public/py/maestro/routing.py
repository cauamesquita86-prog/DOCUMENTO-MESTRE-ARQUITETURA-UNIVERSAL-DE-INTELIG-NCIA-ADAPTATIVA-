"""Estratégias de roteamento.

Três estratégias do *Intelligence Routing Challenge*:

* ``FixedRouter``      — A. modelo único: sempre o mesmo especialista.
* ``RuleBasedRouter``  — B. roteamento convencional por regras estáticas.
* ``AdaptiveRouter``   — C. maestro adaptativo (Thompson sampling descontado
  com compartilhamento hierárquico, penalização de custo/latência e, opcional,
  detecção de mudança de regime por Page-Hinkley).

E uma estratégia de comparação externa:

* ``CascadeRouter``    — cascata de custo crescente inspirada em FrugalGPT
  (Chen et al., 2023): tenta o especialista mais barato e escala quando um
  verificador rejeita a resposta. Não é a implementação original.

A formulação matemática está em ``docs/MODELOS_MATEMATICOS.md``.
"""

from __future__ import annotations

import math
import random
import threading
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


class PageHinkley:
    """Detector de mudança de média em duas direções (forma CUSUM do teste
    de Page-Hinkley).

    ``g↓ ← max(0, g↓ + (x̄ − x − δ))`` e ``g↑ ← max(0, g↑ + (x − x̄ − δ))``;
    alarme quando ``g > λ`` após ``min_samples`` observações. Após o alarme
    o detector é reiniciado.

    ``scale_by_variance`` (padrão desde a auditoria de 2026-11-28): δ e λ são
    multiplicados por ``max(σ̂, σ_ref)/σ_ref``, onde ``σ̂ = √(x̄(1−x̄))`` é o
    desvio da linha de base do próprio especialista e ``σ_ref = √(0,95·0,05)``.
    Especialistas precisos mantêm o comportamento original; especialistas
    ruidosos deixam de gerar alarmes falsos em excesso (medido em sementes de
    validação: pior caso 10,9 → 0,29 alarmes/1000 obs.; ver
    docs/MODELOS_MATEMATICOS.md §2.5). Antes de ``warmup`` observações, usa a
    escala máxima de Bernoulli (σ = 0,5), conservadora. Observações ``None``
    ou ``NaN`` (dados ausentes) são ignoradas.
    """

    SIGMA_REF = math.sqrt(0.95 * 0.05)

    def __init__(self, delta: float = 0.05, threshold: float = 4.0, min_samples: int = 10,
                 scale_by_variance: bool = True, warmup: int = 20):
        if delta < 0 or threshold <= 0 or min_samples < 1 or warmup < 1:
            raise ValueError("parâmetros inválidos")
        self.delta, self.threshold, self.min_samples = delta, threshold, min_samples
        self.scale_by_variance, self.warmup = scale_by_variance, warmup
        self.reset()

    def reset(self) -> None:
        self.n = 0
        self.mean = 0.0
        self.g_down = 0.0
        self.g_up = 0.0

    def scale(self) -> float:
        if not self.scale_by_variance:
            return 1.0
        sigma = 0.5 if self.n < self.warmup else math.sqrt(max(self.mean * (1.0 - self.mean), 0.0))
        return max(sigma, self.SIGMA_REF) / self.SIGMA_REF

    def update(self, x: float | None) -> str | None:
        if x is None or x != x:  # dado ausente
            return None
        self.n += 1
        self.mean += (x - self.mean) / self.n
        s = self.scale()
        delta, threshold = self.delta * s, self.threshold * s
        self.g_down = max(0.0, self.g_down + (self.mean - x - delta))
        self.g_up = max(0.0, self.g_up + (x - self.mean - delta))
        if self.n < self.min_samples:
            return None
        if self.g_down > threshold:
            self.reset()
            return "decrease"
        if self.g_up > threshold:
            self.reset()
            return "increase"
        return None

    def to_dict(self) -> dict[str, float]:
        return {"n": self.n, "mean": self.mean, "g_down": self.g_down, "g_up": self.g_up}


_PARAM_SPEC: dict[str, tuple[type, float, float]] = {
    "cost_weight": (float, 0.0, 1e6),
    "latency_weight": (float, 0.0, 1e6),
    "discount": (float, 1e-9, 1.0),
    "backoff_weight": (float, 0.0, 1.0),
    "ema": (float, 1e-9, 1.0),
    "ph_delta": (float, 0.0, 1.0),
    "ph_threshold": (float, 1e-9, 1e6),
    "domain_reset_factor": (float, 0.0, 1.0),
}


class AdaptiveRouter(Router):
    """Estratégia C: maestro adaptativo.

    Para cada candidato *k* na tarefa de categoria *c* (domínio *d*):

    * posterior de qualidade ``Beta(α, β)`` com
      ``α = 1 + a[c,k] + η·a[d,k]`` e ``β = 1 + b[c,k] + η·b[d,k]``;
    * amostra ``θ ~ Beta(α, β)`` (Thompson sampling);
    * utilidade ``U = θ − λc·ĉ − λl·l̂``;
    * escolhe ``argmax U``.

    A cada atualização, todos os braços do contexto são multiplicados por
    ``γ`` (desconto): janela efetiva de ~``1/(1−γ)`` observações.

    Com ``change_detection=True``, um detector Page-Hinkley por
    (categoria, especialista) monitora a qualidade; num alarme, a evidência
    do braço na categoria é descartada e a do domínio é multiplicada por
    ``domain_reset_factor`` (transferência parcial: a mudança numa categoria
    não é generalizada integralmente ao domínio). Cada alarme é registrado
    em ``events``.
    """

    MAX_EVENTS = 10_000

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
        change_detection: bool = False,
        ph_delta: float = 0.05,
        ph_threshold: float = 4.0,
        ph_min_samples: int = 10,
        domain_reset_factor: float = 0.5,
        ph_scale_by_variance: bool = True,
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
        self.change_detection = change_detection
        self.ph_delta = ph_delta
        self.ph_threshold = ph_threshold
        self.ph_min_samples = ph_min_samples
        self.domain_reset_factor = domain_reset_factor
        self.ph_scale_by_variance = ph_scale_by_variance
        if change_detection:
            self.name = "adaptive_cd"
        self._rng = random.Random(seed)
        self._lock = threading.RLock()  # select/update/state concorrentes (núcleo thread-safe)
        # índice por contexto: custo de atualização O(braços do contexto)
        self._stats: dict[str, dict[str, ArmStats]] = {}
        self._detectors: dict[tuple[str, str], PageHinkley] = {}
        self.events: list[dict[str, Any]] = []
        self.events_dropped = 0
        self._updates = 0

    # -- estimativas ---------------------------------------------------------
    def _contexts(self, category: str) -> tuple[str, ...]:
        dom = domain_of(category)
        return (category,) if dom == category else (category, dom)

    def _arm(self, ctx: str, name: str) -> ArmStats | None:
        return self._stats.get(ctx, {}).get(name)

    def posterior(self, category: str, specialist: str) -> tuple[float, float]:
        """Parâmetros (α, β) da posterior de qualidade."""
        alpha, beta = 1.0, 1.0
        for i, ctx in enumerate(self._contexts(category)):
            st = self._arm(ctx, specialist)
            if st is None:
                continue
            w = 1.0 if i == 0 else self.backoff_weight
            alpha += w * st.a
            beta += w * st.b
        return alpha, beta

    def _estimate(self, category: str, spec: Specialist, attr: str, nominal: float) -> float:
        for ctx in self._contexts(category):
            st = self._arm(ctx, spec.name)
            if st is not None and getattr(st, attr) is not None:
                return getattr(st, attr)
        return nominal

    def expected_utility(self, category: str, spec: Specialist) -> float:
        """Utilidade esperada (média da posterior), sem amostragem."""
        a, b = self.posterior(category, spec.name)
        return a / (a + b) - self._penalty(category, spec)

    def uncertainty(self, category: str, specialist: str) -> float:
        """Desvio-padrão da posterior Beta (incerteza estatística)."""
        a, b = self.posterior(category, specialist)
        return ((a * b) / ((a + b) ** 2 * (a + b + 1))) ** 0.5

    def _penalty(self, category: str, spec: Specialist) -> float:
        cost = self._estimate(category, spec, "cost", spec.nominal_cost)
        lat = self._estimate(category, spec, "latency", spec.nominal_latency)
        return self.cost_weight * cost + self.latency_weight * lat

    def explain(self, category: str, candidates: Sequence[Specialist]) -> list[dict[str, Any]]:
        """Decomposição auditável da decisão para cada candidato."""
        rows = []
        for spec in sorted(candidates, key=lambda s: s.name):
            a, b = self.posterior(category, spec.name)
            rows.append({
                "specialist": spec.name, "alpha": a, "beta": b, "mean_quality": a / (a + b),
                "uncertainty": self.uncertainty(category, spec.name),
                "est_cost": self._estimate(category, spec, "cost", spec.nominal_cost),
                "est_latency": self._estimate(category, spec, "latency", spec.nominal_latency),
                "expected_utility": self.expected_utility(category, spec),
            })
        return rows

    # -- interface -----------------------------------------------------------
    def select(self, task, candidates):
        if not candidates:
            return None, {}
        with self._lock:
            return self._select(task, candidates)

    def _select(self, task, candidates):
        scores: dict[str, float] = {}
        for spec in sorted(candidates, key=lambda s: s.name):
            a, b = self.posterior(task.category, spec.name)
            theta = a / (a + b) if self.greedy else self._rng.betavariate(a, b)
            scores[spec.name] = theta - self._penalty(task.category, spec)
        chosen = max(scores, key=lambda k: (scores[k], k))
        return chosen, scores

    def update(self, category, specialist, quality, cost, latency):
        with self._lock:
            self._update(category, specialist, quality, cost, latency)

    def _update(self, category, specialist, quality, cost, latency):
        q = float(quality)
        if q != q:  # NaN: dado ausente não altera o estado
            return
        q = min(1.0, max(0.0, q))
        self._updates += 1
        for ctx in self._contexts(category):
            arms = self._stats.setdefault(ctx, {})
            for st in arms.values():
                st.a *= self.discount
                st.b *= self.discount
            st = arms.setdefault(specialist, ArmStats())
            st.a += q
            st.b += 1.0 - q
            st.cost = cost if st.cost is None else (1 - self.ema) * st.cost + self.ema * cost
            st.latency = latency if st.latency is None else (1 - self.ema) * st.latency + self.ema * latency
            st.n += 1
        if self.change_detection:
            det = self._detectors.setdefault(
                (category, specialist),
                PageHinkley(self.ph_delta, self.ph_threshold, self.ph_min_samples, self.ph_scale_by_variance))
            direction = det.update(q)
            if direction is not None:
                self._on_change(category, specialist, direction)

    def _on_change(self, category: str, specialist: str, direction: str) -> None:
        ctxs = self._contexts(category)
        st = self._arm(ctxs[0], specialist)
        if st is not None:
            st.a = st.b = 0.0
        if len(ctxs) > 1:
            dst = self._arm(ctxs[1], specialist)
            if dst is not None:
                dst.a *= self.domain_reset_factor
                dst.b *= self.domain_reset_factor
        self.events.append({"type": "regime_change", "category": category, "specialist": specialist,
                            "direction": direction, "update": self._updates})
        if len(self.events) > self.MAX_EVENTS:  # limite de memória em processos longos; consumidores usam events_dropped
            k = len(self.events) - self.MAX_EVENTS // 2
            del self.events[:k]
            self.events_dropped = getattr(self, "events_dropped", 0) + k

    def stats(self) -> dict[tuple[str, str], ArmStats]:
        return {(ctx, name): st for ctx, arms in self._stats.items() for name, st in arms.items()}

    # -- persistência / reversibilidade -------------------------------------
    def state_dict(self):
        with self._lock:
            return self._state_dict()

    def _state_dict(self):
        return {
            "params": {k: getattr(self, k) for k in _PARAM_SPEC}
            | {"greedy": self.greedy, "change_detection": self.change_detection, "ph_min_samples": self.ph_min_samples,
               "ph_scale_by_variance": self.ph_scale_by_variance},
            "stats": [[ctx, name, asdict(st)] for (ctx, name), st in sorted(self.stats().items())],
            "detectors": [[c, k, d.to_dict()] for (c, k), d in sorted(self._detectors.items())],
            # estado do gerador aleatório: torna a restauração reprodutível (F5)
            "rng_state": [self._rng.getstate()[0], list(self._rng.getstate()[1]), self._rng.getstate()[2]],
        }

    def load_state_dict(self, state):
        """Restaura estado validando parâmetros (lista branca + faixas).

        Um snapshot corrompido ou malicioso não pode definir atributos
        arbitrários do objeto (falha encontrada na auditoria v0.1).
        """
        with self._lock:
            self._load_state_dict(state)

    def _load_state_dict(self, state):
        params = state.get("params", {})
        for k, v in params.items():
            if k in _PARAM_SPEC:
                typ, lo, hi = _PARAM_SPEC[k]
                if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= float(v) <= hi:
                    raise ValueError(f"parâmetro inválido no snapshot: {k}={v!r}")
                setattr(self, k, float(v))
            elif k in ("greedy", "change_detection", "ph_scale_by_variance"):
                if not isinstance(v, bool):
                    raise ValueError(f"parâmetro inválido no snapshot: {k}={v!r}")
                setattr(self, k, v)
            elif k == "ph_min_samples":
                if isinstance(v, bool) or not isinstance(v, int) or v < 1:
                    raise ValueError(f"parâmetro inválido no snapshot: {k}={v!r}")
                self.ph_min_samples = v
            else:
                raise ValueError(f"parâmetro desconhecido no snapshot: {k!r}")
        stats: dict[str, dict[str, ArmStats]] = {}
        for ctx, name, st in state.get("stats", []):
            if not isinstance(ctx, str) or not isinstance(name, str) or not isinstance(st, dict):
                raise ValueError("estatística inválida no snapshot")
            stats.setdefault(ctx, {})[name] = ArmStats(**{k: st[k] for k in ("a", "b", "cost", "latency", "n") if k in st})
        self._stats = stats
        rs = state.get("rng_state")
        if rs is not None:  # opcional: snapshots antigos (v0.2.0) não têm este campo
            try:
                self._rng.setstate((int(rs[0]), tuple(int(x) for x in rs[1]), None if rs[2] is None else float(rs[2])))
            except (TypeError, ValueError, IndexError):
                raise ValueError("rng_state inválido no snapshot") from None
        self._detectors = {}
        for c, k, d in state.get("detectors", []):
            det = PageHinkley(self.ph_delta, self.ph_threshold, self.ph_min_samples, self.ph_scale_by_variance)
            det.n, det.mean, det.g_down, det.g_up = int(d["n"]), float(d["mean"]), float(d["g_down"]), float(d["g_up"])
            self._detectors[(c, k)] = det


class CascadeRouter(Router):
    """Cascata de custo crescente (inspirada em FrugalGPT).

    Escolhe o candidato de menor custo nominal entre os ainda não tentados.
    Deve ser usada com ``Coordinator(retry_on="verifier", verifier=...)``:
    a escalada para o próximo nível depende de um verificador disponível em
    tempo de execução, não do gabarito.
    """

    name = "cascade"

    def select(self, task, candidates):
        if not candidates:
            return None, {}
        ordered = sorted(candidates, key=lambda s: (s.nominal_cost, s.name))
        return ordered[0].name, {s.name: -s.nominal_cost for s in ordered}
