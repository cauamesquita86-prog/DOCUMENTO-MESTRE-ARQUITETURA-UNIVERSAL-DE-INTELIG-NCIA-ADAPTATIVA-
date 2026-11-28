"""Execução de especialistas em processo isolado.

``IsolatedSpecialist`` executa um especialista num **processo filho
dedicado**. Garantias (verificadas em ``tests/test_isolation.py``):

* uma exceção, um ``os._exit``, um laço infinito ou um bloqueio no
  especialista **não** derrubam nem travam o núcleo;
* o timeout é **efetivo**: ao expirar o prazo, o processo recebe pedido de
  encerramento (``terminate``: SIGTERM no POSIX, TerminateProcess no
  Windows); se não encerrar em ``grace`` segundos, é morto (``kill``). Limite
  operacional documentado: ``timeout + grace + kill_wait`` segundos;
* reinício automático após falha, com limite (``max_restarts`` por
  ``restart_window`` segundos); acima disso o especialista fica
  indisponível (``available() == False``) até ``reset()``;
* sem processos órfãos: o filho termina ao receber EOF do canal (o pai
  morreu ou fechou), ``close()`` é chamado no ``atexit`` e o filho é
  ``daemon``;
* mensagens em **JSON** (nunca pickle): um filho comprometido não consegue
  executar código no núcleo pela desserialização. Consequência: entradas e
  saídas precisam ser serializáveis em JSON;
* limites de recursos no POSIX (``memory_limit_mb`` → RLIMIT_AS,
  ``cpu_seconds`` → RLIMIT_CPU). **Não suportado no Windows** (ignorado,
  com evento registrado).

Custo: cada chamada atravessa o canal entre processos (medido em
``docs/AUDITORIA_ENGENHARIA.md``). Uma instância atende uma chamada por vez;
paralelismo vem de várias instâncias.
"""

from __future__ import annotations

import atexit
import importlib
import json
import multiprocessing as mp
import os
import threading
import time
import weakref
from collections import deque
from typing import Any

from .resilience import SpecialistTimeout
from .specialists import Specialist, SpecialistError
from .types import SpecialistOutput, Task

PROTOCOL_VERSION = 1
MAX_MESSAGE_BYTES = 4_000_000


class IsolationError(SpecialistError):
    """Falha da infraestrutura de isolamento (não do especialista)."""


class StartupTimeout(IsolationError):
    """O processo do especialista não ficou pronto dentro do prazo."""


class ProcessCrashed(IsolationError):
    """O processo do especialista terminou inesperadamente."""


class ProtocolError(IsolationError):
    """Mensagem inválida, grande demais ou não serializável no canal."""


class WorkerUnavailable(IsolationError):
    """Reinícios esgotados: o especialista foi desativado até ``reset()``."""


class ExecutionTimeout(SpecialistTimeout):
    """Prazo de execução excedido; o processo foi encerrado."""


class WorkerBusy(WorkerUnavailable):
    """O especialista estava ocupado com outra chamada durante todo o prazo desta."""


class RemoteError(SpecialistError):
    """O especialista lançou uma exceção dentro do processo isolado."""


# ---------------------------------------------------------------------------
# Lado do processo filho
# ---------------------------------------------------------------------------

def _apply_limits(memory_limit_mb: int | None, cpu_seconds: int | None) -> list[str]:
    notes = []
    if memory_limit_mb is None and cpu_seconds is None:
        return notes
    try:
        import resource
    except ImportError:
        return ["limites de recursos indisponíveis nesta plataforma"]
    if memory_limit_mb is not None:
        lim = int(memory_limit_mb) * 1024 * 1024
        try:
            resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
        except (ValueError, OSError) as exc:
            notes.append(f"RLIMIT_AS não aplicado: {exc}")
    if cpu_seconds is not None:
        try:
            resource.setrlimit(resource.RLIMIT_CPU, (int(cpu_seconds), int(cpu_seconds)))
        except (ValueError, OSError) as exc:
            notes.append(f"RLIMIT_CPU não aplicado: {exc}")
    return notes


