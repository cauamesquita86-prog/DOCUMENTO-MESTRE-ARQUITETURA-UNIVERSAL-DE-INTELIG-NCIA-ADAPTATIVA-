"""Servidor HTTP da plataforma: ``python -m maestro platform``.

Mesmas defesas da vitrine (``maestro.server``): escuta local por padrão, teto e timeout de conexões,
limite de requisições, cabeçalhos de segurança, CSP sem scripts externos, erros genéricos com
``request_id``. Acrescenta autenticação (senha com scrypt, sessão em cookie HttpOnly/SameSite=Strict),
autorização por usuário em todas as rotas de dados e limites mais rígidos nas rotas de login.
"""

from __future__ import annotations

import http.server
import json
import logging
import os
import re
import secrets
import threading
from importlib import resources

from .. import __version__
from ..redact import redact
from ..server import SECURITY_HEADERS, _client_hash, host_allowed
from .orchestrator import MODES, NeedsConfirmation, PlatformError
from .router import STRATEGIES
from .services import Maestro
from .providers import PROVIDERS

log = logging.getLogger("maestro.platform")
MAX_BODY = 64 * 1024
MAX_CONNECTIONS = 64
RATE = {"auth": (10, 60.0), "api": (600, 60.0), "run": (30, 60.0)}  # a interface faz ~10 leituras por ação
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,}$")
STATIC = {"/": ("platform.html", "text/html; charset=utf-8"),
          "/static/platform.js": ("platform.js", "text/javascript; charset=utf-8"),
          "/static/i18n.js": ("i18n.js", "text/javascript; charset=utf-8"),
          "/demo": ("demo.html", "text/html; charset=utf-8"),
          "/static/demo.js": ("demo.js", "text/javascript; charset=utf-8"),
          "/static/app.css": ("app.css", "text/css; charset=utf-8")}
COOKIE = "maestro_auth"


