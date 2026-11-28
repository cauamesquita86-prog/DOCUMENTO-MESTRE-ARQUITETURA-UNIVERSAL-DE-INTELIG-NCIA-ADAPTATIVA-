"""Núcleo coordenador.

Responsabilidades (seção 2.1 do documento-mestre) implementadas aqui:

* identificar recursos disponíveis (registro de especialistas e capacidades);
* selecionar a estratégia via ``Router``;
* executar com isolamento de falhas (uma exceção de especialista nunca
  derruba o núcleo);
* avaliar, alimentar o aprendizado do roteador e gravar a experiência;
* reorganizar a execução: em caso de falha, tentar outro especialista até
  ``max_attempts``, respeitando o orçamento de custo. Por padrão
  (``retry_on="error"``) só exceções disparam nova tentativa, pois respostas
  erradas normalmente não são detectáveis sem um verificador.

Ainda NÃO implementado: decomposição de problemas em subtarefas e
interpretação de objetivos em linguagem natural (ver ROADMAP.md).
"""

from __future__ import annotations

import json
import time
from typing import IO, Iterable, Sequence

from .evaluation import Evaluator
from .memory import Episode, ExperienceStore
from .routing import Router
from .specialists import Specialist
from .types import Decision, Outcome, Task


class Coordinator:
    def __init__(
        self,
        specialists: Iterable[Specialist],
        router: Router,
        evaluator: Evaluator | None = None,
        memory: ExperienceStore | None = None,
        max_attempts: int = 1,
        budget: float | None = None,
        audit_log: IO[str] | None = None,
        run_id: str | None = None,
        retry_on: str = "error",
    ):
        if max_attempts < 1:
            raise ValueError("max_attempts deve ser >= 1")
        if retry_on not in ("error", "failure"):
            raise ValueError("retry_on deve ser 'error' ou 'failure'")
        # "error": só falhas detectáveis em produção (exceções) disparam nova tentativa.
        # "failure": qualquer avaliação negativa dispara — pressupõe um verificador
        #            confiável disponível em tempo de execução.
        self.retry_on = retry_on
        self._specialists: dict[str, Specialist] = {}
        for s in specialists:
            self.register(s)
        self.router = router
        self.evaluator = evaluator or Evaluator()
        self.memory = memory
        self.max_attempts = max_attempts
        self.budget = budget
        self.spent = 0.0
        self.audit_log = audit_log
        self.run_id = run_id
        self.decisions: list[Decision] = []

    # -- registro de especialistas ------------------------------------------
    def register(self, specialist: Specialist) -> None:
        if specialist.name in self._specialists:
            raise ValueError(f"especialista duplicado: {specialist.name}")
        self._specialists[specialist.name] = specialist

    def unregister(self, name: str) -> Specialist:
        return self._specialists.pop(name)

    def replace(self, specialist: Specialist) -> None:
        self._specialists[specialist.name] = specialist

    @property
    def specialists(self) -> dict[str, Specialist]:
        return dict(self._specialists)

    def candidates(self, task: Task) -> list[Specialist]:
        return [s for s in self._specialists.values() if s.can_handle(task.category)]

    # -- execução ------------------------------------------------------------
    def _choose(self, task: Task, pool: Sequence[Specialist], attempt: int) -> tuple[Specialist | None, dict[str, float], float]:
        t0 = time.perf_counter()
        name, scores = self.router.select(task, pool)
        overhead = time.perf_counter() - t0
        if name is None:
            return None, scores, overhead
        spec = self._specialists.get(name)
        if spec is None or spec not in pool:
            raise RuntimeError(f"roteador {self.router.name} escolheu candidato inválido: {name}")
        return spec, scores, overhead

    def run(self, task: Task) -> Outcome:
        eligible = self.candidates(task)
        if not eligible:
            return Outcome(task.id, task.category, None, False, 0.0, 0.0, 0.0, 0, error="no_capable_specialist")

        tried: set[str] = set()
        total_cost = total_lat = overhead = 0.0
        last_spec: str | None = None
        last_error: str | None = None
        value = None
        quality = 0.0
        success = first_success = evaluated = False
        attempts = 0

        for attempt in range(self.max_attempts):
            untried = [s for s in eligible if s.name not in tried]
            spec, scores, oh = self._choose(task, untried or eligible, attempt)
            overhead += oh
            if spec is None and untried:
                # A estratégia recusou os não tentados (ex.: modelo único); repete com todos.
                spec, scores, oh = self._choose(task, eligible, attempt)
                overhead += oh
            if spec is None:
                last_error = last_error or "router_declined"
                break
            if self.budget is not None and self.spent + spec.nominal_cost > self.budget:
                last_error = "budget_exhausted"
                break

            attempts += 1
            tried.add(spec.name)
            last_spec = spec.name
            decision = Decision(task.id, task.category, self.router.name, spec.name, scores, attempt)
            self.decisions.append(decision)

            error = None
            try:
                out = spec.solve(task, attempt)
                cost, lat, value = out.cost, out.latency, out.value
            except Exception as exc:  # isolamento: falha local não derruba o núcleo
                error = f"{type(exc).__name__}: {exc}"
                cost, lat, value = spec.nominal_cost, spec.nominal_latency, None
            self.spent += cost
            total_cost += cost
            total_lat += lat

            ev = None if error else self.evaluator.evaluate(task, value)
            if error is not None:
                q, ok = 0.0, False
            elif ev is None:
                q, ok = float("nan"), True  # sem referência: executa sem avaliar
            else:
                q, ok = ev.quality, ev.success

            if error is not None or ev is not None:
                self.router.update(task.category, spec.name, 0.0 if error else q, cost, lat)
            self._record(task, spec.name, attempt, ok if (error or ev) else None,
                         None if (ev is None and error is None) else q, cost, lat, error, scores)

            last_error = error
            evaluated = ev is not None
            quality = 0.0 if q != q else q  # NaN -> 0 para agregação
            success = ok
            if attempt == 0:
                first_success = ok
            if ok or (self.retry_on == "error" and error is None):
                break

        return Outcome(
            task_id=task.id, category=task.category, specialist=last_spec, success=success,
            quality=quality, cost=total_cost, latency=total_lat, attempts=attempts,
            error=None if success else last_error, value=value,
            routing_overhead_s=overhead, first_attempt_success=first_success, evaluated=evaluated,
        )

    def run_many(self, tasks: Iterable[Task]) -> list[Outcome]:
        return [self.run(t) for t in tasks]

    def _record(self, task, spec, attempt, success, quality, cost, lat, error, scores) -> None:
        if self.memory is not None:
            self.memory.record(Episode(task.id, task.category, spec, attempt, success, quality, cost, lat, error, scores, self.run_id))
        if self.audit_log is not None:
            self.audit_log.write(json.dumps({
                "run_id": self.run_id, "task_id": task.id, "category": task.category, "router": self.router.name,
                "attempt": attempt, "chosen": spec, "scores": scores, "success": success,
                "quality": quality, "cost": cost, "latency": lat, "error": error,
            }, ensure_ascii=False) + "\n")