def _send(conn, obj: dict) -> None:
    data = json.dumps(obj, ensure_ascii=False, allow_nan=False)
    conn.send_bytes(data.encode("utf-8"))


def _resolve_factory(path: str):
    module, _, attr = path.partition(":")
    if not module or not attr:
        raise ValueError(f"fábrica deve ser 'modulo:atributo', recebido {path!r}")
    return getattr(importlib.import_module(module), attr)


def _watch_parent() -> None:  # pragma: no cover (roda no filho)
    """Encerra o filho se o pai morrer, mesmo que o especialista esteja travado em código Python.

    Sem isso, um pai morto por SIGKILL durante uma chamada travada deixava o filho órfão
    consumindo CPU para sempre (o filho só notava o EOF ao voltar para ``recv``).
    Limite: código nativo que segura o GIL indefinidamente impede esta thread de rodar.
    """
    parent = mp.parent_process()
    if parent is None:
        return

    def watch() -> None:
        from multiprocessing.connection import wait
        wait([parent.sentinel])
        os._exit(70)

    threading.Thread(target=watch, name="maestro-parent-watchdog", daemon=True).start()


def _worker_main(conn, factory: str, kwargs: dict, memory_limit_mb, cpu_seconds) -> None:  # pragma: no cover (roda no filho)
    _watch_parent()
    try:
        notes = _apply_limits(memory_limit_mb, cpu_seconds)
        spec = _resolve_factory(factory)(**kwargs)
        if not isinstance(spec, Specialist):
            raise TypeError("a fábrica não devolveu um Specialist")
        _send(conn, {"type": "ready", "v": PROTOCOL_VERSION, "pid": os.getpid(), "describe": spec.describe(),
                     "notes": notes})
    except Exception as exc:
        try:
            _send(conn, {"type": "init_error", "error": f"{type(exc).__name__}: {exc}"})
        except Exception:
            pass
        return
    while True:
        try:
            raw = conn.recv_bytes(MAX_MESSAGE_BYTES)
        except (EOFError, OSError):
            return  # pai encerrou: não ficar órfão
        try:
            msg = json.loads(raw.decode("utf-8"))
        except ValueError:
            _send(conn, {"type": "protocol_error", "error": "mensagem não é JSON"})
            continue
        kind = msg.get("type")
        if kind == "ping":
            _send(conn, {"type": "pong", "t": msg.get("t")})
        elif kind == "shutdown":
            _send(conn, {"type": "bye"})
            return
        elif kind == "solve":
            t = msg["task"]
            task = Task(t["id"], t["category"], t["payload"], t.get("expected"), t.get("metadata") or {})
            t0 = time.perf_counter()
            try:
                out = spec.solve(task, int(msg.get("attempt", 0)))
                reply = {"type": "result", "value": out.value, "cost": out.cost, "latency": out.latency,
                         "wall": time.perf_counter() - t0}
                try:
                    _send(conn, reply)
                except (TypeError, ValueError) as exc:
                    _send(conn, {"type": "error", "error_type": "SerializationError",
                                 "error": f"resultado não serializável em JSON: {exc}"})
            except Exception as exc:
                _send(conn, {"type": "error", "error_type": type(exc).__name__, "error": str(exc)[:2000]})
        else:
            _send(conn, {"type": "protocol_error", "error": f"tipo desconhecido: {kind!r}"})


# ---------------------------------------------------------------------------
# Lado do núcleo
# ---------------------------------------------------------------------------

_LIVE: "weakref.WeakSet[IsolatedSpecialist]" = weakref.WeakSet()


@atexit.register
def _close_all() -> None:  # pragma: no cover
    for w in list(_LIVE):
        try:
            w.close()
        except Exception:
            pass


