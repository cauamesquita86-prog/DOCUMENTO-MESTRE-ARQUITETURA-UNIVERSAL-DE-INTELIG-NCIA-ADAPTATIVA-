"""Servidor da vitrine interativa: ``python -m maestro serve``.

Somente biblioteca padrão (``http.server``). Serve a interface em
``maestro/web`` e uma API JSON que executa o código real do Maestro.

Modelo de segurança (detalhado em PUBLIC_DEMO.md):

* escuta em ``127.0.0.1`` por padrão; expor em rede exige ``--host`` explícito;
* nenhum comando, código ou arquivo do visitante é executado: apenas os 7
  cenários predefinidos e tarefas de 6 categorias com entrada validada e limitada;
* corpo de requisição ≤ 2 KiB, somente ``application/json``; POST exige o
  cabeçalho ``X-Maestro-Request: 1`` e, se houver ``Origin``, que coincida com o host
  (barreira contra CSRF); não há cabeçalhos CORS, logo outras origens não leem respostas;
* limitação de requisições por cliente (balde de fichas) e no máximo
  ``MAX_PARALLEL_SCENARIOS`` cenários com processos ao mesmo tempo (503 se ocupado);
* cada visitante tem sessão própria (cookie aleatório HttpOnly, SameSite=Strict),
  com núcleo, roteador, memória e histórico próprios; nenhuma rota lê a sessão de outro;
* respostas de erro genéricas (sem caminhos, pilhas ou variáveis de ambiente);
  registro de auditoria passa por ``maestro.redact``;
* CSP ``default-src 'self'`` e demais cabeçalhos de proteção em todas as respostas.
"""

from __future__ import annotations

import argparse
import hashlib
import http.server
import json
import logging
import secrets
import threading
import time
from collections import OrderedDict, deque
from importlib import resources
from typing import Any

from . import __version__, showcase
from .benchmark import default_roster
from .coordinator import Coordinator
from .demo import USER_CATEGORIES, parse_user_payload
from .memory import ExperienceStore
from .observability import REGISTRY, process_gauges
from .redact import redact
from .routing import AdaptiveRouter
from .specialists import InvalidInput, ToolSpecialist
from .types import Task

log = logging.getLogger("maestro.server")

MAX_BODY = 2048
MAX_SESSIONS = 200
SESSION_TTL = 30 * 60
MAX_HISTORY = 50
MAX_PARALLEL_SCENARIOS = 2
MAX_SESSIONS_PER_CLIENT = 20  # por IP; folga para redes com NAT (escritórios, celulares); 200 no total
MAX_CONNECTIONS = 64
CONNECTION_TIMEOUT = 10.0  # s sem receber dados: conexão ociosa é fechada (contra slowloris)
CORE_HISTORY = 500
SESSION_MAX_EPISODES = 2000
RATE = {"api": (60, 60.0), "scenario": (8, 60.0)}  # (requisições, janela em s) por cliente
STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/static/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/static/app.css": ("app.css", "text/css; charset=utf-8")}
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; "
                               "form-action 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
    "Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()", "Cache-Control": "no-store",
}
NATURE = {
    "core": "REAL — Coordinator, roteadores, circuit breaker, memória SQLite com cadeia de hash e isolamento por processo",
    "scenario_specialists": "DETERMINÍSTICOS — solucionador exato e variantes que falham de propósito (maestro.faults)",
    "task_specialists": "SIMULADOS — 4 especialistas do benchmark (acertam com probabilidade fixa) + 1 ferramenta exata real",
    "llm": "NÃO HÁ — nenhuma integração com modelo de linguagem é usada nesta demonstração",
}


class RateLimiter:
    MAX_KEYS = 10000

    def __init__(self) -> None:
        self._hits: dict[tuple[str, str], deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, client: str, bucket: str, now: float | None = None) -> bool:
        limit, window = RATE[bucket]
        now = time.monotonic() if now is None else now
        with self._lock:
            if (client, bucket) not in self._hits and len(self._hits) >= self.MAX_KEYS:
                # contenção de memória SEM zerar contadores ativos (antes: clear() permitia "lavar" os limites
                # gerando muitas identidades); sai só o que venceu, e identidades novas esperam se ainda cheio
                for k in [k for k, d in self._hits.items() if not d or now - d[-1] > RATE[k[1]][1]]:
                    del self._hits[k]
                if len(self._hits) >= self.MAX_KEYS:
                    return False
            q = self._hits.setdefault((client, bucket), deque())
            while q and now - q[0] > window:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True


