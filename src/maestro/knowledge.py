"""Base de conhecimento com estado epistêmico explícito (Fase 4 — mínima).

Finalidade mensurável: o sistema **nunca** apresenta uma hipótese ou
correlação como fato, e só promove uma afirmação de efeito a "observado"
com evidência *intervencional* (um teste controlado), não apenas
observacional. Cada afirmação tem estado, confiança, evidência e origem.

Estados: ``observed`` (fato com evidência), ``hypothesis``, ``inferred``
(derivado de premissas), ``refuted``. Consultas sem resposta retornam
``unknown`` — ausência de registro não é negação.

O que isto NÃO é: inferência causal geral, grafo causal estrutural ou
modelo probabilístico. Ver ROADMAP (Fase 4).
"""

from __future__ import annotations

import itertools
import threading
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Iterable

from .types import Task

CAUSAL_PREDICATES = frozenset({"causes", "caused_by", "degraded_on", "improved_on"})
STATUSES = ("observed", "hypothesis", "inferred", "refuted")


@dataclass
class Fact:
    id: int
    subject: str
    predicate: str
    object: str
    status: str
    confidence: float
    evidence: list[dict[str, Any]] = field(default_factory=list)
    premises: list[int] = field(default_factory=list)
    source: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class KnowledgeBase:
    def __init__(self):
        self._facts: dict[int, Fact] = {}
        self._ids = itertools.count(1)
        self._lock = threading.RLock()

    def _add(self, **kw) -> Fact:
        with self._lock:
            f = Fact(id=next(self._ids), **kw)
            self._facts[f.id] = f
            return f

    def observe(self, s: str, p: str, o: str, evidence: list[dict[str, Any]], source: str = "",
                evidence_kind: str = "observational") -> Fact:
        """Registra um fato observado. Predicados de efeito/causa exigem
        evidência intervencional; sem ela, viram hipótese (rebaixamento
        registrado em ``note``)."""
        if not evidence:
            raise ValueError("um fato observado exige evidência")
        if p in CAUSAL_PREDICATES and evidence_kind != "interventional":
            return self._add(subject=s, predicate=p, object=o, status="hypothesis", confidence=0.5,
                             evidence=list(evidence), source=source,
                             note="rebaixado: afirmação causal sem evidência intervencional")
        return self._add(subject=s, predicate=p, object=o, status="observed", confidence=1.0,
                         evidence=list(evidence), source=source)

    def hypothesize(self, s: str, p: str, o: str, confidence: float = 0.5, rationale: str = "", source: str = "") -> Fact:
        if not 0.0 <= confidence < 1.0:
            raise ValueError("confiança de hipótese deve estar em [0, 1)")
        return self._add(subject=s, predicate=p, object=o, status="hypothesis", confidence=confidence,
                         source=source, note=rationale)

    def infer(self, s: str, p: str, o: str, premises: Iterable[int], rule: str) -> Fact:
        prem = [self._facts[i] for i in premises]
        if not prem:
            raise ValueError("inferência exige premissas")
        if any(f.status == "refuted" for f in prem):
            raise ValueError("premissa refutada")
        conf = min(f.confidence for f in prem)
        note = rule + ("; depende de hipótese" if any(f.status == "hypothesis" for f in prem) else "")
        return self._add(subject=s, predicate=p, object=o, status="inferred", confidence=conf,
                         premises=[f.id for f in prem], note=note)

    def test_hypothesis(self, fact_id: int, effect: float, ci_halfwidth: float, margin: float,
                        evidence: dict[str, Any]) -> Fact:
        """Decide uma hipótese com um **teste intervencional** (entrada
        controlada pelo sistema). ``effect`` é a mudança medida (ex.: queda de
        acurácia num conjunto de sondagem fixo); confirma se ``effect −
        ci > margin``, refuta se ``effect + ci < margin``, senão mantém."""
        f = self._facts[fact_id]
        if f.status != "hypothesis":
            raise ValueError("só hipóteses podem ser testadas")
        f.evidence.append(dict(evidence, kind="interventional", effect=effect, ci95=ci_halfwidth))
        if effect - ci_halfwidth > margin:
            f.status, f.confidence = "observed", 1.0
        elif effect + ci_halfwidth < margin:
            f.status, f.confidence = "refuted", 0.0
        return f

    def ask(self, s: str, p: str, o: str) -> dict[str, Any]:
        matches = [f for f in self._facts.values() if (f.subject, f.predicate, f.object) == (s, p, o)]
        if not matches:
            return {"status": "unknown", "subject": s, "predicate": p, "object": o}
        return matches[-1].to_dict()

    def query(self, s: str | None = None, p: str | None = None, o: str | None = None,
              status: str | None = None) -> list[Fact]:
        return [f for f in self._facts.values()
                if (s is None or f.subject == s) and (p is None or f.predicate == p)
                and (o is None or f.object == o) and (status is None or f.status == status)]

    def to_list(self) -> list[dict[str, Any]]:
        return [f.to_dict() for f in self._facts.values()]


def probe_accuracy(solve: Callable[[Task], Any], tasks: list[Task]) -> tuple[float, float]:
    """Acurácia (e meia-largura IC 95%, aproximação normal) num conjunto de
    sondagem fixo — a intervenção: as entradas são escolhidas pelo sistema,
    eliminando a confusão com mudanças na distribuição de tarefas."""
    hits = 0
    for t in tasks:
        try:
            hits += int(solve(t) == t.expected)
        except Exception:
            pass
    n = len(tasks)
    p = hits / n if n else 0.0
    return p, (1.96 * (p * (1 - p) / n) ** 0.5 if n else float("inf"))
