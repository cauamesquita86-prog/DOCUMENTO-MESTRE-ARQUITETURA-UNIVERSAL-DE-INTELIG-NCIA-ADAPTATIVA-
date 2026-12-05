"""Núcleo coordenador.

Responsabilidades (seção 2.1 do documento-mestre) implementadas aqui:

* interpretação estruturada da tarefa: categoria hierárquica + requisitos
  opcionais em ``task.metadata`` (``max_cost``, ``max_latency``);
* identificação de capacidades e descoberta de especialistas disponíveis
  (domínio declarado, disponibilidade, circuit breaker, requisitos);
* seleção dinâmica via ``Router``;
* execução com timeout e isolamento de falhas (exceção ≠ queda do núcleo);
* controle de orçamento com estimativa baseada no custo observado;
* avaliação, aprendizado do roteador, registro em memória e auditoria;
* recuperação: nova tentativa com outro especialista, por política explícita.

Separação entre **gabarito** e **verificador** (correção da auditoria v0.1):

* ``evaluator`` usa ``task.expected`` — só existe em benchmark/validação; é
  sempre usado para *medir*;
* ``verifier`` é uma função disponível em produção (ex.: ferramenta exata,
  checagem de formato). Só ele pode decidir uma nova tentativa por resposta
  ruim (``retry_on="verifier"``), e ele pode ser a fonte de aprendizado
  (``learn_from="verifier"``).
* ``retry_on="failure"`` (refazer com base no gabarito) existe apenas para
  experimentos offline e é marcado como tal.

Concorrência: ``run()`` pode ser chamado por várias threads sobre a mesma
instância. O estado compartilhado (gasto, reservas de orçamento, decisões,
eventos, custo observado, circuitos) é protegido por um ``RLock``; os
especialistas executam **fora** do lock (paralelismo preservado). O
orçamento é reservado atomicamente antes de cada chamada, de modo que
threads concorrentes não o ultrapassam pela estimativa. Especialistas
isolados (``IsolatedSpecialist``) atendem uma chamada por vez cada.

Ainda NÃO implementado: decomposição de objetivos em subtarefas e
interpretação de linguagem natural (ver ROADMAP.md).
"""

from __future__ import annotations

import itertools
import json
import logging
import threading
import time
from typing import IO, Any, Callable, Iterable, Sequence

from .evaluation import Evaluator
from .memory import Episode, ExperienceStore
from .resilience import CircuitBreaker, SpecialistTimeout, run_with_timeout
from .routing import Router
from .specialists import InvalidInput, Specialist, UnsupportedTask
from .redact import redact, secret_values_from_env
from .types import Decision, Outcome, Task

Verifier = Callable[[Task, Any], "float | bool | None"]

logger = logging.getLogger("maestro")

RETRY_POLICIES = ("error", "verifier", "failure")
LEARN_SOURCES = ("evaluator", "verifier")


# Falhas técnicas: contam para o circuit breaker e ensinam qualidade 0 ao roteador.
TECHNICAL_FAILURES = ("timeout", "error", "crash", "ipc", "startup_timeout", "unavailable")