class Session:
    def __init__(self, owner: str = "") -> None:
        self.owner = owner
        self.created = self.seen = time.monotonic()
        # limitada: uma sessão longa não cresce a RAM sem fim (episódios antigos viram agregados)
        self.memory = ExperienceStore(":memory:", namespace="visitante", max_episodes=SESSION_MAX_EPISODES,
                                      max_events=SESSION_MAX_EPISODES)
        self.router = AdaptiveRouter(seed=secrets.randbelow(10**6))
        self.specialists = default_roster(secrets.randbelow(10**6)) + [ToolSpecialist("ferramenta_exata")]
        self.core = Coordinator(self.specialists, self.router, memory=self.memory, max_attempts=2,
                                max_history=CORE_HISTORY, metrics=REGISTRY)
        self.history: deque[dict[str, Any]] = deque(maxlen=MAX_HISTORY)
        self.lock = threading.Lock()

    def close(self) -> None:
        with self.lock:  # não fecha a memória no meio de uma tarefa em andamento
            self.memory.close()

    @staticmethod
    def preview_catalog() -> list[dict[str, Any]]:
        specs = default_roster(0) + [ToolSpecialist("ferramenta_exata")]
        return [s.describe() | {"circuit": None, "observed_cost": None} for s in specs]


class Sessions:
    def __init__(self) -> None:
        self._s: OrderedDict[str, Session] = OrderedDict()
        self._lock = threading.Lock()

    def find(self, sid: str | None) -> Session | None:
        """Sessão existente ou None. Leituras nunca criam sessão (evita inundação por GET sem cookie)."""
        now = time.monotonic()
        with self._lock:
            self._expire(now)
            s = self._s.get(sid) if sid else None
            if s is not None:
                s.seen = now
                self._s.move_to_end(sid)
            return s

    def get(self, sid: str | None, owner: str = "") -> tuple[str, Session, bool]:
        now = time.monotonic()
        with self._lock:
            self._expire(now)
            if sid and sid in self._s:
                s = self._s[sid]
                s.seen = now
                self._s.move_to_end(sid)
                return sid, s, False
            mine = [k for k, v in self._s.items() if v.owner == owner]
            while len(mine) >= MAX_SESSIONS_PER_CLIENT:  # um cliente não despeja as sessões dos outros
                self._s.pop(mine.pop(0)).close()
            while len(self._s) >= MAX_SESSIONS:
                self._s.popitem(last=False)[1].close()
            sid = secrets.token_urlsafe(32)
            self._s[sid] = Session(owner)
            return sid, self._s[sid], True

    def _expire(self, now: float) -> None:
        for k in [k for k, s in self._s.items() if now - s.seen > SESSION_TTL]:
            self._s.pop(k).close()

    def __len__(self) -> int:
        return len(self._s)


LOOPBACK_NAMES = ("127.0.0.1", "localhost", "[::1]", "::1")


def host_allowed(host_header: str | None, port: int, extra: tuple[str, ...] = ()) -> bool:
    """Defesa contra DNS rebinding: um site malicioso pode fazer seu domínio resolver para 127.0.0.1 e falar com o
    servidor local pelo navegador da vítima. Nesse caso o cabeçalho Host traz o domínio do atacante, que é recusado.
    Aceita somente nomes de loopback (ou os configurados explicitamente) com a porta do servidor."""
    if not host_header:
        return False
    h = host_header.strip().lower()
    if h.startswith("["):
        name, _, rest = h.partition("]")
        name, port_s = name + "]", rest.lstrip(":")
    else:
        name, _, port_s = h.rpartition(":") if h.count(":") == 1 else (h, "", "")
        if not name:
            name, port_s = h, ""
    if port_s and port_s != str(port):
        return False
    return name in LOOPBACK_NAMES or name in {e.lower() for e in extra}


def _client_hash(ip: str) -> str:
    return hashlib.sha256(("maestro|" + ip).encode()).hexdigest()[:10]


