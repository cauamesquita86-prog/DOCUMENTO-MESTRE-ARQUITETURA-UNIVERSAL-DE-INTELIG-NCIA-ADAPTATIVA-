"""Observabilidade: logs estruturados (JSON por linha) com mascaramento de segredos.

O núcleo emite eventos em ``logging.getLogger("maestro")`` (circuito aberto,
mudança de regime, falhas técnicas, erros de verificador/avaliador). Para
vê-los em formato estruturado::

    from maestro.observability import configure_logging
    configure_logging(level="INFO", json_format=True)

Cada linha é um objeto JSON com ``ts``, ``level``, ``logger``, ``message`` e
os campos de contexto (``maestro_event``, ``maestro_execution``,
``specialist``, ``error_kind``, ``task_id``). Mensagens passam por
``maestro.redact`` antes de serem escritas.
"""

from __future__ import annotations

import bisect
import collections
import json
import logging
import sys
import threading
import time
from typing import Any

from .redact import redact, secret_values_from_env

_CONTEXT_FIELDS = ("maestro_event", "maestro_execution", "specialist", "error_kind", "task_id")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out: dict[str, Any] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)) + f".{int(record.msecs):03d}Z",
            "level": record.levelname, "logger": record.name,
            "message": redact(record.getMessage(), secret_values_from_env()),
        }
        for k in _CONTEXT_FIELDS:
            if hasattr(record, k):
                out[k] = getattr(record, k)
        if record.exc_info:
            out["exception"] = redact(self.formatException(record.exc_info), secret_values_from_env())
        return redact(json.dumps(out, ensure_ascii=False, default=str), secret_values_from_env())