class Limiter:
    MAX_KEYS = 20000

    def __init__(self):
        from collections import deque
        self._d, self._q, self._lock = {}, deque, threading.Lock()

    def allow(self, who: str, bucket: str) -> bool:
        import time
        limit, win = RATE[bucket]
        now = time.monotonic()
        with self._lock:
            if (who, bucket) not in self._d and len(self._d) >= self.MAX_KEYS:
                # antes: clear() de TUDO — quem gerasse 20 mil identidades (IPs) zerava os contadores e voltava a tentar
                # senhas. Agora só saem as janelas já vencidas; se ainda estiver cheio, identidades NOVAS esperam
                # (falha fechada: protege contra força bruta às custas de disponibilidade sob ataque)
                for k in [k for k, d in self._d.items() if not d or now - d[-1] > RATE[k[1]][1]]:
                    del self._d[k]
                if len(self._d) >= self.MAX_KEYS:
                    return False
            q = self._d.setdefault((who, bucket), self._q())
            while q and now - q[0] > win:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "maestro"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 15.0

    def setup(self):
        super().setup()
        self.rid = secrets.token_hex(6)

    def log_message(self, fmt, *args):
        log.info(redact(f"req={getattr(self, 'rid', '-')} cliente={_client_hash(self.client_address[0])} " + (fmt % args)))

    def send_error(self, code, message=None, explain=None):
        self.close_connection = True
        try:
            self._json(code, {"ok": False, "error": "requisição não suportada"})
        except Exception:
            pass

    # -- utilidades ---------------------------------------------------------------
    def _send(self, code: int, body: bytes, ctype: str, cookies: list[str] | None = None) -> None:
        self.send_response(code)
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        if self.server.secure_cookie:  # só atrás de HTTPS (o operador declarou com --secure-cookie): fixa o HTTPS
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Request-Id", getattr(self, "rid", "-"))
        if self.close_connection:
            self.send_header("Connection", "close")  # avisa o cliente que a conexão será encerrada
        for c in cookies or []:
            self.send_header("Set-Cookie", c)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code: int, obj: dict, cookies: list[str] | None = None) -> None:
        if obj.get("ok") is False:
            obj = {**obj, "request_id": getattr(self, "rid", "-")}
        self._send(code, json.dumps(obj, ensure_ascii=False, default=str).encode(), "application/json; charset=utf-8", cookies)

    def _cookie(self, value: str, max_age: int) -> str:
        return (f"{COOKIE}={value}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}"
                + ("; Secure" if self.server.secure_cookie else ""))

    def _token(self) -> str | None:
        for part in self.headers.get("Cookie", "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == COOKIE:
                return v[:100]
        return None

    def _user(self) -> int | None:
        return self.server.platform.store.session_user(self._token())

    def _trial_blocked(self, p, uid: int, method: str, path: str) -> bool:
        """Conta de demonstração: só rotas permitidas, dentro do tempo e do teto de operações."""
        g = p.trials.gate(uid, method, path)
        if g is None:
            return False
        self._json(*g)
        return True

    def _limited(self, bucket: str) -> bool:
        if not self.server.limiter.allow(_client_hash(self.client_address[0]), bucket):
            self._json(429, {"ok": False, "error": "muitas requisições; aguarde um minuto"})
            return True
        return False

    def _body(self) -> dict | None:
        if self.headers.get("X-Maestro-Request") != "1":
            self.close_connection = True
            self._json(403, {"ok": False, "error": "cabeçalho X-Maestro-Request ausente"})
            return None
        origin = self.headers.get("Origin")
        if origin and origin.split("://", 1)[-1] != self.headers.get("Host", ""):
            self.close_connection = True
            self._json(403, {"ok": False, "error": "origem não permitida"})
            return None
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            self.close_connection = True
            self._json(415, {"ok": False, "error": "use Content-Type: application/json"})
            return None
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = -1
        if not 0 <= n <= MAX_BODY:
            self.close_connection = True
            self._json(413, {"ok": False, "error": "corpo grande demais"})
            return None
        try:
            b = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(b, dict):
                raise ValueError
            return b
        except ValueError:
            self._json(400, {"ok": False, "error": "JSON inválido"})
            return None

    # -- rotas ----------------------------------------------------------------------
    def _host_ok(self) -> bool:
        if host_allowed(self.headers.get("Host"), self.server.server_address[1], self.server.allowed_hosts):
            return True
        self.close_connection = True  # corpo não lido não pode contaminar a próxima requisição na conexão
        self._json(403, {"ok": False, "error": "nome de host não permitido (proteção contra DNS rebinding); veja --allowed-host"})
        return False

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self._host_ok():
            return
        path = self.path.split("?", 1)[0]
        if path in STATIC:
            name, ctype = STATIC[path]
            pkg = "maestro.web"
            self._send(200, resources.files(pkg).joinpath(name).read_bytes(), ctype)
            return
        if not path.startswith("/api/") or self._limited("api"):
            if not path.startswith("/api/"):
                self._json(404, {"ok": False, "error": "não encontrado"})
            return
        p: Maestro = self.server.platform
        if path == "/api/health":
            try:  # vivo E com banco utilizável (o healthcheck do container não pode passar com o banco inacessível)
                p.store.q("SELECT 1")
            except Exception as exc:
                log.error("health: banco indisponível (%s)", type(exc).__name__)
                return self._json(503, {"ok": False, "error": "banco de dados indisponível", "version": __version__})
            return self._json(200, {"ok": True, "version": __version__})
        if path == "/api/meta":
            return self._json(200, {"ok": True, "version": __version__, "simulator": self.server.simulator is not None,
                                    "custom_base_url": p.allow_custom_base_url, "modes": MODES + ("auto", "plan"),
                                    "strategies": sorted(STRATEGIES),
                                    "providers": [{"id": s.id, "name": s.name, "docs": s.docs, "key_hint": s.key_hint}
                                                  for s in PROVIDERS.values()]})
        uid = self._user()
        if uid is None:
            return self._json(401, {"ok": False, "error": "faça login"})
        if self._trial_blocked(p, uid, "GET", path):
            return
        try:
            if path == "/api/trial/demo":
                return self._json(200, {"ok": True, "demo": p.trials.demo(uid)})
            if path == "/api/trials":
                return self._json(200, {"ok": True, "trials": p.trials.list(uid)})
            if path == "/api/me":
                return self._json(200, {"ok": True, "user": p.store.user(uid)})
            if path == "/api/credentials":
                return self._json(200, {"ok": True, "credentials": p.credentials(uid)})
            if path == "/api/models":
                return self._json(200, {"ok": True, "models": p.models(uid)})
            if path == "/api/runs":
                return self._json(200, {"ok": True, "runs": p.runs(uid)})
            m = re.fullmatch(r"/api/runs/(\d{1,12})", path)
            if m:
                return self._json(200, {"ok": True, "run": p.run_detail(uid, m.group(1))})
            if path == "/api/teams":
                return self._json(200, {"ok": True, "teams": p.teams(uid)})
            if path == "/api/usage":
                return self._json(200, {"ok": True, "usage": p.usage(uid)})
            if path == "/api/azure":
                return self._json(200, {"ok": True, "azure": p.azure_status(uid)})
            if path == "/api/mave":
                return self._json(200, {"ok": True, "mave": p.mave_state(uid)})
            if path == "/api/mave/overview":
                return self._json(200, {"ok": True, "overview": p.mave_overview(uid)})
            m = re.fullmatch(r"/api/mave/runs/(\d{1,12})", path)
            if m:
                return self._json(200, {"ok": True, "run": p.mave_run_detail(uid, m.group(1))})
            m = re.fullmatch(r"/api/mave/projects/(\d{1,12})/knowledge", path)
            if m:
                return self._json(200, {"ok": True, "knowledge": p.mave_knowledge(uid, m.group(1), include_invalid=True)})
            if path == "/api/ops":
                return self._json(200, {"ok": True, "ops": p.ops_status(uid)})
            if path == "/api/route":
                q = dict(x.split("=", 1) for x in (self.path.split("?", 1)[1] if "?" in self.path else "").split("&") if "=" in x)
                return self._json(200, {"ok": True, "routing": p._route_any(uid, {"strategy": q.get("strategy", "balanced"),
                                                                                   "tag": q.get("tag") or None,
                                                                                   "category": q.get("category") or None})})
            if path == "/api/discovery":
                return self._json(200, {"ok": True, "findings": p.discovery_findings(uid)})
            if path == "/api/projects":
                return self._json(200, {"ok": True, "projects": p.projects(uid)})
            m = re.fullmatch(r"/api/projects/(\d{1,12})/memories", path)
            if m:
                return self._json(200, {"ok": True, "memories": p.memories(uid, m.group(1))})
            if path == "/api/plans":
                return self._json(200, {"ok": True, "plans": p.plans(uid)})
            if path == "/api/workflows":
                return self._json(200, {"ok": True, "workflows": p.workflows(uid)})
            if path == "/api/workflow-runs":
                return self._json(200, {"ok": True, "runs": p.wf_runs(uid)})
            m = re.fullmatch(r"/api/workflow-runs/(\d{1,12})", path)
            if m:
                return self._json(200, {"ok": True, "run": p.wf_run(uid, m.group(1))})
            if path == "/api/jobs":
                return self._json(200, {"ok": True, "jobs": p.jobs(uid)})
            m = re.fullmatch(r"/api/jobs/([0-9a-f]{16})", path)
            if m:
                return self._json(200, {"ok": True, "job": p.job(uid, m.group(1)).view()})
            if path == "/api/autonomy":
                return self._json(200, {"ok": True, "autonomy": p.macs.overview(uid)})
            if path == "/api/autonomy/history":
                return self._json(200, {"ok": True, "history": p.macs.history(uid, 200),
                                        "integrity": p.macs.verify_audit(uid)})
            if path == "/api/autonomy/approvals":
                return self._json(200, {"ok": True, "approvals": p.macs.approvals(uid)})
            m = re.fullmatch(r"/api/autonomy/tasks/(\d{1,12})", path)
            if m:
                return self._json(200, {"ok": True, "task": p.macs.task(uid, m.group(1))})
            if path == "/api/account/export":
                return self._json(200, {"ok": True, "export": p.export_data(uid)})
        except PlatformError as exc:
            return self._json(404, {"ok": False, "error": str(exc)})
        self._json(404, {"ok": False, "error": "não encontrado"})

    def _autonomy(self, p, uid, path, body):
        return _autonomy_routes(self, p, uid, path, body)

    def do_POST(self):
        if not self._host_ok():
            return
        path = self.path.split("?", 1)[0]
        if not path.startswith("/api/"):
            return self._json(404, {"ok": False, "error": "não encontrado"})
        bucket = "auth" if path.startswith("/api/auth/") or path == "/api/trial/redeem" else ("run" if path == "/api/run" else "api")
        body = self._body()
        if body is None or self._limited(bucket):
            return
        p: Maestro = self.server.platform
        try:
            if path == "/api/auth/register":
                if not self.server.allow_signup:
                    return self._json(403, {"ok": False, "error": "cadastro desativado neste servidor"})
                email, pw = str(body.get("email", "")).strip().lower(), body.get("password")
                if not EMAIL_RE.match(email):
                    raise PlatformError("e-mail inválido")
                p._check_new_password(pw)
                uid = p.store.create_user(email, pw)
                p.store.audit(uid, "user.register")
                tok = p.store.new_session(uid)
                return self._json(200, {"ok": True, "user": p.store.user(uid)}, [self._cookie(tok, 7 * 86400)])
            if path == "/api/auth/login":
                email, pw = str(body.get("email", "")).strip().lower(), body.get("password")
                uid = p.login(email, pw, body.get("totp")) if isinstance(pw, str) and len(pw) <= 200 else None
                if uid is None:
                    return self._json(401, {"ok": False, "error": "e-mail ou senha incorretos"})
                p.store.audit(uid, "user.login")
                return self._json(200, {"ok": True, "user": p.store.user(uid)},
                                  [self._cookie(p.store.new_session(uid), 7 * 86400)])
            if path == "/api/auth/logout":
                tok = self._token()
                if tok:
                    p.store.end_session(tok)
                return self._json(200, {"ok": True}, [self._cookie("", 0)])
            if path == "/api/trial/redeem":  # convite de demonstração → conta descartável (sem login)
                uid, secs = p.trials.redeem(body.get("token"))
                return self._json(200, {"ok": True, "demo": p.trials.demo(uid)},
                                  [self._cookie(p.store.new_session(uid), int(secs) + 3600)])
            uid = self._user()
            if uid is None:
                return self._json(401, {"ok": False, "error": "faça login"})
            if self._trial_blocked(p, uid, "POST", path):
                return
            if path == "/api/trials":
                return self._json(200, {"ok": True, **p.trials.create(uid, body.get("organization"), body.get("minutes"),
                                                                      body.get("max_ops"), body.get("package"))})
            m = re.fullmatch(r"/api/trials/(\d{1,12})/revoke", path)
            if m:
                return self._json(200, {"ok": True, "trial": p.trials.revoke(uid, m.group(1))})
            if path == "/api/credentials":
                base, label, sim = None, body.get("label"), bool(body.get("use_simulator"))
                if sim:
                    if self.server.simulator is None or body.get("provider") not in PROVIDERS:
                        raise PlatformError("simulador desativado neste servidor ou provedor inválido")
                    base = self.server.simulator.base_url(str(body.get("provider")))
                    label = f"SIMULADOR {str(label or '')[:45]}".strip()  # rótulo forçado: nunca parece real
                elif body.get("base_url"):
                    base = str(body["base_url"])[:300]
                return self._json(200, {"ok": True, "credential": p.connect(uid, str(body.get("provider")), label,
                                                                              body.get("api_key"), base, trusted_base=sim,
                                                                              deployments=body.get("deployments"),
                                                                              verify=bool(body.get("verify")))})
            if path == "/api/discovery":
                return self._json(200, {"ok": True, "report": p.discovery_ingest(uid, body.get("records"),
                                                                                body.get("label", "plataforma"))})
            if path == "/api/mave/projects":
                return self._json(200, {"ok": True, "project": p.mave_save_project(uid, body)})
            if path == "/api/mave/secrets":
                return self._json(200, {"ok": True, "secret": p.mave_save_secret(uid, body.get("name"), body.get("value"),
                                                                                 body.get("project_id"))})
            if path == "/api/mave/runs":
                return self._json(200, {"ok": True, "run": p.mave_start(uid, body.get("project_id"), body.get("objective"))})
            m = re.fullmatch(r"/api/mave/runs/(\d{1,12})/fixes/(\d{1,4})/decide", path)
            if m:
                return self._json(200, {"ok": True, "result": p.mave_decide_fix(uid, m.group(1), m.group(2), body.get("decision"))})
            m = re.fullmatch(r"/api/mave/knowledge/(\d{1,12})/invalidate", path)
            if m:
                p.mave_invalidate_knowledge(uid, m.group(1))
                return self._json(200, {"ok": True})
            m = re.fullmatch(r"/api/mave/(projects|secrets|runs)/(\d{1,12})/(delete|cancel)", path)
            if m:
                kind, ident, act = m.groups()
                if kind == "projects" and act == "delete":
                    p.mave_delete_project(uid, ident)
                elif kind == "secrets" and act == "delete":
                    p.mave_delete_secret(uid, ident)
                elif kind == "runs" and act == "cancel":
                    p.mave_cancel(uid, ident)
                else:
                    raise PlatformError("operação inválida")
                return self._json(200, {"ok": True})
            if path == "/api/azure/login":
                return self._json(200, {"ok": True, "login": p.azure_device_start(uid)})
            if path == "/api/azure/poll":
                return self._json(200, {"ok": True, "result": p.azure_device_poll(uid)})
            if path == "/api/azure/discover":
                return self._json(200, {"ok": True, "resources": p.azure_discover(uid)})
            if path == "/api/azure/connect":
                return self._json(200, {"ok": True, "credential": p.azure_connect(uid, str(body.get("resource_id", ""))[:400],
                                                                                 str(body.get("provider", "")),
                                                                                 body.get("deployments"))})
            if path == "/api/azure/unlink":
                p.azure_unlink(uid)
                return self._json(200, {"ok": True})
            m = re.fullmatch(r"/api/credentials/(\d{1,12})/(test|delete)", path)
            if m:
                if m.group(2) == "test":
                    return self._json(200, {"ok": True, "credential": p.test(uid, int(m.group(1)))})
                p.disconnect(uid, int(m.group(1)))
                return self._json(200, {"ok": True})
            if path == "/api/prices":
                p.set_price(uid, body.get("provider"), body.get("model"), body.get("in_per_1m"), body.get("out_per_1m"))
                return self._json(200, {"ok": True})
            if path == "/api/budget":
                return self._json(200, {"ok": True, "budget": p.set_budget(uid, body.get("per_run"), body.get("daily"),
                                                                           body.get("monthly"),
                                                                           body.get("confirm_unknown_cost", True))})
            if path == "/api/run":
                return self._json(200, {"ok": True, "run": p.run(uid, body)})
            if path == "/api/jobs":  # mesma requisição de /api/run, em segundo plano, com streaming e cancelamento
                return self._json(200, {"ok": True, "job": p.submit_run(uid, body)})
            m = re.fullmatch(r"/api/jobs/([0-9a-f]{16})/cancel", path)
            if m:
                return self._json(200, {"ok": True, "job": p.cancel_job(uid, m.group(1))})
            if path == "/api/teams":
                return self._json(200, {"ok": True, "team": p.save_team(uid, body.get("name"), body.get("spec"),
                                                                        body.get("id"))})
            m = re.fullmatch(r"/api/teams/(\d{1,12})/delete", path)
            if m:
                p.delete_team(uid, m.group(1))
                return self._json(200, {"ok": True})
            m = re.fullmatch(r"/api/credentials/(\d{1,12})/rotate", path)
            if m:
                return self._json(200, {"ok": True, "credential": p.rotate_key(uid, int(m.group(1)), body.get("api_key"))})
            if path == "/api/model-prefs":
                p.set_model_prefs(uid, body.get("provider"), body.get("model"), body.get("tags", []), body.get("excluded"))
                return self._json(200, {"ok": True})
            if path == "/api/ratings":
                p.rate(uid, body.get("call_id"), body.get("score"))
                return self._json(200, {"ok": True})
            if path == "/api/plans":
                return self._json(200, {"ok": True, "proposal": p.propose_plan(uid, body)})
            m = re.fullmatch(r"/api/plans/(\d{1,12})/execute", path)
            if m:
                if body.get("background"):
                    return self._json(200, {"ok": True, "job": p.submit_plan(uid, m.group(1), body)})
                return self._json(200, {"ok": True, "run": p.execute_plan(uid, m.group(1), body)})
            if path == "/api/projects":
                return self._json(200, {"ok": True, "project": p.create_project(uid, body.get("name"), body.get("retention_days"))})
            m = re.fullmatch(r"/api/projects/(\d{1,12})/(delete|memories)", path)
            if m:
                if m.group(2) == "delete":
                    p.delete_project(uid, m.group(1))
                    return self._json(200, {"ok": True})
                return self._json(200, {"ok": True, "memory": p.add_memory(uid, m.group(1), body.get("text"))})
            m = re.fullmatch(r"/api/memories/(\d{1,12})/delete", path)
            if m:
                p.delete_memory(uid, m.group(1))
                return self._json(200, {"ok": True})
            if path == "/api/workflows":
                return self._json(200, {"ok": True, "workflow": p.save_workflow(uid, body.get("name"), body.get("spec"), body.get("id"))})
            m = re.fullmatch(r"/api/workflows/(\d{1,12})/(run|duplicate|delete)", path)
            if m:
                if m.group(2) == "run":
                    return self._json(200, {"ok": True, "run": p.start_workflow(uid, m.group(1), body.get("input"),
                                                                                {"confirm_unknown_cost": bool(body.get("confirm_unknown_cost")),
                                                                                 "auto": body.get("auto"),
                                                                                 "background": bool(body.get("background"))})})
                if m.group(2) == "duplicate":
                    return self._json(200, {"ok": True, "workflow": p.duplicate_workflow(uid, m.group(1))})
                p.delete_workflow(uid, m.group(1))
                return self._json(200, {"ok": True})
            m = re.fullmatch(r"/api/workflow-runs/(\d{1,12})/resume", path)
            if m:
                return self._json(200, {"ok": True, "run": p.resume_workflow(uid, m.group(1), bool(body.get("background")))})
            m = re.fullmatch(r"/api/workflow-runs/(\d{1,12})/(approve|reject|cancel)", path)
            if m:
                return self._json(200, {"ok": True, "run": p.decide_workflow(uid, m.group(1), m.group(2))})
            if path == "/api/account/password":
                p.change_password(uid, body.get("current"), body.get("new"))
                return self._json(200, {"ok": True}, [self._cookie("", 0)])
            if path == "/api/account/totp/begin":
                return self._json(200, {"ok": True, "totp": p.totp_begin(uid)})
            if path == "/api/account/totp/enable":
                p.totp_enable(uid, str(body.get("code", "")))
                return self._json(200, {"ok": True})
            if path == "/api/account/totp/disable":
                p.totp_disable(uid, body.get("password"), str(body.get("code", "")))
                return self._json(200, {"ok": True})
            if path == "/api/account/logout-all":
                p.store.end_all_sessions(uid)
                return self._json(200, {"ok": True}, [self._cookie("", 0)])
            if path.startswith("/api/autonomy/"):
                return self._autonomy(p, uid, path, body)
            if path == "/api/account/delete":
                p.delete_account(uid, body.get("password"))
                return self._json(200, {"ok": True}, [self._cookie("", 0)])
            return self._json(404, {"ok": False, "error": "não encontrado"})
        except NeedsConfirmation as exc:
            return self._json(409, {"ok": False, "error": str(exc), "needs_confirmation": True, "detail": exc.detail})
        except (PlatformError, ValueError) as exc:
            return self._json(400, {"ok": False, "error": str(exc)})
        except Exception:
            log.exception("erro interno req=%s", self.rid)
            return self._json(500, {"ok": False, "error": "erro interno"})


def _autonomy_routes(h, p: Maestro, uid: int, path: str, body: dict):
    """Centro de Autonomia (MACS). Toda rota aqui é ação do PROPRIETÁRIO autenticado (cookie de sessão)."""
    mx = p.macs
    if path == "/api/autonomy/profile":
        return h._json(200, {"ok": True, "profile": mx.set_profile(uid, body.get("profile"))})
    if path == "/api/autonomy/command":
        return h._json(200, {"ok": True, **mx.command(uid, body.get("text"))})
    if path == "/api/autonomy/preferences":
        return h._json(200, {"ok": True, "profile": mx.set_preference(uid, str(body.get("key", ""))[:40],
                                                                       str(body.get("value", ""))[:300], body.get("ttl_s"))})
    if path == "/api/autonomy/halt":
        return h._json(200, {"ok": True, **mx.halt(uid, str(body.get("reason") or "botão de emergência")[:300])})
    if path == "/api/autonomy/resume":
        return h._json(200, {"ok": True, **mx.resume(uid, body.get("password"))})
    if path == "/api/autonomy/tasks":
        return h._json(200, {"ok": True, "task": mx.create_task(uid, body.get("objective"), body.get("project_id"),
                                                                 body.get("mave_project_id"))})
    m = re.fullmatch(r"/api/autonomy/proposals/([0-9a-f]{20})/confirm", path)
    if m:
        return h._json(200, {"ok": True, "profile": mx.confirm_proposal(uid, m.group(1))})
    m = re.fullmatch(r"/api/autonomy/approvals/([0-9a-f]{24})/(approve|deny|revoke)", path)
    if m:
        a = (mx.revoke_approval(uid, m.group(1)) if m.group(2) == "revoke"
             else mx.decide_approval(uid, m.group(1), m.group(2) == "approve"))
        return h._json(200, {"ok": True, "approval": a})
    m = re.fullmatch(r"/api/autonomy/tasks/(\d{1,12})/(run|cancel)", path)
    if m:
        if m.group(2) == "cancel":
            return h._json(200, {"ok": True, "task": mx.cancel_task(uid, m.group(1))})
        mx.task(uid, m.group(1))  # 404 antes de enfileirar
        return h._json(200, {"ok": True, "job": p.submit(uid, "autonomia", lambda job: mx.run_task(uid, m.group(1)))})
    return h._json(404, {"ok": False, "error": "não encontrado"})


class PlatformServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128

    def server_bind(self):
        # No Windows, SO_REUSEADDR deixa OUTRO processo usar a mesma porta (a 2ª cópia "funcionava" e podia receber o
        # tráfego da 1ª). Lá usamos SO_EXCLUSIVEADDRUSE; em Unix o comportamento padrão já recusa porta ocupada.
        import socket
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, addr, platform: Maestro, simulator=None, allow_signup: bool = True, secure_cookie: bool = False,
                 allowed_hosts: tuple[str, ...] = ()):
        super().__init__(addr, Handler)
        self.allowed_hosts = tuple(allowed_hosts) + ((addr[0],) if addr[0] not in ("0.0.0.0", "::", "") else ())
        self.platform, self.simulator, self.allow_signup, self.secure_cookie = platform, simulator, allow_signup, secure_cookie
        self.limiter = Limiter()
        self.slots = threading.BoundedSemaphore(MAX_CONNECTIONS)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