def info() -> dict[str, Any]:
    return {"ok": True, "version": __version__, "nature": NATURE,
            "scenarios": [{"name": k, "label": v[0]} for k, v in showcase.SCENARIOS.items()],
            "categories": [{"name": k, "label": v} for k, v in USER_CATEGORIES.items()],
            "limits": {"max_body_bytes": MAX_BODY, "rate": {k: {"requests": v[0], "window_s": v[1]} for k, v in RATE.items()},
                       "parallel_scenarios": MAX_PARALLEL_SCENARIOS, "session_ttl_s": SESSION_TTL}}


def run_task(sess: Session, body: dict[str, Any]) -> dict[str, Any]:
    category, text = body.get("category"), body.get("payload")
    if not isinstance(category, str) or not isinstance(text, str):
        raise InvalidInput("informe 'category' e 'payload' como texto")
    payload = parse_user_payload(category, text)
    try:
        expected = ToolSpecialist().solve(Task("ref", category, payload)).value
    except Exception:
        raise InvalidInput("entrada não pôde ser resolvida pelo solucionador de referência") from None
    with sess.lock:
        n = len(sess.history) + 1
        task = Task(f"v{n}-{secrets.token_hex(3)}", category, payload, expected)
        explain = sess.router.explain(category, sess.core.candidates(task))
        o = sess.core.run(task)
        decisions = [{"attempt": d.attempt, "chosen": d.chosen, "scores": {k: round(v, 4) for k, v in d.scores.items()}}
                     for d in sess.core.decisions if d.task_id == task.id]
        rec = {"task_id": task.id, "category": category, "payload": payload, "expected": expected, "value": o.value,
               "specialist": o.specialist, "success": o.success, "attempts": o.attempts, "cost": round(o.cost, 4),
               "latency_s": round(o.latency, 4), "error_kind": o.error_kind, "decisions": decisions,
               "explain": [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in explain],
               "simulated_latency": True}
        sess.history.append(rec)
    return {"ok": True, **rec,
            "notice": "Especialistas simulados erram de propósito com probabilidade fixa; latência e custo são "
                      "nominais (simulados). A resposta esperada vem de um solucionador exato real."}


def empty_metrics() -> dict[str, Any]:
    return {"ok": True, "counters": {"runs": 0, "attempts": 0, "successes": 0, "technical_failures": 0, "budget_refusals": 0},
            "specialists": Session.preview_catalog(), "memory": {"episodes": 0, "integrity": None, "stats": []},
            "events": [], "history": [], "session": False}