def configure_logging(level: str | int = "INFO", json_format: bool = True, stream=None) -> logging.Logger:
    """Configura o logger ``maestro`` (idempotente: substitui o handler anterior)."""
    logger = logging.getLogger("maestro")
    for h in list(logger.handlers):
        if getattr(h, "_maestro", False):
            logger.removeHandler(h)
    handler = logging.StreamHandler(stream or sys.stderr)
    handler._maestro = True  # type: ignore[attr-defined]
    handler.setFormatter(JsonFormatter() if json_format else logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
    return logger


# ---------------------------------------------------------------------------------------------------------------
# Métricas (biblioteca padrão): contadores, medidores e histogramas com rótulos, exportados no formato de texto do
# Prometheus. Cardinalidade limitada (``max_series``): séries novas acima do limite vão para o rótulo "_overflow" em
# vez de crescer a memória sem fim. Nenhum valor de rótulo vem de conteúdo de tarefa — só nomes de categoria
# (domínio), especialista, tipo de evento e resultado.


LATENCY_BUCKETS = (0.0005, 0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0)


class Metrics:
    def __init__(self, max_series: int = 2000, window: int = 4096):
        self._lock = threading.Lock()
        self._counters: dict[tuple, float] = {}
        self._gauges: dict[tuple, float] = {}
        self._hist: dict[tuple, list] = {}  # chave -> [contagens por bucket, soma, n]
        self._recent: dict[str, collections.deque] = {}
        self._help: dict[str, str] = {}
        self.max_series, self.window = max_series, window

    def _key(self, store: dict, name: str, labels: dict[str, Any] | None) -> tuple:
        k = (name, tuple(sorted((labels or {}).items())))
        if k not in store and len(store) >= self.max_series:
            k = (name, (("_overflow", "1"),))
        return k

    def describe(self, name: str, text: str) -> None:
        self._help[name] = text

    def inc(self, name: str, value: float = 1.0, **labels: Any) -> None:
        with self._lock:
            k = self._key(self._counters, name, labels)
            self._counters[k] = self._counters.get(k, 0.0) + value

    def set(self, name: str, value: float, **labels: Any) -> None:
        with self._lock:
            self._gauges[self._key(self._gauges, name, labels)] = float(value)

    def observe(self, name: str, value: float, buckets: tuple = LATENCY_BUCKETS, **labels: Any) -> None:
        with self._lock:
            k = self._key(self._hist, name, labels)
            h = self._hist.get(k)
            if h is None:
                h = self._hist[k] = [[0] * (len(buckets) + 1), 0.0, 0, buckets]
            h[0][bisect.bisect_left(buckets, value)] += 1
            h[1] += value
            h[2] += 1
            self._recent.setdefault(name, collections.deque(maxlen=self.window)).append(value)

    def quantiles(self, name: str, qs=(0.5, 0.95, 0.99)) -> dict[str, float] | None:
        """Quantis exatos sobre a janela recente (últimas ``window`` observações de todas as séries do nome)."""
        with self._lock:
            d = sorted(self._recent.get(name, ()))
        if not d:
            return None
        return {f"p{int(q * 100)}": d[min(len(d) - 1, int(q * len(d)))] for q in qs} | {"n": len(d)}

    def value(self, name: str, **labels: Any) -> float:
        k = (name, tuple(sorted(labels.items())))
        with self._lock:
            return self._counters.get(k, self._gauges.get(k, 0.0))

    def total(self, name: str) -> float:
        with self._lock:
            return sum(v for (n, _), v in self._counters.items() if n == name)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            c = {f"{n}{dict(lb)}": v for (n, lb), v in self._counters.items()}
            g = {f"{n}{dict(lb)}": v for (n, lb), v in self._gauges.items()}
            names = {n for n, _ in self._hist}
        return {"counters": c, "gauges": g, "latency": {n: self.quantiles(n) for n in sorted(names)}}

    def prometheus(self) -> str:
        def lab(labels, extra=()):
            items = list(labels) + list(extra)
            if not items:
                return ""
            esc = (str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") for _, v in items)
            return "{" + ",".join(f'{k}="{v}"' for (k, _), v in zip(items, esc)) + "}"

        out, seen = [], set()

        def head(name, typ):
            if name not in seen:
                seen.add(name)
                if name in self._help:
                    out.append(f"# HELP {name} {self._help[name]}")
                out.append(f"# TYPE {name} {typ}")

        with self._lock:
            for (n, lb), v in sorted(self._counters.items()):
                head(n, "counter")
                out.append(f"{n}{lab(lb)} {v:g}")
            for (n, lb), v in sorted(self._gauges.items()):
                head(n, "gauge")
                out.append(f"{n}{lab(lb)} {v:g}")
            for (n, lb), (counts, s, cnt, buckets) in sorted(self._hist.items(), key=lambda kv: kv[0]):
                head(n, "histogram")
                acc = 0
                for b, c in zip(buckets, counts):
                    acc += c
                    out.append(f"{n}_bucket{lab(lb, [('le', f'{b:g}')])} {acc}")
                out.append(f"{n}_bucket{lab(lb, [('le', '+Inf')])} {cnt}")
                out.append(f"{n}_sum{lab(lb)} {s:g}")
                out.append(f"{n}_count{lab(lb)} {cnt}")
        return "\n".join(out) + "\n"


def process_gauges(m: Metrics) -> None:
    """Consumo do processo (RSS, CPU, threads) — atualizado na hora da exportação."""
    import os
    try:
        import resource
    except ImportError:  # Windows: sem ``resource``
        resource = None
    if resource is not None:
        ru = resource.getrusage(resource.RUSAGE_SELF)
        m.set("maestro_process_cpu_seconds", ru.ru_utime + ru.ru_stime)
    else:
        t = os.times()
        m.set("maestro_process_cpu_seconds", t.user + t.system)
    rss = None
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    rss = int(line.split()[1]) * 1024
    except OSError:
        if resource is not None:
            rss = ru.ru_maxrss * (1 if sys.platform == "darwin" else 1024)  # pico, onde não há /proc
    if rss is not None:
        m.set("maestro_process_rss_bytes", rss)
    m.set("maestro_process_threads", threading.active_count())
    m.set("maestro_process_pid", os.getpid())


def store_gauges(m: Metrics, store) -> None:
    """Tamanho e integridade da memória de experiência (``ExperienceStore``)."""
    for k, v in store.size().items():
        m.set("maestro_store_rows", v, table=k)


def queue_gauges(m: Metrics, queue) -> None:
    """Estado da fila durável (``WorkQueue``): profundidade, idade do mais antigo, workers."""
    st = queue.stats()
    for k in ("pending", "leased", "done", "dead"):
        m.set("maestro_queue_tasks", st[k], status=k)
    m.set("maestro_queue_oldest_pending_age_seconds", st["oldest_pending_age_s"] or 0.0)
    m.set("maestro_queue_expired_leases", st.get("expired_leases", 0))  # tarefas presas com worker morto/travado
    m.set("maestro_queue_uncertain_effects", st.get("uncertain_effects", 0))  # efeitos externos sem confirmação
    for w in st["workers"]:
        m.set("maestro_worker_idle_seconds", w["idle_s"], worker=w["name"])
        m.set("maestro_worker_processed", w["processed"], worker=w["name"])


REGISTRY = Metrics()


def peak_rss_mb() -> float:
    """Pico de RSS do processo em MB (Unix). NaN onde o sistema não informa (Windows sem ``resource``)."""
    try:
        import resource
    except ImportError:
        return float("nan")
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024 if sys.platform == "darwin" else 1024)