def classify_error(exc: BaseException) -> str:
    """Distingue tipos de falha técnica (nenhum deles é 'resposta errada')."""
    from .isolation import ProcessCrashed, ProtocolError, StartupTimeout, WorkerBusy, WorkerUnavailable
    if isinstance(exc, WorkerBusy):
        return "busy"  # capacidade, não defeito: não abre circuito nem ensina qualidade 0; tenta outro
    if isinstance(exc, StartupTimeout):
        return "startup_timeout"
    if isinstance(exc, ProcessCrashed):
        return "crash"
    if isinstance(exc, ProtocolError):
        return "ipc"
    if isinstance(exc, WorkerUnavailable):
        return "unavailable"
    if isinstance(exc, (SpecialistTimeout, TimeoutError)):
        return "timeout"
    if isinstance(exc, InvalidInput):
        return "invalid_input"
    if isinstance(exc, UnsupportedTask):
        return "unsupported"
    return "error"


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
        verifier: Verifier | None = None,
        learn_from: str = "evaluator",
        default_timeout: float | None = None,
        breaker_threshold: int | None = 5,
        breaker_reset: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
        knowledge: Any = None,
        verifier_cost: float = 0.0,
        max_history: int | None = 100_000,  # decisões e eventos em memória (None = sem limite, só p/ análises curtas)
        verifier_trust: Any = None,
        audit_cost: float = 0.0,
        metrics: Any = None,
    ):
        if max_attempts < 1:
            raise ValueError("max_attempts deve ser >= 1")
        if retry_on not in RETRY_POLICIES:
            raise ValueError(f"retry_on deve ser um de {RETRY_POLICIES}")
        if learn_from not in LEARN_SOURCES:
            raise ValueError(f"learn_from deve ser um de {LEARN_SOURCES}")
        if (retry_on == "verifier" or learn_from == "verifier") and verifier is None:
            raise ValueError("retry_on/learn_from='verifier' exige um verifier")
        self._lock = threading.RLock()
        self._specialists: dict[str, Specialist] = {}
        self._breakers: dict[str, CircuitBreaker] = {}
        self.breaker_threshold = breaker_threshold
        self.breaker_reset = breaker_reset
        self.clock = clock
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
        self.retry_on = retry_on
        self.verifier = verifier
        self.learn_from = learn_from
        self.default_timeout = default_timeout
        self.knowledge = knowledge
        self.verifier_cost = verifier_cost
        # defesa contra verificador comprometido (maestro.feedback.VerifierTrust); None = confia sempre (padrão)
        self.verifier_trust = verifier_trust
        self.audit_cost = audit_cost
        # None = guarda tudo (padrão, compatível); um inteiro limita decisions/events em processos longos
        self.max_history = max_history
        # maestro.observability.Metrics (None = sem custo de instrumentação)
        self.metrics = metrics
        self.decisions: list[Decision] = []
        self.events: list[dict[str, Any]] = []
        self._observed_cost: dict[str, float] = {}
        self._router_events_seen = 0
        self._reserved = 0.0
        self._seq = itertools.count(1)
        self.counters = {"runs": 0, "attempts": 0, "successes": 0, "technical_failures": 0, "budget_refusals": 0}

    # -- registro de especialistas ------------------------------------------
    def register(self, specialist: Specialist) -> None:
        with self._lock:
            if specialist.name in self._specialists:
                raise ValueError(f"especialista duplicado: {specialist.name}")
            self._specialists[specialist.name] = specialist
            if self.breaker_threshold is not None:
                self._breakers[specialist.name] = CircuitBreaker(self.breaker_threshold, self.breaker_reset, self.clock)

    def unregister(self, name: str) -> Specialist:
        with self._lock:
            self._breakers.pop(name, None)
            return self._specialists.pop(name)

    def replace(self, specialist: Specialist) -> None:
        """Atualiza/substitui um especialista sem reiniciar o núcleo."""
        with self._lock:
            self._specialists[specialist.name] = specialist
            if self.breaker_threshold is not None:
                self._breakers[specialist.name] = CircuitBreaker(self.breaker_threshold, self.breaker_reset, self.clock)

    @property
    def specialists(self) -> dict[str, Specialist]:
        return dict(self._specialists)

    def breaker(self, name: str) -> CircuitBreaker | None:
        return self._breakers.get(name)

    def catalog(self) -> list[dict[str, Any]]:
        """Descoberta: metadados de todos os especialistas + estado do circuito."""
        out = []
        for s in self._specialists.values():
            d = s.describe()
            br = self._breakers.get(s.name)
            d["circuit"] = br.snapshot() if br else None
            d["observed_cost"] = self._observed_cost.get(s.name)
            out.append(d)
        return out

    def candidates(self, task: Task) -> list[Specialist]:
        """Especialistas capazes, disponíveis, com circuito liberado e dentro dos requisitos."""
        max_cost = task.metadata.get("max_cost")
        max_lat = task.metadata.get("max_latency")
        out = []
        with self._lock:
            specs = list(self._specialists.values())
        for s in specs:
            if not s.can_handle(task.category) or not s.available():
                continue
            if max_cost is not None and self._cost_estimate(s) > max_cost:
                continue
            if max_lat is not None and s.nominal_latency > max_lat:
                continue
            br = self._breakers.get(s.name)
            if br is not None and br.state == "open" and not br.allow():
                continue
            out.append(s)
        return out

    def _cost_estimate(self, s: Specialist) -> float:
        return max(s.nominal_cost, self._observed_cost.get(s.name, 0.0))

    # -- execução ------------------------------------------------------------
    def _choose(self, task: Task, pool: Sequence[Specialist]) -> tuple[Specialist | None, dict[str, float], float]:
        t0 = time.perf_counter()
        name, scores = self.router.select(task, pool)
        overhead = time.perf_counter() - t0
        if name is None:
            return None, scores, overhead
        spec = self._specialists.get(name)
        if spec is None or spec not in pool:
            raise RuntimeError(f"roteador {self.router.name} escolheu candidato inválido: {name}")
        return spec, scores, overhead

    def _verify(self, task: Task, value: Any) -> float | None:
        """Executa o verificador isolado: uma exceção nele vira evento e "sem veredito",
        nunca derruba o núcleo (auditoria 2026-11-28, F1)."""
        if self.verifier is None:
            return None
        try:
            v = self.verifier(task, value)
            return None if v is None else float(v)
        except Exception as exc:
            self._event({"type": "verifier_error", "task_id": task.id, "error": redact(f"{type(exc).__name__}: {exc}")})
            return None

    def _evaluate(self, task: Task, value: Any):
        """Avaliador isolado (F2): exceção em comparador customizado vira evento e "sem avaliação"."""
        try:
            return self.evaluator.evaluate(task, value)
        except Exception as exc:
            self._event({"type": "evaluator_error", "task_id": task.id, "error": redact(f"{type(exc).__name__}: {exc}")})
            return None

    def status(self) -> dict[str, Any]:
        """Estado observável do núcleo (para diagnóstico e ``python -m maestro status``)."""
        with self._lock:
            return {
                "router": self.router.name, "spent": self.spent, "reserved": self._reserved, "budget": self.budget,
                "counters": dict(self.counters), "events": len(self.events),
                "specialists": self.catalog(),
            }

    def run(self, task: Task) -> Outcome:
        t_run = time.perf_counter()
        out = self._run(task)
        m = self.metrics
        if m is not None:
            dom = task.category.split(".", 1)[0]
            res = "success" if out.success else (out.error_kind or "failure")
            m.inc("maestro_tasks_total", domain=dom, outcome=res)
            m.observe("maestro_task_seconds", time.perf_counter() - t_run, domain=dom)
            m.observe("maestro_routing_overhead_seconds", out.routing_overhead_s)
            m.inc("maestro_cost_total", out.cost, domain=dom)
            if out.attempts > 1:
                m.inc("maestro_retries_total", out.attempts - 1, domain=dom)
        return out

    def _run(self, task: Task) -> Outcome:
        execution = f"{self.run_id or 'exec'}-{next(self._seq)}"
        with self._lock:
            self.counters["runs"] += 1
        eligible = self.candidates(task)
        if not eligible:
            return Outcome(task.id, task.category, None, False, 0.0, 0.0, 0.0, 0,
                           error="no_capable_specialist", error_kind="no_candidate")

        tried: set[str] = set()
        total_cost = total_lat = overhead = 0.0
        last_spec: str | None = None
        last_error: str | None = None
        last_kind: str | None = None
        value = None
        quality = 0.0
        success = first_success = evaluated = False
        attempts = 0
        timeout_cap = task.metadata.get("max_latency")

        for attempt in range(self.max_attempts):
            untried = [s for s in eligible if s.name not in tried]
            spec, scores, oh = self._choose(task, untried or eligible)
            overhead += oh
            if spec is None and untried:
                # A estratégia recusou os não tentados (ex.: modelo único); repete com todos.
                spec, scores, oh = self._choose(task, eligible)
                overhead += oh
            if spec is None:
                last_error = last_error or "router_declined"
                last_kind = last_kind or "router_declined"
                break
            per_call = self._cost_estimate(spec) + (self.verifier_cost if self.verifier is not None else 0.0)
            with self._lock:  # reserva atômica: threads concorrentes não ultrapassam o orçamento estimado
                if self.budget is not None and self.spent + self._reserved + per_call > self.budget:
                    self.counters["budget_refusals"] += 1
                    if self.metrics is not None:
                        self.metrics.inc("maestro_budget_refusals_total")
                    last_error, last_kind = "budget_exhausted", "budget"
                    break
                self._reserved += per_call
                self.counters["attempts"] += 1
                self.decisions.append(Decision(task.id, task.category, self.router.name, spec.name, scores, attempt))
                if self.max_history is not None and len(self.decisions) > self.max_history:
                    del self.decisions[: len(self.decisions) - self.max_history]

            attempts += 1
            tried.add(spec.name)
            if self.metrics is not None:
                self.metrics.inc("maestro_selected_total", specialist=spec.name,
                                 domain=task.category.split(".", 1)[0], attempt=str(min(attempt, 3)))
            last_spec = spec.name

            timeout = spec.timeout if spec.timeout is not None else self.default_timeout
            if timeout_cap is not None:
                timeout = timeout_cap if timeout is None else min(timeout, timeout_cap)
            error = kind = None
            t_call = time.perf_counter()
            try:
                if getattr(spec, "supports_deadline", False):
                    # isolamento por processo: o próprio especialista aplica e garante o prazo
                    out = spec.solve(task, attempt, deadline=timeout)
                else:
                    out = run_with_timeout(lambda s=spec, a=attempt: s.solve(task, a), timeout)
                cost, lat, value = out.cost, out.latency, out.value
            except Exception as exc:  # isolamento: falha local não derruba o núcleo
                error, kind = redact(f"{type(exc).__name__}: {exc}", secret_values_from_env()), classify_error(exc)
                cost = 0.0 if kind == "busy" else spec.nominal_cost
                lat = timeout if kind == "timeout" and timeout else max(spec.nominal_latency, time.perf_counter() - t_call)
                value = None
            if self.metrics is not None:
                self.metrics.inc("maestro_attempts_total", specialist=spec.name, result=kind or "ok")
                self.metrics.observe("maestro_specialist_seconds", lat, specialist=spec.name)
            if error is not None:
                logger.warning("falha técnica", extra={"maestro_execution": execution, "specialist": spec.name,
                                                       "error_kind": kind, "task_id": task.id})

            ev = None if error else self._evaluate(task, value)
            ver = None if error else self._verify(task, value)
            if ver is not None and self.verifier_cost:
                cost += self.verifier_cost
            audited = False
            vt = self.verifier_trust
            if vt is not None and ver is not None and ev is not None and vt.should_audit(f"{task.id}#{attempt}", task.category):
                audited = True  # checagem de referência independente (custo próprio)
                cost += self.audit_cost
                with self._lock:
                    change = vt.record(task.category, ver, ev.success)
                    changes = list(getattr(vt, "last_changes", None) or ([(task.category, change)] if change else []))
                for key, state in changes:  # key: categoria ou domínio (VerifierTrust.pool_domain)
                    self._event({"type": f"verifier_{state}", "category": key, "task_category": task.category,
                                 "task_id": task.id, "trust": round(vt.trust(key), 3), "t": self.clock()})
            with self._lock:
                self._reserved -= per_call
                self.spent += cost
                prev = self._observed_cost.get(spec.name)
                self._observed_cost[spec.name] = cost if prev is None else 0.8 * prev + 0.2 * cost
                if kind in TECHNICAL_FAILURES:
                    self.counters["technical_failures"] += 1
            total_cost += cost
            total_lat += lat

            br = self._breakers.get(spec.name)
            if br is not None:
                if kind in TECHNICAL_FAILURES:
                    if br.record_failure():
                        self._event({"type": "circuit_open", "specialist": spec.name, "task_id": task.id,
                                     "execution": execution})
                elif error is None:
                    br.record_success()
            if error is not None:
                q, ok = 0.0, False
            elif ev is None:
                q, ok = float("nan"), (ver is None or ver >= 1.0)
            else:
                q, ok = ev.quality, ev.success

            learn_q = None
            if error is not None:
                learn_q = 0.0 if kind in TECHNICAL_FAILURES else None
            elif self.learn_from == "evaluator" and ev is not None:
                learn_q = q
            elif self.learn_from == "verifier" and ver is not None:
                if audited:
                    learn_q = q  # a referência auditada vale mais que o veredito
                elif vt is None or vt.usable(task.category):
                    learn_q = ver
                # categoria em quarentena: feedback do verificador ignorado (nem invertido)
            if learn_q is not None:
                self.router.update(task.category, spec.name, learn_q, cost, lat)
            self._collect_router_events()
            self._record(task, spec.name, attempt, ok if (error or ev) else None,
                         None if (ev is None and error is None) else q, cost, lat, error, scores)

            last_error, last_kind = error, kind
            evaluated = ev is not None
            quality = 0.0 if q != q else q  # NaN -> 0 para agregação
            success = ok
            if attempt == 0:
                first_success = ok
            if self._done(error, ok, ver):
                break

        if success:
            with self._lock:
                self.counters["successes"] += 1
        return Outcome(
            task_id=task.id, category=task.category, specialist=last_spec, success=success,
            quality=quality, cost=total_cost, latency=total_lat, attempts=attempts,
            error=None if success else last_error, value=value,
            routing_overhead_s=overhead, first_attempt_success=first_success, evaluated=evaluated,
            error_kind=None if success else last_kind,
        )

    def _done(self, error: str | None, ok: bool, ver: float | None) -> bool:
        if error is not None:
            return False
        if self.retry_on == "error":
            return True
        if self.retry_on == "verifier":
            return ver is None or ver >= 1.0
        return ok  # "failure": usa o gabarito — somente experimentos offline

    def run_many(self, tasks: Iterable[Task]) -> list[Outcome]:
        return [self.run(t) for t in tasks]

    # -- eventos / auditoria -------------------------------------------------
    def _collect_router_events(self) -> None:
        evs = getattr(self.router, "events", None)
        if not evs:
            return
        with self._lock:
            dropped = getattr(self.router, "events_dropped", 0)  # posição absoluta (o roteador poda o início)
            new = list(evs[max(0, self._router_events_seen - dropped):])
            self._router_events_seen = dropped + len(evs)
        for e in new:
            self._event(dict(e))

    def _event(self, ev: dict[str, Any]) -> None:
        ev.setdefault("run_id", self.run_id)
        with self._lock:
            self.events.append(ev)
            if self.max_history is not None and len(self.events) > self.max_history:
                del self.events[: len(self.events) - self.max_history]
        logger.info("evento %s", ev.get("type"), extra={"maestro_event": ev})
        if self.metrics is not None:  # adaptação, quarentena, circuito: quando ocorreu e onde
            typ = str(ev.get("type", "event"))
            self.metrics.inc("maestro_events_total", type=typ)
            self.metrics.set("maestro_last_event_timestamp_seconds", time.time(), type=typ)
        if self.memory is not None:
            self.memory.record_event(ev.get("type", "event"), ev)
        if self.knowledge is not None and ev.get("type") == "regime_change":
            self.knowledge.hypothesize(
                ev["specialist"], "performance_changed_on", ev["category"],
                confidence=0.5, rationale=f"alarme Page-Hinkley ({ev['direction']}); correlação temporal, não causa",
                source="coordinator")
        if self.audit_log is not None:
            with self._lock:
                self.audit_log.write(json.dumps({"event": ev}, ensure_ascii=False, default=str) + "\n")

    def _record(self, task, spec, attempt, success, quality, cost, lat, error, scores) -> None:
        if self.memory is not None:
            self.memory.record(Episode(task.id, task.category, spec, attempt, success, quality, cost, lat, error, scores, self.run_id))
        if self.audit_log is not None:
            with self._lock:
                self.audit_log.write(json.dumps({
                "run_id": self.run_id, "task_id": task.id, "category": task.category, "router": self.router.name,
                "attempt": attempt, "chosen": spec, "scores": scores, "success": success,
                "quality": quality, "cost": cost, "latency": lat, "error": error,
            }, ensure_ascii=False) + "\n")