def session_metrics(sess: Session) -> dict[str, Any]:
    with sess.lock:
        hist = list(sess.history)
        return {"ok": True, "counters": dict(sess.core.counters), "specialists": sess.core.catalog(),
                "memory": {"episodes": len(sess.memory.episodes()), "integrity": sess.memory.check_integrity(),
                           "stats": sess.memory.stats()},
                "events": [{"type": e.get("type"), "specialist": e.get("specialist")} for e in sess.core.events],
                "history": hist[::-1]}


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "maestro"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = CONNECTION_TIMEOUT

    def setup(self) -> None:
        super().setup()
        self.request_id = secrets.token_hex(6)

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        """Erros do próprio http.server (método não suportado, linha inválida) também em JSON e com cabeçalhos."""
        self.close_connection = True
        try:
            self._json(code, {"ok": False, "error": "requisição não suportada" if code in (400, 405, 501) else "erro"})
        except Exception:
            pass

    # -- infraestrutura -------------------------------------------------------
    def log_message(self, fmt: str, *args: Any) -> None:  # auditoria sem IP em claro
        log.info(redact(f"req={getattr(self, 'request_id', '-')} cliente={_client_hash(self._ip())} " + (fmt % args)))

    def _ip(self) -> str:
        if self.server.trust_proxy:  # type: ignore[attr-defined]
            fwd = self.headers.get("X-Forwarded-For", "")
            if fwd:
                return fwd.split(",")[0].strip()[:64]
        return self.client_address[0]

    def _send(self, code: int, body: bytes, ctype: str, cookie: str | None = None) -> None:
        self.send_response(code)
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Request-Id", getattr(self, "request_id", "-"))
        if self.close_connection:
            self.send_header("Connection", "close")  # avisa o cliente que a conexão será encerrada
        if cookie:
            self.send_header("Set-Cookie", f"maestro_sid={cookie}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_TTL}"
                             + ("; Secure" if self.server.secure_cookie else ""))  # type: ignore[attr-defined]
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code: int, obj: dict[str, Any], cookie: str | None = None) -> None:
        if obj.get("ok") is False:
            obj = {**obj, "request_id": getattr(self, "request_id", "-")}  # para relatar o problema sem expor detalhes
        self._send(code, json.dumps(obj, ensure_ascii=False, default=str).encode(), "application/json; charset=utf-8", cookie)

    def _sid(self) -> str | None:
        for part in self.headers.get("Cookie", "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "maestro_sid":
                return v[:64]
        return None

    def _session(self) -> tuple[str, Session, str | None]:
        sid, sess, new = self.server.sessions.get(self._sid(), _client_hash(self._ip()))  # type: ignore[attr-defined]
        return sid, sess, (sid if new else None)

    def _limited(self, bucket: str) -> bool:
        if not self.server.limiter.allow(self._ip(), bucket):  # type: ignore[attr-defined]
            self._json(429, {"ok": False, "error": "muitas requisições; aguarde um minuto"})
            return True
        return False

    # -- rotas ------------------------------------------------------------------
    def _host_ok(self) -> bool:
        if host_allowed(self.headers.get("Host"), self.server.server_address[1],  # type: ignore[attr-defined]
                        getattr(self.server, "allowed_hosts", ())):
            return True
        self.close_connection = True  # corpo não lido não pode contaminar a próxima requisição na conexão
        self._json(403, {"ok": False, "error": "nome de host não permitido (proteção contra DNS rebinding); veja --allowed-host"})
        return False

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        if not self._host_ok():
            return
        path = self.path.split("?", 1)[0]
        if path in STATIC:
            name, ctype = STATIC[path]
            self._send(200, resources.files("maestro.web").joinpath(name).read_bytes(), ctype)
            return
        if path == "/metrics":
            # exportação Prometheus (agregada, sem dados de sessão nem conteúdo). Antes ficava DEPOIS do filtro
            # "/api/" e nunca era alcançada (sempre 404) — agora tem teste HTTP real.
            if self._limited("api"):
                return
            process_gauges(REGISTRY)
            REGISTRY.set("maestro_sessions", len(self.server.sessions))  # type: ignore[attr-defined]
            REGISTRY.set("maestro_rejected_connections", self.server.rejected_connections)  # type: ignore[attr-defined]
            self._send(200, REGISTRY.prometheus().encode(), "text/plain; version=0.0.4; charset=utf-8", None)
            return
        if not path.startswith("/api/"):
            self._json(404, {"ok": False, "error": "não encontrado"})
            return
        if self._limited("api"):
            return
        if path in ("/api/health", "/api/live"):  # liveness: o processo responde
            self._json(200, {"ok": True, "version": __version__})
        elif path == "/api/ready":  # readiness: há capacidade para aceitar trabalho agora
            ready, why = self.server.readiness()  # type: ignore[attr-defined]
            self._json(200 if ready else 503, {"ok": ready, "reason": why})
        elif path == "/api/info":
            self._json(200, info())
        elif path == "/api/metrics":
            sess = self.server.sessions.find(self._sid())  # type: ignore[attr-defined]
            self._json(200, empty_metrics() if sess is None else session_metrics(sess))
        else:
            self._json(404, {"ok": False, "error": "não encontrado"})

    def do_POST(self) -> None:
        if not self._host_ok():
            return
        path = self.path.split("?", 1)[0]
        if path not in ("/api/scenario", "/api/task", "/api/reset"):
            self._json(404, {"ok": False, "error": "não encontrado"})
            return
        if self.headers.get("X-Maestro-Request") != "1":
            self.close_connection = True
            self._json(403, {"ok": False, "error": "cabeçalho X-Maestro-Request ausente"})
            return
        origin = self.headers.get("Origin")
        if origin and origin.split("://", 1)[-1] != self.headers.get("Host", ""):
            self.close_connection = True
            self._json(403, {"ok": False, "error": "origem não permitida"})
            return
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            self.close_connection = True
            self._json(415, {"ok": False, "error": "use Content-Type: application/json"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if not 0 <= length <= MAX_BODY:
            self.close_connection = True
            self._json(413, {"ok": False, "error": f"corpo deve ter até {MAX_BODY} bytes"})
            return
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            self._json(400, {"ok": False, "error": "JSON inválido"})
            return
        if self._limited("scenario" if path == "/api/scenario" else "api"):
            return
        _, sess, cookie = self._session()
        try:
            if path == "/api/task":
                self._json(200, run_task(sess, body), cookie)
            elif path == "/api/reset":
                sess.history.clear()
                self._json(200, {"ok": True}, cookie)
            else:
                name = body.get("name")
                if name not in showcase.SCENARIOS:
                    self._json(400, {"ok": False, "error": "cenário desconhecido"}, cookie)
                    return
                sem = self.server.scenario_slots  # type: ignore[attr-defined]
                if not sem.acquire(blocking=False):
                    self._json(503, {"ok": False, "error": "servidor ocupado com outros cenários; tente em instantes"}, cookie)
                    return
                try:
                    res = showcase.run(name)
                finally:
                    sem.release()
                with sess.lock:
                    sess.history.append({"scenario": name, "elapsed_ms": res.get("elapsed_ms"), "ok": res.get("ok")})
                self._json(200, res, cookie)
        except InvalidInput as exc:
            self._json(400, {"ok": False, "error": str(exc)}, cookie)
        except Exception:
            log.exception("erro interno req=%s", self.request_id)
            self._json(500, {"ok": False, "error": "erro interno"}, cookie)


class MaestroServer(http.server.ThreadingHTTPServer):
    """Servidor com teto de conexões simultâneas: acima de ``MAX_CONNECTIONS`` a conexão é fechada na hora,
    em vez de criar mais uma thread (antes: 300 conexões ociosas = 300 threads presas para sempre)."""

    daemon_threads = True
    request_queue_size = 128  # fila de conexões pendentes (o padrão 5 causa esperas de 1 s sob rajadas)

    def server_bind(self):  # Windows: porta exclusiva (SO_REUSEADDR lá permite duas cópias na mesma porta)
        import socket
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, addr: tuple[str, int], trust_proxy: bool = False, secure_cookie: bool = False,
                 allowed_hosts: tuple[str, ...] = ()):
        super().__init__(addr, Handler)
        self.allowed_hosts = tuple(allowed_hosts) + ((addr[0],) if addr[0] not in ("0.0.0.0", "::", "") else ())
        self.sessions = Sessions()
        self.limiter = RateLimiter()
        self.scenario_slots = threading.BoundedSemaphore(MAX_PARALLEL_SCENARIOS)
        self.trust_proxy = trust_proxy
        self.secure_cookie = secure_cookie
        self.conn_slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        self.rejected_connections = 0

    def readiness(self) -> tuple[bool, str]:
        """Pronto = há vaga de conexão e de cenário. Não revela contagens nem dados de sessão."""
        if self.conn_slots._value <= 0:  # type: ignore[attr-defined]
            return False, "conexões no limite"
        if self.scenario_slots._value <= 0:  # type: ignore[attr-defined]
            return False, "cenários no limite"
        return True, "ok"

    def process_request(self, request, client_address):
        if not self.conn_slots.acquire(blocking=False):
            self.rejected_connections += 1
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.conn_slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.conn_slots.release()


def serve(host: str = "127.0.0.1", port: int = 8000, trust_proxy: bool = False, secure_cookie: bool = False,
          allowed_hosts: tuple[str, ...] = ()) -> int:
    try:
        srv = MaestroServer((host, port), trust_proxy=trust_proxy, secure_cookie=secure_cookie, allowed_hosts=allowed_hosts)
    except OSError as exc:
        print(f"Não foi possível usar a porta {port} ({exc.strerror}). Feche o programa que a usa ou use --port {port + 1}.")
        return 1
    print(f"Maestro {__version__} — vitrine em http://{host}:{srv.server_address[1]}/  (Ctrl+C para encerrar)")
    if host not in ("127.0.0.1", "localhost", "::1"):
        print("ATENÇÃO: acessível pela rede. Leia PUBLIC_DEMO.md (proxy HTTPS, limites de CPU/memória do contêiner).")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--trust-proxy", action="store_true", help="usar X-Forwarded-For (somente atrás de proxy confiável)")
    p.add_argument("--secure-cookie", action="store_true", help="marcar o cookie como Secure (atrás de HTTPS)")
    p.add_argument("--allowed-host", action="append", default=[], help="nome de host aceito além de localhost (repita)")