from .cli import add_arguments  # noqa: E402,F401  (reexportado)


def main(a) -> int:
    os.makedirs(a.data, mode=0o700, exist_ok=True)
    sim = None
    if a.simulator:
        from .simulator import Simulator
        sim = Simulator()
    try:
        plat = Maestro(a.data, allow_custom_base_url=a.allow_custom_base_url)
    except Exception as exc:  # chave mestra ausente/inválida, banco corrompido, permissão
        print(f"Não foi possível abrir os dados em {a.data}: {exc}")
        return 1
    try:
        srv = PlatformServer((a.host, a.port), plat, sim, allow_signup=not a.no_signup, secure_cookie=a.secure_cookie,
                             allowed_hosts=tuple(a.allowed_host))
    except OSError as exc:
        print(f"Não foi possível usar a porta {a.port} ({exc.strerror}). Outro programa (ou outro MAESTRO) já está nela: "
              f"feche-o ou use --port com outro número, ex.: --port {a.port + 1}")
        return 1
    print(f"MAESTRO Platform {__version__} em http://{a.host}:{srv.server_address[1]}/  dados: {a.data}", flush=True)
    if getattr(a, "open", False):
        import webbrowser
        threading.Timer(0.8, lambda: webbrowser.open(f"http://127.0.0.1:{srv.server_address[1]}/")).start()
    if a.host not in ("127.0.0.1", "localhost", "::1"):
        print("ATENÇÃO: acessível pela rede. Use HTTPS na frente (proxy) e --secure-cookie; considere --no-signup.", flush=True)
    if sim:
        print("SIMULADOR LOCAL ativo: conexões marcadas 'simulador' NÃO falam com provedores reais.", flush=True)
    print("Para encerrar: Ctrl+C nesta janela. Contas, chaves cifradas e histórico continuam salvos para a próxima vez.", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        print("MAESTRO encerrado.", flush=True)
    return 0