class IsolatedSpecialist(Specialist):
    """Especialista executado num processo filho dedicado.

    ``factory`` é um caminho ``"pacote.modulo:funcao"`` que, chamado com
    ``factory_kwargs``, devolve um ``Specialist``. ``domains``, custo e
    latência nominais vêm do especialista real (lidos na inicialização).
    """

    kind = "isolated"
    supports_deadline = True

    def __init__(self, factory: str, name: str | None = None, factory_kwargs: dict | None = None,
                 timeout: float = 30.0, start_timeout: float = 30.0, grace: float = 1.0, kill_wait: float = 5.0,
                 memory_limit_mb: int | None = None, cpu_seconds: int | None = None,
                 max_restarts: int = 3, restart_window: float = 60.0, lazy: bool = False):
        if timeout <= 0 or start_timeout <= 0 or grace < 0:
            raise ValueError("prazos devem ser positivos")
        module, _, attr = factory.partition(":")
        if not module or not attr or not all(p.isidentifier() for p in module.split(".") + [attr]):
            raise ValueError(f"fábrica deve ser 'pacote.modulo:funcao', recebido {factory!r}")
        self.factory = factory
        self.factory_kwargs = dict(factory_kwargs or {})
        json.dumps(self.factory_kwargs)  # precisa ser serializável
        self.start_timeout = start_timeout
        self.grace = grace
        self.kill_wait = kill_wait
        self.memory_limit_mb = memory_limit_mb
        self.cpu_seconds = cpu_seconds
        self.max_restarts = max_restarts
        self.restart_window = restart_window
        self._ctx = mp.get_context("spawn")
        self._proc = None
        self._conn = None
        self._lock = threading.Lock()
        self._restarts: deque[float] = deque()
        self._disabled = False
        self.events: list[dict[str, Any]] = []
        self.stats = {"calls": 0, "ok": 0, "remote_errors": 0, "timeouts": 0, "crashes": 0, "protocol_errors": 0,
                      "starts": 0, "restarts": 0, "kills": 0, "busy": 0}
        self._remote_describe: dict[str, Any] = {}
        super().__init__(name or factory.rsplit(":", 1)[-1], ("*",), 0.0, 0.0, version="isolated", timeout=None)
        self.call_timeout = timeout
        _LIVE.add(self)
        if not lazy:
            with self._lock:
                self._start()

    # -- ciclo de vida -------------------------------------------------------
    def _event(self, type_: str, **kw) -> None:
        ev = {"type": type_, "specialist": self.name, "pid": getattr(self._proc, "pid", None), "t": time.time(), **kw}
        self.events.append(ev)
        if len(self.events) > 1000:
            del self.events[:500]

    def _start(self) -> None:
        parent, child = self._ctx.Pipe(duplex=True)
        proc = self._ctx.Process(target=_worker_main, daemon=True, name=f"maestro-{self.name}",
                                 args=(child, self.factory, self.factory_kwargs, self.memory_limit_mb, self.cpu_seconds))
        proc.start()
        child.close()
        self._proc, self._conn = proc, parent
        self.stats["starts"] += 1
        if not parent.poll(self.start_timeout):
            self._kill(reason="startup_timeout")
            raise StartupTimeout(f"{self.name}: não ficou pronto em {self.start_timeout}s")
        try:
            msg = self._recv()
        except (EOFError, OSError):
            self._kill(reason="died_during_startup")
            raise ProcessCrashed(f"{self.name}: processo morreu na inicialização (exitcode={proc.exitcode})") from None
        if msg.get("type") != "ready":
            self._kill(reason="init_error")
            raise IsolationError(f"{self.name}: falha ao criar o especialista: {msg.get('error')}")
        d = msg["describe"]
        self.domains = tuple(d.get("capabilities", ("*",)))
        self.nominal_cost = float(d.get("estimated_cost", 0.0))
        self.nominal_latency = float(d.get("estimated_latency_s", 0.0))
        self.version = f"isolated/{d.get('version')}"
        self._remote_describe = d
        for n in msg.get("notes", []):
            self._event("limits_note", note=n)
        if (self.memory_limit_mb or self.cpu_seconds) and os.name == "nt":
            self._event("limits_unsupported", note="limites de recursos não são aplicados no Windows")
        self._event("started")

    def _recv(self) -> dict:
        raw = self._conn.recv_bytes(MAX_MESSAGE_BYTES)
        try:
            msg = json.loads(raw.decode("utf-8"))
        except ValueError:
            raise ProtocolError("resposta não é JSON") from None
        if not isinstance(msg, dict) or "type" not in msg:
            raise ProtocolError("resposta sem campo 'type'")
        return msg

    def _kill(self, reason: str) -> None:
        proc, conn = self._proc, self._conn
        self._proc = self._conn = None
        if conn is not None:
            try:
                conn.close()
            except OSError:
                pass
        if proc is None:
            return
        if proc.is_alive():
            proc.terminate()
            proc.join(self.grace)
            if proc.is_alive():
                proc.kill()
                self.stats["kills"] += 1
                proc.join(self.kill_wait)
        else:
            proc.join(0)
        self._event("stopped", reason=reason, exitcode=proc.exitcode, alive=proc.is_alive())
        try:
            proc.close()
        except ValueError:
            pass

    def _ensure_running(self) -> None:
        if self._disabled:
            raise WorkerUnavailable(f"{self.name}: desativado após {self.max_restarts} reinícios em {self.restart_window}s")
        if self._proc is not None and self._proc.is_alive():
            return
        now = time.monotonic()
        while self._restarts and now - self._restarts[0] > self.restart_window:
            self._restarts.popleft()
        if self._proc is not None or self.stats["starts"] > 0:
            if len(self._restarts) >= self.max_restarts:
                self._disabled = True
                self._event("disabled", restarts=len(self._restarts))
                raise WorkerUnavailable(f"{self.name}: reinícios esgotados")
            self._restarts.append(now)
            self.stats["restarts"] += 1
            self._event("restarting")
            if self._proc is not None:
                self._kill(reason="dead_before_call")
        self._start()

    def available(self) -> bool:
        return self._available and not self._disabled

    def reset(self) -> None:
        """Reabilita após desativação (reinícios esgotados)."""
        with self._lock:
            self._disabled = False
            self._restarts.clear()
            self._event("reset")

    def close(self) -> None:
        with self._lock:
            if self._conn is not None and self._proc is not None and self._proc.is_alive():
                try:
                    _send(self._conn, {"type": "shutdown"})
                    if self._conn.poll(self.grace):
                        self._recv()
                except (OSError, EOFError, ProtocolError):
                    pass
            self._kill(reason="close")

    def __del__(self):  # pragma: no cover
        try:
            self.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # -- diagnóstico -------------------------------------------------------
    def ping(self, timeout: float = 5.0) -> float:
        """Heartbeat: devolve o tempo de ida e volta em segundos."""
        if not self._lock.acquire(timeout=timeout):
            raise WorkerBusy(f"{self.name}: ocupado; heartbeat não enviado em {timeout}s")
        try:
            return self._ping_locked(timeout)
        finally:
            self._lock.release()

    def _ping_locked(self, timeout: float) -> float:
        self._ensure_running()
        t0 = time.perf_counter()
        _send(self._conn, {"type": "ping", "t": t0})
        if not self._conn.poll(timeout):
            self._kill(reason="heartbeat_timeout")
            raise ExecutionTimeout(f"{self.name}: sem resposta ao heartbeat em {timeout}s")
        msg = self._recv()
        if msg.get("type") != "pong":
            raise ProtocolError(f"esperado pong, recebido {msg.get('type')}")
        return time.perf_counter() - t0

    def status(self) -> dict[str, Any]:
        p = self._proc
        return {"name": self.name, "factory": self.factory, "pid": getattr(p, "pid", None),
                "alive": bool(p is not None and p.is_alive()), "disabled": self._disabled,
                "recent_restarts": len(self._restarts), **self.stats}

    def describe(self) -> dict[str, Any]:
        d = super().describe()
        d.update({"isolation": "process", "factory": self.factory, "timeout_s": self.call_timeout,
                  "memory_limit_mb": self.memory_limit_mb, "cpu_seconds": self.cpu_seconds, "status": self.status()})
        return d

    # -- execução ----------------------------------------------------------
    def solve(self, task: Task, attempt: int = 0, deadline: float | None = None) -> SpecialistOutput:
        timeout = self.call_timeout if deadline is None else min(self.call_timeout, deadline)
        # O prazo vale para a espera na fila também: um processo atende uma chamada por vez, e quem
        # espera não pode ficar preso além do próprio prazo (antes: 3 chamadas de 0,5 s levavam até 1,7 s).
        t_wait = time.monotonic()
        if not self._lock.acquire(timeout=timeout):
            self.stats["busy"] += 1
            raise WorkerBusy(f"{self.name}: ocupado durante todo o prazo de {timeout:.3f}s")
        try:
            return self._solve_locked(task, attempt, timeout - (time.monotonic() - t_wait))
        finally:
            self._lock.release()

    def _solve_locked(self, task: Task, attempt: int, timeout: float) -> SpecialistOutput:
        if timeout <= 0:
            self.stats["busy"] += 1
            raise WorkerBusy(f"{self.name}: prazo esgotado na fila")
        self.stats["calls"] += 1
        self._ensure_running()
        try:
            _send(self._conn, {"type": "solve", "attempt": attempt, "task": {
                "id": task.id, "category": task.category, "payload": task.payload,
                "expected": task.expected, "metadata": task.metadata}})
        except (TypeError, ValueError) as exc:
            self.stats["protocol_errors"] += 1
            raise ProtocolError(f"tarefa não serializável em JSON: {exc}") from None
        except (OSError, EOFError):
            self.stats["crashes"] += 1
            self._kill(reason="pipe_broken_on_send")
            raise ProcessCrashed(f"{self.name}: canal quebrado ao enviar") from None
        t0 = time.perf_counter()
        if not self._conn.poll(timeout):
            self.stats["timeouts"] += 1
            self._kill(reason="execution_timeout")
            raise ExecutionTimeout(f"{self.name}: prazo de {timeout:.3f}s excedido; processo encerrado")
        try:
            msg = self._recv()
        except (EOFError, OSError):
            code = self._proc.exitcode if self._proc is not None else None
            if self._proc is not None:
                self._proc.join(1)
                code = self._proc.exitcode
            self.stats["crashes"] += 1
            self._kill(reason="crashed")
            raise ProcessCrashed(f"{self.name}: processo terminou durante a execução (exitcode={code})") from None
        except ProtocolError:
            self.stats["protocol_errors"] += 1
            self._kill(reason="protocol_error")
            raise
        kind = msg.get("type")
        if kind == "result":
            self.stats["ok"] += 1
            lat = float(msg.get("latency") or 0.0) or (time.perf_counter() - t0)
            return SpecialistOutput(value=msg.get("value"), cost=float(msg.get("cost", 0.0)), latency=lat)
        if kind == "error":
            if msg.get("error_type") == "SerializationError":
                self.stats["protocol_errors"] += 1
                raise ProtocolError(msg.get("error", ""))
            self.stats["remote_errors"] += 1
            raise RemoteError(f"{msg.get('error_type')}: {msg.get('error')}")
        self.stats["protocol_errors"] += 1
        self._kill(reason="unexpected_message")
        raise ProtocolError(f"mensagem inesperada: {kind!r}")
