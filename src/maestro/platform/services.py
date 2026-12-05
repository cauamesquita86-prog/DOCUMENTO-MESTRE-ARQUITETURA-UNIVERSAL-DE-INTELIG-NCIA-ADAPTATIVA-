"""Serviços completos (v0.7): roteamento automático, decomposição, workflows, memória, conta e segurança.

``Maestro`` estende ``Platform`` (orquestração básica) sem alterar seus contratos. Outros produtos podem
usar esta classe diretamente, sem a camada HTTP::

    from maestro.platform.services import Maestro
    m = Maestro("/caminho/dados")
    uid = m.store.create_user("eu@exemplo.com", "senha-longa-123")
    m.connect(uid, "openai", "minha conta", os.environ["OPENAI_API_KEY"])
    m.run(uid, {"mode": "auto", "prompt": "...", "auto": {"strategy": "balanced", "n": 2, "then": "consolidate"}})
"""

from __future__ import annotations

import shutil
import json
import time
from pathlib import Path
from typing import Any

from . import memory as mem
from . import adaptive, fence, planner, router, totp, workflows
from .orchestrator import LABEL_RE, NeedsConfirmation, Platform, PlatformError, untrusted
from .store import check_password
from .vault import VaultError

MAX_PROJECTS = 50
MAX_WORKFLOWS = 50
MAX_JOBS_PER_USER = 3
MAX_JOBS_TOTAL = 16
KEEP_FINISHED_JOBS = 200


class Job:
    """Execução em segundo plano: texto parcial por chamada (streaming), cancelamento e resultado final.
    Vive em memória do processo; o resultado e o histórico ficam persistidos no banco como em qualquer execução."""

    def __init__(self, user_id: int, kind: str):
        import secrets
        import threading
        self.id = secrets.token_hex(8)
        self.user_id, self.kind = user_id, kind
        self.cancel = threading.Event()
        self.status = "na fila"
        self.streams: list[dict[str, Any]] = []
        self.result: Any = None
        self.error: str | None = None
        self.error_detail: dict[str, Any] | None = None  # ex.: modelos sem preço (a interface oferece "executar mesmo assim")
        self.created, self.finished = time.time(), None
        self.run_ids: list[int] = []
        self._lock = threading.Lock()

    def open_stream(self, label: str, step: str) -> int:
        with self._lock:
            self.streams.append({"label": label, "step": step, "text": ""})
            return len(self.streams) - 1

    def delta(self, k: int, text: str) -> None:
        with self._lock:
            if len(self.streams[k]["text"]) < 200_000:
                self.streams[k]["text"] += text

    def view(self) -> dict[str, Any]:
        with self._lock:
            return {"id": self.id, "kind": self.kind, "status": self.status, "streams": [dict(x) for x in self.streams],
                    "result": self.result, "error": self.error, "error_detail": self.error_detail, "created": self.created, "finished": self.finished,
                    "cancel_requested": self.cancel.is_set()}


class Maestro(Platform):
    def __init__(self, data_dir: str, allow_custom_base_url: bool = False):
        import threading
        super().__init__(data_dir, allow_custom_base_url)
        self._jobs: dict[str, Job] = {}
        self._jobs_lock = threading.Lock()
        self.store.x("UPDATE mave_runs SET status='interrompida (processo encerrado)' WHERE status IN ('na fila','executando')")
        # execuções de workflow que estavam em andamento quando o processo parou: marcadas para retomada explícita
        self.store.x("UPDATE wf_runs SET status='interrompida' WHERE status='executando'")
        from .macs import Macs
        from .trials import Trials
        self.trials = Trials(self)  # demonstrações gratuitas com tempo limitado
        self.macs = Macs(self)  # controle de autonomia: perfis, permissões, aprovações, kill switch, tarefas

    def _macs_guard(self, user_id: int) -> None:
        from .macs import MacsError
        try:
            self.macs.guard(user_id)
        except MacsError as exc:
            raise PlatformError(str(exc)) from None

    # -- execução em segundo plano -------------------------------------------------------------------
    def submit(self, user_id: int, kind: str, fn) -> dict:
        import threading
        with self._jobs_lock:
            running = [j for j in self._jobs.values() if j.status in ("na fila", "executando")]
            if sum(1 for j in running if j.user_id == user_id) >= MAX_JOBS_PER_USER:
                raise PlatformError(f"já há {MAX_JOBS_PER_USER} execuções suas em andamento; aguarde ou cancele uma")
            if len(running) >= MAX_JOBS_TOTAL:
                raise PlatformError("servidor ocupado; tente em instantes")
            job = Job(user_id, kind)
            self._jobs[job.id] = job
            done = sorted((j for j in self._jobs.values() if j.finished), key=lambda j: j.finished)
            for old in done[: max(0, len(done) - KEEP_FINISHED_JOBS)]:
                self._jobs.pop(old.id, None)

        def work():
            job.status = "executando"
            try:
                job.result = fn(job)
                job.status = "cancelada" if job.cancel.is_set() else "concluída"
            except PlatformError as exc:
                job.status, job.error = ("cancelada", str(exc)) if job.cancel.is_set() else ("falhou", str(exc))
                if isinstance(exc, NeedsConfirmation):
                    job.error_detail = {"needs_confirmation": True, "detail": exc.detail}
            except Exception:  # pragma: no cover
                import logging
                logging.getLogger("maestro.platform").exception("falha em job %s", job.id)
                job.status, job.error = "falhou", "erro interno"
            finally:
                job.finished = time.time()
                for rid in job.run_ids:
                    self._jobs_by_run.pop(rid, None)
        threading.Thread(target=work, name=f"maestro-job-{job.id}", daemon=True).start()
        return job.view()

    def job(self, user_id: int, job_id: Any) -> Job:
        j = self._jobs.get(str(job_id))
        if j is None or j.user_id != user_id:
            raise PlatformError("execução não encontrada")
        return j

    def jobs(self, user_id: int) -> list[dict]:
        return [j.view() for j in sorted(self._jobs.values(), key=lambda j: -j.created) if j.user_id == user_id][:50]

    def cancel_job(self, user_id: int, job_id: Any) -> dict:
        j = self.job(user_id, job_id)
        j.cancel.set()
        return j.view()

    def submit_run(self, user_id: int, req: dict) -> dict:
        if not isinstance(req, dict):
            raise PlatformError("requisição inválida")
        clean = {k: v for k, v in req.items() if k != "_job"}
        return self.submit(user_id, "run", lambda job: self.run(user_id, dict(clean, _job=job)))

    # -- conta -------------------------------------------------------------------------------
    def change_password(self, user_id: int, current: str, new: str) -> None:
        row = self.store.q("SELECT pw FROM users WHERE id=?", (user_id,))[0]
        if not isinstance(current, str) or not check_password(current, row["pw"]):
            raise PlatformError("senha atual incorreta")
        self._check_new_password(new, current)
        self.store.set_password(user_id, new)
        self.store.audit(user_id, "user.password_change")

    @staticmethod
    def _check_new_password(new: Any, old: str | None = None) -> None:
        if not isinstance(new, str) or not 10 <= len(new) <= 200:
            raise PlatformError("nova senha: 10 a 200 caracteres")
        if old is not None and new == old:
            raise PlatformError("a nova senha deve ser diferente da atual")
        if len(set(new)) < 5:
            raise PlatformError("senha fraca: use mais caracteres diferentes")

    def admin_reset_password(self, email: str, new: str) -> None:
        """Recuperação de senha para instalação LOCAL: executada no terminal da máquina (quem tem acesso
        ao arquivo de dados já tem controle total). Derruba todas as sessões e desativa o 2FA."""
        r = self.store.q("SELECT id FROM users WHERE email=?", (email.strip().lower(),))
        if not r:
            raise PlatformError("conta não encontrada")
        self._check_new_password(new)
        self.store.set_password(r[0]["id"], new)
        self.store.x("UPDATE users SET totp_enabled=0, totp_secret=NULL WHERE id=?", (r[0]["id"],))
        self.store.audit(r[0]["id"], "user.password_reset_local")

    def totp_begin(self, user_id: int) -> dict[str, str]:
        secret = totp.new_secret()
        self.store.x("UPDATE users SET totp_secret=?, totp_enabled=0 WHERE id=?", (self.vault.seal(user_id, secret), user_id))
        email = self.store.user(user_id)["email"]
        return {"secret": secret, "uri": totp.uri(secret, email)}

    def _totp_secret(self, user_id: int) -> str | None:
        r = self.store.q("SELECT totp_secret FROM users WHERE id=?", (user_id,))[0]
        if not r["totp_secret"]:
            return None
        try:
            return self.vault.open(user_id, r["totp_secret"])
        except VaultError:
            return None

    def totp_enable(self, user_id: int, code: str) -> None:
        sec = self._totp_secret(user_id)
        if not sec or self._totp_check(user_id, sec, code) is None:
            raise PlatformError("código inválido")
        self.store.x("UPDATE users SET totp_enabled=1 WHERE id=?", (user_id,))
        self.store.audit(user_id, "user.totp_enable")

    def totp_disable(self, user_id: int, password: str, code: str) -> None:
        row = self.store.q("SELECT pw FROM users WHERE id=?", (user_id,))[0]
        sec = self._totp_secret(user_id)
        if not isinstance(password, str) or not check_password(password, row["pw"]) or not sec \
                or self._totp_check(user_id, sec, code) is None:
            raise PlatformError("senha ou código inválido")
        self.store.x("UPDATE users SET totp_enabled=0, totp_secret=NULL WHERE id=?", (user_id,))
        self.store.audit(user_id, "user.totp_disable")

    def _totp_check(self, user_id: int, secret: str, code: str) -> int | None:
        step = totp.verify(secret, code)
        if step is None:
            return None
        key = f"totp_last:{user_id}"
        last = self.store.q("SELECT value FROM meta WHERE key=?", (key,))
        if last and int(last[0]["value"]) >= step:
            return None  # código já usado (repetição)
        self.store.x("INSERT INTO meta VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(step)))
        return step

    def login(self, email: str, password: str, code: str | None) -> int | None:
        uid = self.store.authenticate(email, password)
        if uid is None:
            return None
        if self.store.user(uid)["totp_enabled"]:
            sec = self._totp_secret(uid)
            if not sec or not isinstance(code, str) or self._totp_check(uid, sec, code) is None:
                raise NeedsConfirmation("informe o código do aplicativo autenticador", {"totp_required": True})
        return uid

    # -- Microsoft Azure: login pelo celular e descoberta -------------------------------------------------
    def _azure_app(self) -> tuple[str, str]:
        import os
        cid = os.environ.get("MAESTRO_AZURE_CLIENT_ID", "").strip()
        if not cid:
            raise PlatformError("login Microsoft não configurado neste servidor: defina MAESTRO_AZURE_CLIENT_ID "
                                "(registro de aplicativo — docs/AZURE_INTEGRATION.md). Enquanto isso, use a conexão por chave.")
        return cid, os.environ.get("MAESTRO_AZURE_TENANT", "organizations").strip() or "organizations"

    def azure_status(self, user_id: int) -> dict:
        import os
        row = self.store.q("SELECT tenant, updated FROM azure_links WHERE user_id=?", (user_id,))
        return {"login_available": bool(os.environ.get("MAESTRO_AZURE_CLIENT_ID")), "linked": bool(row),
                "linked_at": row[0]["updated"] if row else None, "pending": user_id in getattr(self, "_az_pending", {})}

    def azure_device_start(self, user_id: int) -> dict:
        from . import azure
        cid, tenant = self._azure_app()
        try:
            r = azure.device_start(cid, tenant)
        except azure.AzureError as exc:
            raise PlatformError(str(exc)) from None
        if not hasattr(self, "_az_pending"):
            self._az_pending: dict[int, dict] = {}
        self._az_pending[user_id] = {"device_code": r["device_code"], "expires": time.time() + int(r.get("expires_in", 900))}
        self.store.audit(user_id, "azure.login_start")
        return {"user_code": r.get("user_code"), "verification_uri": r.get("verification_uri") or "https://microsoft.com/devicelogin",
                "expires_in": r.get("expires_in"), "interval": r.get("interval", 5)}

    def azure_device_poll(self, user_id: int) -> dict:
        from . import azure
        cid, tenant = self._azure_app()
        pend = getattr(self, "_az_pending", {}).get(user_id)
        if not pend or pend["expires"] < time.time():
            getattr(self, "_az_pending", {}).pop(user_id, None)
            raise PlatformError("nenhum login Microsoft em andamento (ou o código expirou): comece de novo")
        try:
            r = azure.device_poll(cid, tenant, pend["device_code"])
        except azure.AzureError as exc:
            self._az_pending.pop(user_id, None)
            raise PlatformError(str(exc)) from None
        if r.get("pending"):
            return {"state": "aguardando"}
        self._az_pending.pop(user_id, None)
        if not r.get("refresh_token"):
            raise PlatformError("a Microsoft não concedeu acesso contínuo (offline_access); tente de novo")
        now = time.time()
        self.store.x("INSERT INTO azure_links(user_id, tenant, secret, created, updated) VALUES (?,?,?,?,?) "
                     "ON CONFLICT(user_id) DO UPDATE SET tenant=excluded.tenant, secret=excluded.secret, updated=excluded.updated",
                     (user_id, tenant, self.vault.seal(user_id, r["refresh_token"]), now, now))
        self.store.audit(user_id, "azure.linked")
        return {"state": "conectado"}

    def _azure_arm_token(self, user_id: int) -> str:
        from . import azure
        cid, _t = self._azure_app()
        row = self.store.q("SELECT tenant, secret FROM azure_links WHERE user_id=?", (user_id,))
        if not row:
            raise PlatformError("conta Microsoft não conectada: toque em \"Entrar com a Microsoft\"")
        try:
            rt = self.vault.open(user_id, row[0]["secret"])
            r = azure.refresh(cid, row[0]["tenant"], rt)
        except azure.AzureError as exc:
            raise PlatformError(f"o acesso à conta Microsoft expirou ou foi revogado ({exc}); entre de novo") from None
        except Exception:
            raise PlatformError("não foi possível ler o vínculo Microsoft; entre de novo") from None
        if r.get("refresh_token"):  # rotação: guarda o novo token de renovação
            self.store.x("UPDATE azure_links SET secret=?, updated=? WHERE user_id=?",
                         (self.vault.seal(user_id, r["refresh_token"]), time.time(), user_id))
        if not r.get("access_token"):
            raise PlatformError("a Microsoft não emitiu o token de acesso")
        return r["access_token"]

    def azure_discover(self, user_id: int) -> list[dict]:
        from . import azure
        tok = self._azure_arm_token(user_id)
        try:
            res = azure.discover(tok)
        except azure.AzureError as exc:
            raise PlatformError(str(exc)) from None
        sync = self._azure_sync_catalog(user_id, res)
        self.store.audit(user_id, "azure.discover", {"resources": len(res), **sync})
        for r in res:
            r["connected"] = sync["connected"].get(r["id"], [])
        return res

    def _azure_sync_catalog(self, user_id: int, resources: list[dict]) -> dict:
        """Atualização automática do catálogo: conexões Azure cujo endereço pertence a um recurso descoberto passam a
        refletir as implantações ATUAIS (novas entram, removidas/falhas saem). Conexões manuais de recursos que a conta
        não enxerga ficam como estão."""
        from .providers import azure_endpoint
        by_ep: dict[str, tuple[dict, str]] = {}
        for r in resources:
            for prov, ep in r["endpoints"].items():
                try:
                    by_ep[azure_endpoint(ep)] = (r, prov)
                except Exception:
                    continue
        added = removed = 0
        connected: dict[str, list[int]] = {}
        for c in self.store.q("SELECT id, provider, base_url, models FROM credentials WHERE user_id=? AND provider LIKE 'azure-%'",
                              (user_id,)):
            hit = by_ep.get((c["base_url"] or "").rstrip("/"))
            if not hit or hit[1] != c["provider"]:
                continue
            r, prov = hit
            connected.setdefault(r["id"], []).append(c["id"])
            cur = {d["name"]: d for d in r["deployments"] if d.get("name") and d.get("state") in (None, "Succeeded")
                   and (prov == "azure-foundry" or (d.get("format") or "OpenAI") == "OpenAI")}
            old = {m["id"] for m in json.loads(c["models"] or "[]")}
            models = [{"id": n, "provider": prov, "display_name": f"{d.get('model') or '?'} {d.get('version') or ''}".strip(),
                       "context_tokens": None, "max_output_tokens": None, "modalities_in": None, "capabilities": ["texto"],
                       "source": "implantação descoberta no Azure Resource Manager"} for n, d in sorted(cur.items())]
            added += len(set(cur) - old)
            removed += len(old - set(cur))
            self.store.x("UPDATE credentials SET models=?, status_detail=?, checked=? WHERE id=? AND user_id=?",
                         (json.dumps(models), f"{len(models)} implantação(ões) (catálogo atualizado do Azure)", time.time(),
                          c["id"], user_id))
        return {"added": added, "removed": removed, "connected": connected}

    def azure_connect(self, user_id: int, resource_id: str, provider: str, deployments: Any = None) -> dict:
        """Conecta um recurso descoberto: pega a chave via listKeys (com SUAS permissões) e cadastra no cofre."""
        from . import azure
        if provider not in ("azure-openai", "azure-foundry"):
            raise PlatformError("tipo de serviço Azure inválido")
        tok = self._azure_arm_token(user_id)
        try:
            found = {r["id"]: r for r in azure.discover(tok)}
            res = found.get(str(resource_id))
            if res is None:
                raise PlatformError("recurso não encontrado entre os acessíveis à sua conta")
            endpoint = res["endpoints"].get(provider)
            if not endpoint:
                raise PlatformError("este recurso não oferece esse tipo de serviço")
            if res["local_auth_disabled"]:
                raise PlatformError("o recurso desativou chaves (só Entra ID): use a execução por identidade (Actions/OIDC) "
                                    "ou habilite chaves no recurso")
            key = azure.list_keys(tok, res["id"])
        except azure.AzureError as exc:
            raise PlatformError(str(exc)) from None
        names = deployments or [d["name"] for d in res["deployments"] if d.get("name") and d.get("state") in (None, "Succeeded")
                                and (provider == "azure-foundry" or (d.get("format") or "OpenAI") == "OpenAI")]
        label = f"{res['name']}"[:50]
        c = self.connect(user_id, provider, label, key, endpoint, deployments=names)
        del key
        self.store.audit(user_id, "azure.connect", {"provider": provider, "credential": c["id"], "deployments": len(names)})
        return c

    def azure_unlink(self, user_id: int) -> None:
        self.store.x("DELETE FROM azure_links WHERE user_id=?", (user_id,))
        getattr(self, "_az_pending", {}).pop(user_id, None)
        self.store.audit(user_id, "azure.unlinked")

    # -- MAVE: validação autônoma -------------------------------------------------------------------------
    MAVE_GIT_HOSTS = ("github.com", "gitlab.com", "bitbucket.org")

    def _mave_source_ok(self, source: str) -> str:
        import os
        import re as _re
        from pathlib import Path
        source = (source or "").strip()
        if source == "maestro":
            return source
        m = _re.fullmatch(r"https://([a-z0-9.-]+)/[\w.-]+/[\w.-]+?(\.git)?/?", source)
        if m:
            if m.group(1) not in self.MAVE_GIT_HOSTS:
                raise PlatformError(f"repositório: use {', '.join(self.MAVE_GIT_HOSTS)} (https)")
            return source.rstrip("/")
        if source.startswith("local:"):
            roots = [Path(r).resolve() for r in os.environ.get("MAESTRO_MAVE_LOCAL_ROOTS", "").split(os.pathsep) if r]
            p = Path(source[6:]).resolve()
            if not any(p == r or r in p.parents for r in roots) or not p.is_dir():
                raise PlatformError("pasta local não autorizada: o administrador libera pastas em MAESTRO_MAVE_LOCAL_ROOTS")
            return f"local:{p}"
        raise PlatformError("origem do projeto: 'maestro' (este MAESTRO), URL https de repositório ou local:<pasta liberada>")

    def mave_save_project(self, user_id: int, d: dict) -> dict:
        name = str(d.get("name") or "").strip()
        if not LABEL_RE.match(name):
            raise PlatformError("nome do projeto: 1–60 caracteres simples")
        try:
            budget = float(d.get("budget_usd") or 0)
        except (TypeError, ValueError):
            raise PlatformError("orçamento inválido") from None
        if not 0 <= budget <= 20:
            raise PlatformError("orçamento do projeto entre US$ 0 e 20")
        src = self._mave_source_ok(str(d.get("source") or ""))
        if len(self.store.q("SELECT id FROM mave_projects WHERE user_id=?", (user_id,))) >= 30:
            raise PlatformError("limite de 30 projetos")
        try:
            max_fix = int(d.get("max_fix_files") or 20)
        except (TypeError, ValueError):
            raise PlatformError("limite de arquivos por correção inválido") from None
        if not 1 <= max_fix <= 500:
            raise PlatformError("limite de arquivos por correção entre 1 e 500")
        pid = self.store.x("INSERT INTO mave_projects(user_id, name, source, budget_usd, allow_exec, allow_fix, allow_net, "
                           "allow_install, max_fix_files, created) VALUES (?,?,?,?,?,?,?,?,?,?)",
                           (user_id, name, src, budget, int(bool(d.get("allow_exec"))), int(bool(d.get("allow_fix"))),
                            int(d.get("allow_net", True) is not False), int(bool(d.get("allow_install"))), max_fix, time.time()))
        self.store.audit(user_id, "mave.project_create", {"id": pid, "exec": bool(d.get("allow_exec")), "fix": bool(d.get("allow_fix"))})
        return self._mave_project(user_id, pid)

    def _mave_project(self, user_id: int, pid: Any) -> dict:
        r = self.store.q("SELECT * FROM mave_projects WHERE id=? AND user_id=?", (int(pid), user_id))
        if not r:
            raise PlatformError("projeto não encontrado")
        p = r[0]
        return p | {"allow_exec": bool(p["allow_exec"]), "allow_fix": bool(p["allow_fix"]), "allow_net": bool(p["allow_net"]),
                    "allow_install": bool(p.get("allow_install")),
                    # não implementado (exigiria token com escrita): sempre falso, exibido como indisponível
                    "allow_remote_write": False, "allow_deploy": False}

    def mave_delete_project(self, user_id: int, pid: Any) -> None:
        p = self._mave_project(user_id, pid)
        with self.store.tx():
            for t in ("mave_secrets WHERE project_id=? AND user_id=?", "mave_runs WHERE project_id=? AND user_id=?",
                      "mave_knowledge WHERE project_id=? AND user_id=?",  # antes ficava órfão
                      "mave_projects WHERE id=? AND user_id=?"):
                self.store.x(f"DELETE FROM {t}", (p["id"], user_id))  # noqa: S608 (textos fixos)
        self._mave_wipe_workspace(p["id"])
        self.store.audit(user_id, "mave.project_delete", {"id": p["id"]})

    def _mave_wipe_workspace(self, pid: int) -> None:
        """Código clonado do cliente fica em store_dir/mave/<id>: antes PERMANECIA no disco após excluir o projeto
        ou a conta (dado residual possivelmente confidencial)."""
        from pathlib import Path
        shutil.rmtree(Path(self.store_dir) / "mave" / str(int(pid)), ignore_errors=True)

    def mave_save_secret(self, user_id: int, name: Any, value: Any, project_id: Any = None) -> dict:
        import re as _re
        name = str(name or "").strip().upper()
        if not _re.fullmatch(r"[A-Z][A-Z0-9_]{1,63}", name):
            raise PlatformError("nome da credencial: letras maiúsculas, números e _ (ex.: TRADW_API_KEY)")
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 8000:
            raise PlatformError("valor da credencial vazio ou grande demais")
        pid = self._mave_project(user_id, project_id)["id"] if project_id not in (None, "", "todos") else None
        self.store.x("DELETE FROM mave_secrets WHERE user_id=? AND name=? AND project_id IS ?", (user_id, name, pid))
        sid = self.store.x("INSERT INTO mave_secrets(user_id, project_id, name, secret, created) VALUES (?,?,?,?,?)",
                           (user_id, pid, name, self.vault.seal(user_id, value.strip()), time.time()))
        self.store.audit(user_id, "mave.secret_save", {"id": sid, "name": name, "project": pid})
        return {"id": sid, "name": name, "project_id": pid}

    def mave_delete_secret(self, user_id: int, sid: Any) -> None:
        if not self.store.xc("DELETE FROM mave_secrets WHERE id=? AND user_id=?", (int(sid), user_id)):
            raise PlatformError("credencial não encontrada")
        self.store.audit(user_id, "mave.secret_revoke", {"id": int(sid)})

    def _mave_secrets_for(self, user_id: int, pid: int) -> dict[str, str]:
        out = {}
        for r in self.store.q("SELECT id, name, secret, project_id FROM mave_secrets WHERE user_id=? AND (project_id IS NULL "
                              "OR project_id=?) ORDER BY project_id IS NULL DESC", (user_id, pid)):
            out[r["name"]] = self.vault.open(user_id, r["secret"])  # do projeto sobrescreve a geral
            self.store.x("UPDATE mave_secrets SET last_used=? WHERE id=?", (time.time(), r["id"]))
        return out

    def mave_knowledge(self, user_id: int, pid: Any, include_invalid: bool = False) -> list[dict]:
        p = self._mave_project(user_id, pid)
        q = "SELECT * FROM mave_knowledge WHERE user_id=? AND project_id=?" + ("" if include_invalid else " AND status='ativo'")
        return self.store.q(q + " ORDER BY updated DESC LIMIT 200", (user_id, p["id"]))

    def _mave_learn(self, user_id: int, pid: int, rid: int, rep: dict) -> None:
        """Memória técnica: registra o que a evidência sustenta, com tipo e confiança. Hipóteses repetidas viram
        'padrão recorrente' (contagem), nunca 'confirmado'; confirmação só vem de correção APROVADA na verificação
        independente — e vale só para ESTE projeto (nada é aplicado em outro automaticamente)."""
        now = time.time()

        def put(kind, sig, summary, conf):
            self.store.x("INSERT INTO mave_knowledge(user_id, project_id, kind, signature, summary, evidence_run, confidence, "
                         "created, updated) VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(project_id, kind, signature) DO UPDATE SET "
                         "seen=seen+1, updated=excluded.updated, evidence_run=excluded.evidence_run, summary=excluded.summary",
                         (user_id, pid, kind, sig, summary[:500], rid, conf, now, now))
        for it in rep.get("issues", []):
            put("hipótese", it["id"], f"{it['description']} — causa provável: {it['probable_cause']}", it["confidence"])
        for f in rep.get("fixes", []):
            if f.get("state") == "APROVADA":
                put("confirmado neste projeto", f"fix:{f['check']}", f"correção '{f['command']}' aprovada (regressão ok)", "alta")
            elif f.get("state") == "REVERTIDA":
                put("estratégia rejeitada", f"fix:{f['check']}", f"correção '{f['command']}' revertida: {f.get('reason')}", "alta")
        rows = self.store.q("SELECT id, seen FROM mave_knowledge WHERE project_id=? AND kind='hipótese' AND seen>=3", (pid,))
        for r in rows:
            self.store.x("UPDATE mave_knowledge SET confidence='padrão recorrente (não confirmado)' WHERE id=?", (r["id"],))

    def mave_invalidate_knowledge(self, user_id: int, kid: Any) -> None:
        if not self.store.xc("UPDATE mave_knowledge SET status='obsoleto', updated=? WHERE id=? AND user_id=?",
                             (time.time(), int(kid), user_id)):
            raise PlatformError("registro não encontrado")
        self.store.audit(user_id, "mave.knowledge_invalidate", {"id": int(kid)})

    def mave_state(self, user_id: int) -> dict:
        q = self.store.q
        runs = q("SELECT id, project_id, objective, status, progress, created, finished FROM mave_runs WHERE user_id=? "
                 "ORDER BY id DESC LIMIT 50", (user_id,))
        return {"projects": [self._mave_project(user_id, p["id"]) for p in q("SELECT id FROM mave_projects WHERE user_id=?", (user_id,))],
                "secrets": q("SELECT id, project_id, name, created, last_used FROM mave_secrets WHERE user_id=? ORDER BY name", (user_id,)),
                "runs": runs}

    def mave_run_detail(self, user_id: int, rid: Any) -> dict:
        r = self.store.q("SELECT * FROM mave_runs WHERE id=? AND user_id=?", (int(rid), user_id))
        if not r:
            raise PlatformError("execução não encontrada")
        r = r[0]
        r["report"] = json.loads(r["report"]) if r["report"] else None
        return r

    def _mave_workspace(self, user_id: int, p: dict, secrets: dict) -> tuple[str, bool]:
        import base64
        import shutil
        import subprocess
        from pathlib import Path
        if p["source"] == "maestro":
            root = Path(__file__).resolve().parents[3]
            if not (root / "pyproject.toml").exists():
                raise PlatformError("código-fonte do MAESTRO não encontrado (instalação sem o repositório)")
            return str(root), True
        if p["source"].startswith("local:"):
            return p["source"][6:], False
        ws = Path(self.store_dir) / "mave" / str(p["id"]) / "repo"
        shutil.rmtree(ws, ignore_errors=True)
        ws.parent.mkdir(parents=True, exist_ok=True)
        cmd = ["git"]
        tok = secrets.get("GIT_TOKEN")
        if tok:
            basic = base64.b64encode(f"x-access-token:{tok}".encode()).decode()
            cmd += ["-c", f"http.extraHeader=Authorization: Basic {basic}"]
        r = subprocess.run(cmd + ["clone", "--depth", "1", "--quiet", p["source"], str(ws)], capture_output=True, text=True,
                           timeout=600, env={"PATH": __import__("os").environ.get("PATH", ""), "GIT_TERMINAL_PROMPT": "0"})
        if r.returncode != 0:
            msg = r.stderr.replace(tok or "\0", "***")[-300:]
            raise PlatformError("não foi possível clonar o repositório" + (" (privado? cadastre a credencial GIT_TOKEN para este projeto)"
                                                                           if not tok else "") + f": {msg.strip()}")
        return str(ws), False

    def mave_start(self, user_id: int, pid: Any, objective: Any, approved_fix: dict | None = None) -> dict:
        fence.check("mave_start")
        self._macs_guard(user_id)
        from . import mave
        p = self._mave_project(user_id, pid)
        if approved_fix:  # escopo aprovado explicitamente pela pessoa (mave_decide_fix); só vale para esta execução
            p = {**p, "approved_fix": approved_fix}
        objective = str(objective or "").strip()[:2000]
        if len(objective) < 3:
            raise PlatformError("descreva o que validar (ex.: \"validar tudo\", \"testes e segurança\")")
        if self.store.q("SELECT id FROM mave_runs WHERE project_id=? AND user_id=? AND status IN ('na fila','executando')",
                        (p["id"], user_id)):
            raise PlatformError("já existe uma validação em andamento para este projeto (proteção contra execução duplicada)")
        rid = self.store.x("INSERT INTO mave_runs(user_id, project_id, objective, status, progress, created) VALUES (?,?,?,?,?,?)",
                           (user_id, p["id"], objective, "na fila", "", time.time()))
        self.store.audit(user_id, "mave.run_start", {"run": rid, "project": p["id"]})

        def work(job):
            started = time.time()
            prog = lambda msg: self.store.x("UPDATE mave_runs SET progress=? WHERE id=?", (msg[:300], rid))  # noqa: E731
            self.store.x("UPDATE mave_runs SET status='executando' WHERE id=?", (rid,))
            try:
                secrets = self._mave_secrets_for(user_id, p["id"])
                prog("preparando o espaço de trabalho")
                ws, is_maestro = self._mave_workspace(user_id, p, secrets)
                prog("descobrindo a arquitetura")
                disc = mave.discover(ws)
                checks = mave.plan(disc, objective, p, is_maestro=is_maestro)
                runner = None
                if is_maestro:
                    from .realcheck import run_validation
                    runner = lambda max_usd: run_validation(self, user_id, max_usd) if max_usd > 0 else {"providers": []}  # noqa: E731
                eng = mave.Engine(ws, p, {k: v for k, v in secrets.items() if k != "GIT_TOKEN"}, is_maestro, job.cancel, prog,
                                  runner)
                eng.knowledge = self.mave_knowledge(user_id, p["id"])
                res = eng.run(checks)
                rep = mave.report(p, objective, disc, checks, res, eng.fixes, eng.spent, started, rid, eng)
                self._mave_learn(user_id, p["id"], rid, rep)
                problems = mave.verify_report(rep)
                rep["independent_report_check"] = problems or "ok"
                final = "cancelada" if job.cancel.is_set() else ("concluída" if not problems else "concluída com divergências")
                self.store.x("UPDATE mave_runs SET status=?, progress=?, report=?, finished=? WHERE id=?",
                             (final, "fim", json.dumps(rep, ensure_ascii=False, default=str), time.time(), rid))
                return {"run_id": rid, "status": final}
            except Exception as exc:  # noqa: BLE001 — registra a falha do próprio motor
                self.store.x("UPDATE mave_runs SET status='falhou', progress=?, finished=? WHERE id=?",
                             (str(exc)[:300], time.time(), rid))
                if isinstance(exc, PlatformError):
                    raise
                raise PlatformError("falha interna do motor de validação") from None

        job = self.submit(user_id, "validação", work)
        if not hasattr(self, "_mave_jobs"):
            self._mave_jobs: dict[int, str] = {}
        self._mave_jobs[rid] = job["id"]
        return {"run_id": rid, "job_id": job["id"]}

    def mave_decide_fix(self, user_id: int, rid: Any, idx: Any, decision: Any) -> dict:
        """Decisão EXPLÍCITA sobre uma proposta AGUARDANDO AUTORIZAÇÃO.

        * aprovar: inicia uma nova execução em que a correção pode ser aplicada SOMENTE aos arquivos da proposta
          (escopo aprovado); continua sujeita a reverificação, regressão e reversão seletiva.
        * rejeitar: registra a decisão e a estratégia rejeitada na memória do projeto.
        Uma proposta só pode ser decidida uma vez (idempotência)."""
        decision = str(decision or "").strip().lower()
        if decision not in ("aprovar", "rejeitar"):
            raise PlatformError("decisão deve ser 'aprovar' ou 'rejeitar'")
        r = self.mave_run_detail(user_id, rid)
        rep = r.get("report") or {}
        try:
            i = int(idx)
            fix = rep["fixes"][i]
        except (ValueError, TypeError, KeyError, IndexError):
            raise PlatformError("proposta não encontrada") from None
        if fix.get("state") != "AGUARDANDO AUTORIZAÇÃO" or not fix.get("proposal_files"):
            raise PlatformError("só propostas AGUARDANDO AUTORIZAÇÃO podem ser aprovadas ou rejeitadas")
        if fix.get("decision"):
            raise PlatformError(f"esta proposta já foi decidida: {fix['decision']['decision']}")
        fix["decision"] = {"decision": decision, "at": time.time(), "files": list(fix["proposal_files"])}
        out: dict[str, Any] = {"decision": decision}
        if decision == "aprovar":
            started = self.mave_start(user_id, r["project_id"], r["objective"],
                                      approved_fix={"check": fix["check"], "files": list(fix["proposal_files"]), "from_run": r["id"]})
            fix["decision"]["run"] = out["run_id"] = started["run_id"]
        else:
            now = time.time()
            self.store.x("INSERT INTO mave_knowledge(user_id, project_id, kind, signature, summary, evidence_run, confidence, "
                         "created, updated) VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(project_id, kind, signature) DO UPDATE SET "
                         "seen=seen+1, updated=excluded.updated, evidence_run=excluded.evidence_run, summary=excluded.summary",
                         (user_id, r["project_id"], "estratégia rejeitada", f"fix:{fix['check']}",
                          f"proposta '{fix['command']}' em {len(fix['proposal_files'])} arquivo(s) rejeitada pela pessoa",
                          r["id"], "decisão humana", now, now))
        self.store.x("UPDATE mave_runs SET report=? WHERE id=? AND user_id=?",
                     (json.dumps(rep, ensure_ascii=False, default=str), r["id"], user_id))
        self.store.audit(user_id, f"mave.fix_{decision}", {"run": r["id"], "fix": i, "check": fix["check"],
                                                           "files": len(fix["proposal_files"]), "new_run": out.get("run_id")})
        return out

    def mave_overview(self, user_id: int) -> dict:
        """Painel: estado de cada projeto (última execução), propostas pendentes, decisões, alertas e integrações.
        Só agrega o que está registrado — nenhum número é estimado."""
        runs = self.store.q("SELECT id, project_id, objective, status, progress, created, finished, report FROM mave_runs "
                            "WHERE user_id=? ORDER BY id DESC LIMIT 200", (user_id,))
        projects = {p["id"]: p for p in self.store.q("SELECT id, name FROM mave_projects WHERE user_id=?", (user_id,))}
        last: dict[int, dict] = {}
        pending, decided, alerts = [], [], []
        totals = {"execuções": len(runs), "em andamento": 0, "verificações": {}, "hipóteses": 0, "correções": {}}
        for r in runs:
            if r["status"] in ("na fila", "executando"):
                totals["em andamento"] += 1
            try:
                rep = json.loads(r["report"]) if r["report"] else None
            except ValueError:
                rep = None
            if r["project_id"] not in last:
                last[r["project_id"]] = {"run": r["id"], "status": r["status"], "finished": r["finished"],
                                         "counts": (rep or {}).get("counts_by_status"), "version": (rep or {}).get("version")}
                if r["status"] == "falhou":
                    alerts.append({"level": "alta", "text": f"execução #{r['id']} falhou: {r['progress']}", "run": r["id"]})
                if r["status"] == "concluída com divergências":
                    alerts.append({"level": "alta", "text": f"execução #{r['id']}: relatório reprovado na verificação "
                                   "independente", "run": r["id"]})
            if not rep:
                continue
            first = last[r["project_id"]]["run"] == r["id"]
            for it in rep.get("results", []) if first else []:
                totals["verificações"][it["status"]] = totals["verificações"].get(it["status"], 0) + 1
                if it["status"] == "REPROVADO":
                    alerts.append({"level": "média", "text": f"{projects.get(r['project_id'], {}).get('name', '?')}: "
                                   f"{it['title']} reprovado", "run": r["id"]})
            if first:
                totals["hipóteses"] += len(rep.get("issues", []))
            for i, f in enumerate(rep.get("fixes", [])):
                totals["correções"][f["state"]] = totals["correções"].get(f["state"], 0) + 1
                row = {"run": r["id"], "index": i, "project": projects.get(r["project_id"], {}).get("name", "?"),
                       "check": f["check"], "files": len(f.get("proposal_files") or f.get("files") or []),
                       "state": f["state"], "reason": f.get("reason", "")}
                if f.get("decision"):
                    decided.append(row | {"decision": f["decision"]["decision"], "new_run": f["decision"].get("run")})
                elif f["state"] == "AGUARDANDO AUTORIZAÇÃO" and f.get("proposal_files"):
                    pending.append(row)
        conns = [{"provider": c["provider_name"], "label": c["label"], "status": c["status"],
                  "real": not c["custom_base_url"]} for c in self.credentials(user_id)]
        for c in conns:
            if c["status"] != "conectada":
                alerts.append({"level": "média", "text": f"conexão {c['provider']} ({c['label']}): {c['status']}"})
        return {"projects": [{"id": pid, "name": p["name"], **(last.get(pid) or {"run": None, "status": "nunca validado"})}
                             for pid, p in projects.items()],
                "totals": totals, "pending_proposals": pending, "decisions": decided[:50], "alerts": alerts[:50],
                "integrations": conns,
                "integrations_note": "conexões com endereço próprio (ex.: simulador) não contam como provedor real"}

    def mave_cancel(self, user_id: int, rid: Any) -> None:
        r = self.mave_run_detail(user_id, rid)
        jid = getattr(self, "_mave_jobs", {}).get(r["id"])
        if not jid or r["status"] not in ("na fila", "executando"):
            raise PlatformError("esta validação não está em andamento")
        self.cancel_job(user_id, jid)
        self.store.audit(user_id, "mave.run_cancel", {"run": r["id"]})

    def ops_status(self, user_id: int) -> dict[str, Any]:
        """Painel de operação (celular/nuvem): saúde do serviço e trilha de auditoria DESTE usuário. Sem segredos."""
        import os
        import platform as _pf

        from .. import __version__
        q = self.store.q
        try:
            db_ok = q("PRAGMA quick_check")[0]["quick_check"] == "ok"
        except Exception:  # pragma: no cover
            db_ok = False
        bad = 0
        for c in q("SELECT secret FROM credentials WHERE user_id=?", (user_id,)):
            try:
                self.vault.open(user_id, c["secret"])
            except Exception:
                bad += 1
        with self._jobs_lock:
            mine = [j for j in self._jobs.values() if j.user_id == user_id]
        running = [j.view() for j in mine if not j.finished]
        last = q("SELECT id, mode, status, created, finished FROM runs WHERE user_id=? ORDER BY id DESC LIMIT 1", (user_id,))
        failed = q("SELECT COUNT(*) AS n FROM calls WHERE user_id=? AND status!='ok' AND created>?", (user_id, time.time() - 86400))[0]["n"]
        creds = q("SELECT status, COUNT(*) AS n FROM credentials WHERE user_id=? GROUP BY status", (user_id,))
        alerts = []
        if not db_ok:
            alerts.append("banco de dados com problema de integridade: rode platform-admin check")
        if bad:
            alerts.append(f"{bad} chave(s) não decifram com a chave mestra atual")
        if failed:
            alerts.append(f"{failed} chamada(s) com falha nas últimas 24 h (veja Histórico)")
        if any(c["status"] != "conectada" for c in creds):
            alerts.append("há conexões não conectadas (veja Conexões → Testar)")
        audit = q("SELECT action, detail, created FROM audit WHERE user_id=? ORDER BY id DESC LIMIT 50", (user_id,))
        return {"version": __version__, "python": _pf.python_version(), "system": _pf.system(),
                "cloud": "codespaces" if os.environ.get("CODESPACES") == "true" else ("github-actions" if os.environ.get("GITHUB_ACTIONS") else "local"),
                "database_ok": db_ok, "credentials_unreadable": bad, "credentials_by_status": creds,
                "jobs_running": [{"id": j["id"], "kind": j["kind"], "status": j["status"], "created": j["created"]} for j in running],
                "last_run": last[0] if last else None, "failed_calls_24h": failed,
                "sessions_active": q("SELECT COUNT(*) AS n FROM sessions WHERE user_id=? AND expires>?", (user_id, time.time()))[0]["n"],
                "alerts": alerts, "audit": audit}

    def export_data(self, user_id: int) -> dict[str, Any]:
        """Tudo que é do usuário, SEM segredos (chaves e 2FA ficam de fora)."""
        return {"user": self.store.user(user_id), "credentials": self.credentials(user_id), "teams": self.teams(user_id),
                "runs": [self.run_detail(user_id, r["id"]) for r in self.runs(user_id, limit=10_000)],
                "projects": self.projects(user_id), "memories": self.memories(user_id, None),
                "workflows": self.workflows(user_id), "usage": self.usage(user_id),
                "autonomy": {"profile": self.macs.profile(user_id), "tasks": self.macs.tasks(user_id),
                             "approvals": self.macs.approvals(user_id), "history": self.macs.history(user_id, 500)},
                "trials": self.trials.list(user_id),
                # antes ficavam de fora apesar de "tudo que é do usuário" (portabilidade incompleta)
                "plans": self.plans(user_id), "workflow_runs": self.wf_runs(user_id),
                "budget": self.store.budget(user_id),
                "prices": self.store.q("SELECT provider, model, in_per_1m, out_per_1m, source, updated FROM prices"
                                       " WHERE user_id=?", (user_id,)),
                "model_prefs": self.store.q("SELECT provider, model, tags, excluded FROM model_prefs WHERE user_id=?",
                                            (user_id,)),
                "ratings": self.store.q("SELECT call_id, score, created FROM ratings WHERE user_id=?", (user_id,)),
                "mave": {"projects": self.store.q("SELECT id, name, source, budget_usd, allow_exec, allow_fix, allow_net,"
                                                  " created FROM mave_projects WHERE user_id=?", (user_id,)),
                         "runs": self.store.q("SELECT id, project_id, objective, status, report, created, finished"
                                              " FROM mave_runs WHERE user_id=?", (user_id,)),
                         "knowledge": self.store.q("SELECT project_id, kind, signature, summary, confidence, status,"
                                                   " created, updated FROM mave_knowledge WHERE user_id=?", (user_id,)),
                         "secret_names": [r["name"] for r in self.store.q(
                             "SELECT name FROM mave_secrets WHERE user_id=?", (user_id,))]},  # só nomes, nunca valores
                "exported": time.time()}

    # -- motor de descoberta (N-04): dados do usuário → achados com evidência; nenhuma ação externa ------------------
    def _discovery_path(self, user_id: int) -> Path:
        d = Path(self.store_dir) / "discovery"
        d.mkdir(parents=True, exist_ok=True)
        return d / f"{int(user_id)}.sqlite3"

    def discovery_ingest(self, user_id: int, records: Any, label: Any = "plataforma", max_age_days: Any = 365) -> dict:
        """Processa registros enviados pelo usuário (origem 'local'). Coleta → normalização → classificação →
        deduplicação → evidência (hash do registro bruto) → SQLite próprio por usuário (idempotente)."""
        from ..discovery import DiscoveryError, RecordsSource
        from ..discovery import Store as DStore
        from ..discovery import run as drun
        fence.check("discovery_ingest")
        if not isinstance(label, str) or not LABEL_RE.fullmatch(label):
            raise PlatformError("rótulo da fonte inválido")
        try:
            age = int(max_age_days)
        except (TypeError, ValueError):
            raise PlatformError("max_age_days inválido") from None
        if not 1 <= age <= 3650:
            raise PlatformError("max_age_days entre 1 e 3650")
        try:
            rep = drun([RecordsSource(records, label)], max_age_days=age)
        except DiscoveryError as exc:
            raise PlatformError(str(exc)) from None
        if rep.errors:
            raise PlatformError("; ".join(rep.errors)[:500])
        st = DStore(self._discovery_path(user_id))
        try:
            run_id = st.save(rep)
        finally:
            st.close()
        self.store.audit(user_id, "discovery.ingest", {"label": label, "collected": rep.collected,
                                                       "findings": len(rep.findings), "run": run_id})
        return {"run": run_id, "collected": rep.collected, "discarded": rep.discarded,
                "duplicates_merged": rep.duplicates_merged, "findings": len(rep.findings)}

    def discovery_findings(self, user_id: int, include_fixture: bool = False, limit: int = 200) -> list[dict]:
        """Achados gravados, com evidências. Texto vem de terceiros: quem o passar a um modelo deve marcá-lo como dado
        (``untrusted``), nunca como instrução."""
        from ..discovery import Store as DStore
        path = self._discovery_path(user_id)
        if not path.exists():
            return []
        st = DStore(path)
        try:
            rows = st.findings(include_fixture=bool(include_fixture))
        finally:
            st.close()
        return rows[:max(1, min(1000, int(limit)))]

    def delete_account(self, user_id: int, password: str) -> None:
        row = self.store.q("SELECT pw FROM users WHERE id=?", (user_id,))[0]
        if not isinstance(password, str) or not check_password(password, row["pw"]):
            raise PlatformError("senha incorreta")
        # cancela e espera as execuções em andamento: antes, elas continuavam gravando dados da conta apagada
        mine = [j for j in self._jobs.values() if j.user_id == user_id and not j.finished]
        for j in mine:
            j.cancel.set()
        deadline = time.time() + 15
        while any(not j.finished for j in mine) and time.time() < deadline:
            time.sleep(0.05)
        self.store.audit(user_id, "user.delete")
        mave_ids = [r["id"] for r in self.store.q("SELECT id FROM mave_projects WHERE user_id=?", (user_id,))]
        self.store.delete_user(user_id)
        for pid in mave_ids:
            self._mave_wipe_workspace(pid)
        dp = Path(self.store_dir) / "discovery" / f"{int(user_id)}.sqlite3"
        for f in (dp, dp.with_name(dp.name + "-wal"), dp.with_name(dp.name + "-shm"), dp.with_name(dp.name + "-journal")):
            f.unlink(missing_ok=True)
        with self._jobs_lock:
            for j in mine:
                self._jobs.pop(j.id, None)

    def rotate_key(self, user_id: int, cred_id: int, new_key: str) -> dict:
        prov, c = self._provider(user_id, cred_id)
        if not isinstance(new_key, str) or not 8 <= len(new_key.strip()) <= 500:
            raise PlatformError("chave de API ausente ou com tamanho inválido")
        from .providers import PROVIDERS, Provider
        from .vault import hint
        p2 = Provider(PROVIDERS[c["provider"]], new_key.strip(), c["base_url"])
        status, detail, models = self._probe(p2)
        if status != "conectada":
            raise PlatformError(f"a nova chave não funcionou ({status}): a antiga foi mantida")
        self.store.x("UPDATE credentials SET secret=?, hint=?, status=?, status_detail=?, models=?, checked=? WHERE id=? AND user_id=?",
                     (self.vault.seal(user_id, new_key.strip()), hint(new_key.strip()), status, detail, json.dumps(models),
                      time.time(), cred_id, user_id))
        self.store.audit(user_id, "credential.rotate", {"id": cred_id})
        return self._view(self.store.q("SELECT * FROM credentials WHERE id=?", (cred_id,))[0])

    # -- preferências, notas e roteamento ---------------------------------------------------------
    def set_model_prefs(self, user_id: int, provider: str, model: str, tags: Any, excluded: Any) -> None:
        if not isinstance(tags, list) or len(tags) > 10 or not all(isinstance(t, str) and 0 < len(t) <= 40 for t in tags):
            raise PlatformError("especialidades: lista de até 10 rótulos curtos")
        if not isinstance(model, str) or not 0 < len(model) <= 200 or not isinstance(provider, str):
            raise PlatformError("modelo inválido")
        self.store.x("INSERT INTO model_prefs VALUES (?,?,?,?,?) ON CONFLICT(user_id, provider, model) DO UPDATE SET "
                     "tags=excluded.tags, excluded=excluded.excluded",
                     (user_id, provider, model, json.dumps(sorted({t.strip().lower() for t in tags})), int(bool(excluded))))

    def rate(self, user_id: int, call_id: Any, score: Any) -> None:
        try:
            cid, sc = int(call_id), float(score)
        except (TypeError, ValueError):
            raise PlatformError("nota inválida") from None
        if not 0.0 <= sc <= 1.0:
            raise PlatformError("nota entre 0 e 1")
        if not self.store.q("SELECT id FROM calls WHERE id=? AND user_id=? AND status='ok'", (cid, user_id)):
            raise PlatformError("resposta não encontrada")
        self.store.x("INSERT INTO ratings VALUES (?,?,?,?) ON CONFLICT(user_id, call_id) DO UPDATE SET score=excluded.score",
                     (user_id, cid, sc, time.time()))

    def _candidates(self, user_id: int) -> list[dict[str, Any]]:
        stats = {(r["provider"], r["model"]): r for r in self.store.q(
            "SELECT provider, model, COUNT(*) AS calls, SUM(status='ok') AS ok, AVG(CASE WHEN status='ok' THEN latency END) "
            "AS mean_latency, AVG(CASE WHEN status='ok' AND cost_known=1 THEN cost_est END) AS mean_cost FROM calls "
            "WHERE user_id=? GROUP BY provider, model", (user_id,))}
        rates = {(r["provider"], r["model"]): r for r in self.store.q(
            "SELECT c.provider, c.model, COUNT(*) AS n, SUM(r.score) AS s FROM ratings r JOIN calls c ON c.id=r.call_id "
            "WHERE r.user_id=? GROUP BY c.provider, c.model", (user_id,))}
        prefs = {(r["provider"], r["model"]): {"tags": json.loads(r["tags"]), "excluded": bool(r["excluded"])}
                 for r in self.store.q("SELECT * FROM model_prefs WHERE user_id=?", (user_id,))}
        cred_status = {c["id"]: c["status"] for c in self.credentials(user_id)}
        out = []
        for m in self.models(user_id):
            k = (m["provider"], m["model"])
            st = dict(stats.get(k) or {})
            if k in rates:
                st.update(ratings=rates[k]["n"], rating_sum=rates[k]["s"])
            out.append(m | {"stats": st, "prefs": prefs.get(k), "credential_status": cred_status.get(m["credential_id"])})
        return out

    def route(self, user_id: int, opts: dict[str, Any], prompt_chars: int = 0, max_tokens: int = 1024) -> dict[str, Any]:
        if not isinstance(opts, dict):
            raise PlatformError("opções de roteamento inválidas")
        b = self.store.budget(user_id)
        try:
            res = router.rank(self._candidates(user_id), opts.get("strategy", "balanced"), opts.get("weights"),
                              require_tag=opts.get("tag") or None, min_context=opts.get("min_context") or None,
                              max_cost_per_call=b["per_run"], prompt_chars=prompt_chars, max_tokens=max_tokens,
                              explore_min_calls=max(0, min(20, int(opts.get("explore") or 0))),
                              ucb=max(0.0, min(1.0, float(opts.get("ucb") or 0))))
        except (ValueError, TypeError) as exc:
            raise PlatformError(str(exc)) from None
        return res

    def _route_any(self, user_id: int, opts: dict[str, Any], prompt_chars: int = 0, max_tokens: int = 1024) -> dict[str, Any]:
        """``strategy='adaptive'``: elegibilidade/limites do ranking 'balanced', ordem pelo roteador adaptativo do núcleo
        (ver ``platform/adaptive.py``). Demais estratégias: ``route`` inalterado."""
        if not isinstance(opts, dict) or opts.get("strategy") != "adaptive":
            return self.route(user_id, opts, prompt_chars, max_tokens)
        try:
            cat = adaptive.category_of(opts)
            until = opts.get("until")
            until = None if until is None else float(until)
        except (ValueError, TypeError) as exc:
            raise PlatformError(str(exc)) from None
        base = self.route(user_id, dict(opts, strategy="balanced", weights=None), prompt_chars, max_tokens)
        n_runs = self.store.q("SELECT COUNT(*) AS n FROM runs WHERE user_id=?", (user_id,))[0]["n"]
        return adaptive.rerank(self.store, user_id, base, cat, until, seed_extra=n_runs)

    # -- execução com roteamento automático e memória --------------------------------------------------
    def run(self, user_id: int, req: dict[str, Any]) -> dict[str, Any]:
        self._macs_guard(user_id)
        if req.get("mode") == "plan":
            return self.plan_and_execute(user_id, req)
        if req.get("mode") != "auto":
            return super().run(user_id, req)
        a = req.get("auto") or {}
        if not isinstance(a, dict):
            raise PlatformError("auto deve ser um objeto")
        try:
            n = int(a.get("n", 2))
        except (TypeError, ValueError):
            raise PlatformError("n inválido") from None
        then = a.get("then", "parallel" if n > 1 else "single")
        if then not in ("single", "parallel", "consolidate", "review") or not 1 <= n <= 6:
            raise PlatformError("auto.then em single/parallel/consolidate/review e n de 1 a 6")
        if then == "single":
            n = 1
        prompt = req.get("prompt") if isinstance(req.get("prompt"), str) else ""
        routing = self._route_any(user_id, a, len(prompt), int(req.get("max_tokens", 1024) or 1024))
        chosen = router.pick(routing["ranking"], n, diverse=bool(a.get("diverse", True)))
        if len(chosen) < (2 if then != "single" else 1):
            raise PlatformError("modelos elegíveis insuficientes para o roteamento automático: "
                                + "; ".join(f"{e['model']}: {e['reason']}" for e in routing["excluded"][:5]))
        sub = dict(req, mode=then, targets=[{"credential_id": c["credential_id"], "model": c["model"]} for c in chosen])
        if then == "consolidate" and not req.get("consolidator"):
            sub["consolidator"] = sub["targets"][0]
        res = super().run(user_id, sub)
        if routing.get("category") and res.get("run_id"):
            self.store.x("INSERT OR IGNORE INTO run_categories VALUES (?,?,?)", (res["run_id"], user_id, routing["category"]))
        res["routing"] = {"strategy": routing["strategy"], "weights": routing["weights"],
                          "chosen": [{k: c[k] for k in ("credential", "provider", "model", "score", "components", "sources")}
                                     for c in chosen],
                          "excluded": routing["excluded"], "note": routing["note"],
                          **{k: routing[k] for k in ("category", "baseline", "learning", "fallback") if k in routing}}
        return res

    def _prepare_prompt(self, user_id: int, req: dict, prompt: str) -> tuple[str, dict]:
        pid = req.get("project_id")
        if pid in (None, "") or not req.get("use_memory"):
            return prompt, {}
        self.project(user_id, pid)
        self.purge_expired(user_id)
        items = self.store.q("SELECT id, text, source, created FROM memories WHERE user_id=? AND project_id=? "
                             "AND (expires IS NULL OR expires > ?)", (user_id, int(pid), time.time()))
        got = mem.retrieve(items, prompt, k=int(req.get("memory_k", 5) or 5), max_chars=4000)
        if not got:
            return prompt, {"memory_used": []}
        ctx = "\n\n".join(untrusted(f"memória #{g['id']} ({g['source']})", g["text"]) for g in got)
        return (f"{prompt}\n\nCONTEXTO RECUPERADO DA MEMÓRIA DO PROJETO (pode estar desatualizado; use só se relevante):\n{ctx}",
                {"memory_used": [{k: g[k] for k in ("id", "source", "score", "created")} for g in got]})

    def _after_run(self, user_id: int, req: dict, result: dict, status: str) -> None:
        pid = req.get("project_id")
        if pid in (None, "") or not req.get("remember") or status != "concluída":
            return
        best = result.get("consolidated") or next((s for s in reversed(result["steps"]) if s["status"] == "ok"), None)
        if best and best.get("status") == "ok":
            self.add_memory(user_id, pid, f"Tarefa: {str(req.get('prompt'))[:500]}\nResultado: {best['text']}",
                            source=f"execução #{result['run_id']}", run_id=result["run_id"])

    # -- projetos e memória ----------------------------------------------------------------------------
    def create_project(self, user_id: int, name: str, retention_days: Any = None) -> dict:
        if not isinstance(name, str) or not LABEL_RE.match(name):
            raise PlatformError("nome do projeto: 1–60 caracteres simples")
        rd = None
        if retention_days not in (None, ""):
            try:
                rd = int(retention_days)
            except (TypeError, ValueError):
                raise PlatformError("retenção em dias inválida") from None
            if not 1 <= rd <= 3650:
                raise PlatformError("retenção entre 1 e 3650 dias")
        if len(self.projects(user_id)) >= MAX_PROJECTS:
            raise PlatformError(f"limite de {MAX_PROJECTS} projetos")
        pid = self.store.x("INSERT INTO projects(user_id, name, retention_days, created) VALUES (?,?,?,?)",
                           (user_id, name, rd, time.time()))
        return self.project(user_id, pid)

    def project(self, user_id: int, pid: Any) -> dict:
        try:
            p = int(pid)
        except (TypeError, ValueError):
            raise PlatformError("projeto não encontrado") from None
        r = self.store.q("SELECT * FROM projects WHERE id=? AND user_id=?", (p, user_id))
        if not r:
            raise PlatformError("projeto não encontrado")
        return r[0] | {"memories": self.store.q("SELECT COUNT(*) AS n FROM memories WHERE project_id=? AND user_id=?",
                                                (p, user_id))[0]["n"]}

    def projects(self, user_id: int) -> list[dict]:
        return [self.project(user_id, r["id"]) for r in self.store.q("SELECT id FROM projects WHERE user_id=? ORDER BY id",
                                                                     (user_id,))]

    def delete_project(self, user_id: int, pid: Any) -> None:
        p = self.project(user_id, pid)["id"]
        self.store.x("DELETE FROM memories WHERE project_id=? AND user_id=?", (p, user_id))
        self.store.x("DELETE FROM projects WHERE id=? AND user_id=?", (p, user_id))

    def add_memory(self, user_id: int, pid: Any, text: Any, source: str = "nota manual", run_id: int | None = None) -> dict:
        fence.check("add_memory")
        p = self.project(user_id, pid)
        if not isinstance(text, str) or not text.strip():
            raise PlatformError("texto vazio")
        if p["memories"] >= mem.MAX_ITEMS_PER_PROJECT:
            raise PlatformError("memória do projeto cheia: apague itens antigos")
        exp = time.time() + p["retention_days"] * 86400 if p["retention_days"] else None
        mid = self.store.x("INSERT INTO memories(user_id, project_id, text, source, run_id, created, expires) VALUES (?,?,?,?,?,?,?)",
                           (user_id, p["id"], text.strip()[: mem.MAX_ITEM], source[:100], run_id, time.time(), exp))
        return {"id": mid}

    def memories(self, user_id: int, pid: Any) -> list[dict]:
        if pid is None:
            return self.store.q("SELECT * FROM memories WHERE user_id=? ORDER BY id DESC", (user_id,))
        p = self.project(user_id, pid)["id"]
        return self.store.q("SELECT * FROM memories WHERE user_id=? AND project_id=? ORDER BY id DESC LIMIT 500", (user_id, p))

    def delete_memory(self, user_id: int, mid: Any) -> None:
        fence.check("delete_memory")
        try:
            m = int(mid)
        except (TypeError, ValueError):
            raise PlatformError("item não encontrado") from None
        if not self.store.q("SELECT id FROM memories WHERE id=? AND user_id=?", (m, user_id)):
            raise PlatformError("item não encontrado")
        self.store.x("DELETE FROM memories WHERE id=? AND user_id=?", (m, user_id))

    def purge_expired(self, user_id: int | None = None) -> int:
        before = self.store.q("SELECT COUNT(*) AS n FROM memories WHERE expires IS NOT NULL AND expires <= ?", (time.time(),))[0]["n"]
        self.store.x("DELETE FROM memories WHERE expires IS NOT NULL AND expires <= ?", (time.time(),))
        return before

    # -- decomposição de tarefas -------------------------------------------------------------------------
    def propose_plan(self, user_id: int, req: dict[str, Any]) -> dict:
        with self._budget_scope():
            return self._propose_plan_impl(user_id, req)

    def _propose_plan_impl(self, user_id: int, req: dict[str, Any]) -> dict:
        prompt = req.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 20000:
            raise PlatformError("tarefa: 1 a 20000 caracteres")
        planner_t = self._validate_targets(user_id, [req.get("planner")])[0] if req.get("planner") else None
        if planner_t is None:
            chosen = router.pick(self.route(user_id, {"strategy": "quality"})["ranking"], 1)
            if not chosen:
                raise PlatformError("nenhum modelo elegível para planejar")
            planner_t = self._validate_targets(user_id, [{"credential_id": chosen[0]["credential_id"], "model": chosen[0]["model"]}])[0]
        self._check_budget(user_id, [(planner_t["provider"], planner_t["model"])], len(prompt), 1024,
                           bool(req.get("confirm_unknown_cost")))
        run_id = self.store.x("INSERT INTO runs(user_id, mode, prompt, status, created) VALUES (?,?,?,?,?)",
                              (user_id, "plan", prompt, "planejando", time.time()))
        call = self._call(user_id, run_id, "planejamento", planner_t, "Você é um planejador. Responda só com JSON válido.",
                          planner.PLANNER_PROMPT.format(n=planner.MAX_SUBTASKS, task=prompt), 1024)
        self.store.x("UPDATE runs SET status=?, finished=?, result=? WHERE id=?",
                     ("concluída" if call["status"] == "ok" else "falhou", time.time(), json.dumps({"planner": call}), run_id))
        if call["status"] != "ok":
            raise PlatformError(f"o planejador falhou: {call.get('error')}")
        try:
            plan = planner.parse(call["text"])
        except planner.PlanError as exc:
            raise PlatformError(f"plano rejeitado na validação: {exc}") from None
        pid = self.store.x("INSERT INTO plans(user_id, prompt, plan, status, created) VALUES (?,?,?,?,?)",
                           (user_id, prompt, json.dumps(plan), "aguardando aprovação", time.time()))
        return {"plan_id": pid, "plan": plan, "planner": {k: call[k] for k in ("label", "latency_s", "cost_usd")},
                "levels": [[s["id"] for s in lv] for lv in planner.levels(plan["subtasks"])]}

    def execute_plan(self, user_id: int, plan_id: Any, req: dict[str, Any]) -> dict:
        self._macs_guard(user_id)
        with self._budget_scope():
            return self._execute_plan_impl(user_id, plan_id, req)

    def _execute_plan_impl(self, user_id: int, plan_id: Any, req: dict[str, Any]) -> dict:
        try:
            pid = int(plan_id)
        except (TypeError, ValueError):
            raise PlatformError("plano não encontrado") from None
        r = self.store.q("SELECT * FROM plans WHERE id=? AND user_id=?", (pid, user_id))
        if not r:
            raise PlatformError("plano não encontrado")
        if r[0]["status"] != "aguardando aprovação":
            raise PlatformError(f"plano já está '{r[0]['status']}'")
        try:  # o usuário pode editar o plano antes de aprovar; a edição passa pela mesma validação
            plan = planner.validate(req["plan"]) if req.get("plan") else json.loads(r[0]["plan"])
        except planner.PlanError as exc:
            raise PlatformError(str(exc)) from None
        if req.get("targets"):
            pool = self._validate_targets(user_id, req["targets"])
        else:
            chosen = router.pick(self._route_any(user_id, req.get("auto") or {"strategy": "balanced"})["ranking"],
                                 min(len(plan["subtasks"]), 6))
            pool = self._validate_targets(user_id, [{"credential_id": c["credential_id"], "model": c["model"]} for c in chosen])
        if not pool:
            raise PlatformError("nenhum modelo elegível para executar o plano")
        n_calls = len(plan["subtasks"]) + 1
        self._check_budget(user_id, [(pool[i % len(pool)]["provider"], pool[i % len(pool)]["model"]) for i in range(n_calls)],
                           len(r[0]["prompt"]), int(req.get("max_tokens", 1024) or 1024), bool(req.get("confirm_unknown_cost")))
        self.store.x("UPDATE plans SET status='executando', plan=? WHERE id=?", (json.dumps(plan), pid))
        run_id = self.store.x("INSERT INTO runs(user_id, mode, prompt, status, created) VALUES (?,?,?,?,?)",
                              (user_id, "plan", r[0]["prompt"], "executando", time.time()))
        self._bind_job(run_id, req)
        outputs: dict[str, dict] = {}
        steps = []
        t0 = time.time()
        mt = int(req.get("max_tokens", 1024) or 1024)
        idx = {s["id"]: i for i, s in enumerate(plan["subtasks"])}
        from concurrent.futures import ThreadPoolExecutor
        for level in planner.levels(plan["subtasks"]):
            def do(s, i):
                t = dict(pool[i % len(pool)], role=s.get("role") or s["title"])
                deps = "\n\n".join(untrusted(f"subtarefa {d}", outputs[d]["text"]) for d in s["depends_on"]
                                   if outputs.get(d, {}).get("status") == "ok")
                p = (f"OBJETIVO GERAL:\n{r[0]['prompt']}\n\nSUA SUBTAREFA ({s['title']}):\n{s['instructions']}"
                     + (f"\n\nResultados das subtarefas de que você depende:\n{deps}" if deps else ""))
                return s["id"], self._call(user_id, run_id, f"subtarefa {s['id']} · {s['title']}", t, self._role_system(t), p, mt)
            with ThreadPoolExecutor(max_workers=len(level)) as ex:
                for sid, res in ex.map(fence.bind(lambda s: do(s, idx[s["id"]])), level):
                    outputs[sid] = res
                    steps.append(res)
        cons_t = pool[0]
        ok = [s for s in steps if s["status"] == "ok"]
        cp = (f"OBJETIVO:\n{r[0]['prompt']}\n\nResultados das subtarefas:\n"
              + "\n\n".join(untrusted(s["step"], s["text"]) for s in ok)
              + "\n\nIntegre os resultados numa entrega única. Seções: ENTREGA; LACUNAS (subtarefas que falharam ou "
                "ficaram incompletas); INCERTEZAS.")
        consolidated = self._call(user_id, run_id, "consolidação", dict(cons_t, role="consolidador"), self._role_system(cons_t), cp, mt)
        calls = steps + [consolidated]
        known = [c["cost_usd"] for c in calls if c.get("cost_usd") is not None]
        result = {"run_id": run_id, "mode": "plan", "plan_id": pid, "plan": plan, "steps": steps, "reviews": [],
                  "comparison": None, "consolidated": consolidated, "team": None, "estimate": None,
                  "failed_subtasks": [s["step"] for s in steps if s["status"] != "ok"],
                  "cost": {"known_usd": round(sum(known), 6), "calls_without_cost": sum(1 for c in calls if c.get("cost_usd") is None),
                           "note": "custo calculado com tokens do provedor × preço cadastrado; não é a fatura"},
                  "elapsed_s": round(time.time() - t0, 3)}
        status = "cancelada" if any(c["status"] == "cancelled" for c in calls) else ("concluída" if ok else "falhou")
        self.store.x("UPDATE runs SET status=?, result=?, finished=?, cost_est=? WHERE id=?",
                     (status, json.dumps(result, ensure_ascii=False), time.time(), result["cost"]["known_usd"], run_id))
        self.store.x("UPDATE plans SET status=?, run_id=? WHERE id=?", (status, run_id, pid))
        return result | {"status": status}

    def plan_and_execute(self, user_id: int, req: dict) -> dict:
        prop = self.propose_plan(user_id, req)
        return self.execute_plan(user_id, prop["plan_id"], req)

    def submit_plan(self, user_id: int, plan_id: Any, req: dict) -> dict:
        clean = {k: v for k, v in (req or {}).items() if k != "_job"}
        return self.submit(user_id, "plan", lambda job: self.execute_plan(user_id, plan_id, dict(clean, _job=job)))

    def plans(self, user_id: int) -> list[dict]:
        return [r | {"plan": json.loads(r["plan"])} for r in
                self.store.q("SELECT * FROM plans WHERE user_id=? ORDER BY id DESC LIMIT 50", (user_id,))]

    # -- workflows ---------------------------------------------------------------------------------
    def save_workflow(self, user_id: int, name: Any, spec: Any, wf_id: Any = None) -> dict:
        if not isinstance(name, str) or not LABEL_RE.match(name):
            raise PlatformError("nome do workflow: 1–60 caracteres simples")
        try:
            clean = workflows.validate(spec)
        except workflows.WorkflowError as exc:
            raise PlatformError(str(exc)) from None
        for st in clean["steps"]:
            if st["type"] == "model" and st["target"] != "auto":
                self._validate_targets(user_id, [st["target"]])
        now = time.time()
        if wf_id in (None, ""):
            if len(self.workflows(user_id)) >= MAX_WORKFLOWS:
                raise PlatformError(f"limite de {MAX_WORKFLOWS} workflows")
            wf_id = self.store.x("INSERT INTO workflows(user_id, name, spec, created, updated) VALUES (?,?,?,?,?)",
                                 (user_id, name, json.dumps(clean), now, now))
        else:
            self.workflow(user_id, wf_id)
            self.store.x("UPDATE workflows SET name=?, spec=?, updated=? WHERE id=? AND user_id=?",
                         (name, json.dumps(clean), now, int(wf_id), user_id))
        return self.workflow(user_id, wf_id)

    def workflow(self, user_id: int, wf_id: Any) -> dict:
        try:
            w = int(wf_id)
        except (TypeError, ValueError):
            raise PlatformError("workflow não encontrado") from None
        r = self.store.q("SELECT * FROM workflows WHERE id=? AND user_id=?", (w, user_id))
        if not r:
            raise PlatformError("workflow não encontrado")
        return r[0] | {"spec": json.loads(r[0]["spec"])}

    def workflows(self, user_id: int) -> list[dict]:
        return [r | {"spec": json.loads(r["spec"])} for r in
                self.store.q("SELECT * FROM workflows WHERE user_id=? ORDER BY id", (user_id,))]

    def duplicate_workflow(self, user_id: int, wf_id: Any) -> dict:
        w = self.workflow(user_id, wf_id)
        return self.save_workflow(user_id, (w["name"][:52] + " (cópia)"), w["spec"])

    def delete_workflow(self, user_id: int, wf_id: Any) -> None:
        w = self.workflow(user_id, wf_id)
        self.store.x("DELETE FROM workflows WHERE id=? AND user_id=?", (w["id"], user_id))

    def start_workflow(self, user_id: int, wf_id: Any, inp: Any, opts: dict | None = None) -> dict:
        self._macs_guard(user_id)
        w = self.workflow(user_id, wf_id)
        if not isinstance(inp, str) or not inp.strip() or len(inp) > 20000:
            raise PlatformError("entrada: 1 a 20000 caracteres")
        state = {"pos": 0, "outputs": {}, "log": [], "executed": 0, "opts": opts or {}, "spec": w["spec"]}
        rid = self.store.x("INSERT INTO wf_runs(user_id, workflow_id, input, state, status, created, updated) VALUES (?,?,?,?,?,?,?)",
                           (user_id, w["id"], inp, json.dumps(state), "executando", time.time(), time.time()))
        if (opts or {}).get("background"):
            job = self.submit(user_id, "workflow", lambda j: self._advance(user_id, rid, j))
            return self.wf_run(user_id, rid) | {"job_id": job["id"]}
        return self._advance(user_id, rid)

    def resume_workflow(self, user_id: int, rid: Any, background: bool = False) -> dict:
        """Retoma uma execução interrompida (ex.: processo reiniciado). A troca de estado é atômica: duas
        retomadas simultâneas não executam a mesma etapa duas vezes. A etapa que estava em andamento no
        momento da interrupção é executada de novo (o provedor pode ter cobrado a tentativa anterior)."""
        run = self.wf_run(user_id, rid)
        n = self.store.xc("UPDATE wf_runs SET status='executando', updated=? WHERE id=? AND user_id=? AND status='interrompida'",
                          (time.time(), run["id"], user_id))
        if n != 1:
            raise PlatformError(f"execução está '{run['status']}', não pode ser retomada")
        if background:
            job = self.submit(user_id, "workflow", lambda j: self._advance(user_id, run["id"], j))
            return self.wf_run(user_id, run["id"]) | {"job_id": job["id"]}
        return self._advance(user_id, run["id"])

    def wf_run(self, user_id: int, rid: Any) -> dict:
        try:
            r_id = int(rid)
        except (TypeError, ValueError):
            raise PlatformError("execução de workflow não encontrada") from None
        r = self.store.q("SELECT * FROM wf_runs WHERE id=? AND user_id=?", (r_id, user_id))
        if not r:
            raise PlatformError("execução de workflow não encontrada")
        st = json.loads(r[0]["state"])
        return {"id": r_id, "workflow_id": r[0]["workflow_id"], "status": r[0]["status"], "input": r[0]["input"],
                "log": st["log"], "outputs": st["outputs"], "executed": st["executed"], "created": r[0]["created"],
                "waiting": st.get("waiting")}

    def wf_runs(self, user_id: int) -> list[dict]:
        return [self.wf_run(user_id, r["id"]) for r in
                self.store.q("SELECT id FROM wf_runs WHERE user_id=? ORDER BY id DESC LIMIT 50", (user_id,))]

    def decide_workflow(self, user_id: int, rid: Any, decision: str) -> dict:
        run = self.wf_run(user_id, rid)
        if run["status"] != "aguardando aprovação":
            raise PlatformError(f"execução está '{run['status']}', não aguarda aprovação")
        r = self.store.q("SELECT state FROM wf_runs WHERE id=?", (run["id"],))[0]
        st = json.loads(r["state"])
        if "waiting" not in st:  # outra decisão chegou entre a verificação acima e esta leitura
            raise PlatformError("esta aprovação já foi decidida")
        if decision == "approve":
            st["log"].append({"step": st["waiting"], "type": "approval", "result": "aprovado pelo usuário", "t": time.time()})
            st["pos"] += 1
            st.pop("waiting", None)
            # compara-e-troca: duas aprovações simultâneas (dois cliques, duas abas) não podem avançar duas vezes
            n = self.store.xc("UPDATE wf_runs SET state=?, status='executando', updated=? WHERE id=? AND user_id=? "
                              "AND status='aguardando aprovação'", (json.dumps(st), time.time(), run["id"], user_id))
            if n != 1:
                raise PlatformError("esta aprovação já foi decidida")
            return self._advance(user_id, run["id"])
        if decision in ("reject", "cancel"):
            st["log"].append({"step": st.get("waiting"), "type": "approval",
                              "result": "rejeitado" if decision == "reject" else "cancelado", "t": time.time()})
            if self.store.xc("UPDATE wf_runs SET state=?, status=?, updated=? WHERE id=? AND user_id=? "
                             "AND status='aguardando aprovação'",
                             (json.dumps(st), "rejeitada" if decision == "reject" else "cancelada", time.time(), run["id"],
                              user_id)) != 1:
                raise PlatformError("esta aprovação já foi decidida")
            return self.wf_run(user_id, run["id"])
        raise PlatformError("decisão deve ser approve, reject ou cancel")

    def _advance(self, user_id: int, rid: int, job: Any = None) -> dict:
        row = self.store.q("SELECT * FROM wf_runs WHERE id=?", (rid,))[0]
        st = json.loads(row["state"])
        spec = st["spec"]
        steps, idx = spec["steps"], {s["id"]: i for i, s in enumerate(spec["steps"])}
        status = "executando"
        run_id = self.store.x("INSERT INTO runs(user_id, mode, prompt, status, created) VALUES (?,?,?,?,?)",
                              (user_id, "workflow", row["input"][:20000], "executando", time.time()))
        self._bind_job(run_id, {"_job": job})
        while True:
            # estado persistido a cada etapa: uma queda do processo perde no máximo a etapa em andamento
            self.store.x("UPDATE wf_runs SET state=?, updated=? WHERE id=?", (json.dumps(st), time.time(), rid))
            if job is not None and job.cancel.is_set():
                status = "cancelada"
                st["log"].append({"step": None, "type": "cancel", "result": "cancelado pelo usuário", "t": time.time()})
                break
            if st["pos"] >= len(steps):
                status = "concluída"
                break
            if st["executed"] >= spec["max_steps"]:
                status = "interrompida (limite de etapas)"
                st["log"].append({"step": None, "type": "limit", "result": f"max_steps={spec['max_steps']} atingido",
                                  "t": time.time()})
                break
            s = steps[st["pos"]]
            st["executed"] += 1
            nxt = idx[s["next"]] if s.get("next") and s["next"] != "end" else (len(steps) if s.get("next") == "end" else st["pos"] + 1)
            if s["type"] == "end":
                status = "concluída"
                break
            if s["type"] == "approval":
                status = "aguardando aprovação"
                st["waiting"] = s["id"]
                st["log"].append({"step": s["id"], "type": "approval", "result": f"aguardando: {s['message']}", "t": time.time()})
                break
            if s["type"] == "condition":
                ok = workflows.check(s["check"], {k: v.get("text", "") for k, v in st["outputs"].items()})
                dest = s["then"] if ok else s["else"]
                st["log"].append({"step": s["id"], "type": "condition", "result": f"{'verdadeiro' if ok else 'falso'} → {dest or 'seguinte'}",
                                  "t": time.time()})
                st["pos"] = len(steps) if dest == "end" else (idx[dest] if dest else st["pos"] + 1)
                continue
            # etapa de modelo
            target = s["target"]
            if target == "auto":
                chosen = router.pick(self._route_any(user_id, st["opts"].get("auto") or {"strategy": "balanced"})["ranking"], 1)
                if not chosen:
                    status = "falhou"
                    st["log"].append({"step": s["id"], "type": "model", "result": "nenhum modelo elegível", "t": time.time()})
                    break
                target = {"credential_id": chosen[0]["credential_id"], "model": chosen[0]["model"]}
            scope = self._budget_scope()
            scope.__enter__()  # reserva da etapa liberada logo após a chamada (finally abaixo)
            try:
                t = self._validate_targets(user_id, [dict(target, role=s.get("role"))])[0]
                self._check_budget(user_id, [(t["provider"], t["model"])], len(row["input"]), 1024,
                                   bool(st["opts"].get("confirm_unknown_cost")))
            except PlatformError as exc:  # inclui NeedsConfirmation
                scope.__exit__(None, None, None)
                status = "falhou"
                st["log"].append({"step": s["id"], "type": "model", "result": f"bloqueado: {exc}", "t": time.time()})
                break
            try:
                prompt = workflows.render(s["prompt"], row["input"], {k: v.get("text", "") for k, v in st["outputs"].items()}, untrusted)
                res = self._call(user_id, run_id, f"workflow · {s['id']}", t, self._role_system(t), prompt, 1024)
            finally:
                scope.__exit__(None, None, None)
            st["outputs"][s["id"]] = {"text": res.get("text", ""), "status": res["status"], "label": res["label"],
                                      "call_id": res["call_id"], "cost_usd": res.get("cost_usd")}
            st["log"].append({"step": s["id"], "type": "model", "result": res["status"], "label": res["label"],
                              "latency_s": res["latency_s"], "t": time.time()})
            if res["status"] != "ok":
                status = "cancelada" if res["status"] == "cancelled" else "falhou"
                break
            st["pos"] = nxt
        self.store.x("UPDATE runs SET status=?, finished=?, result=? WHERE id=?",
                     ("concluída" if status == "concluída" else status, time.time(),
                      json.dumps({"workflow_run": rid, "log": st["log"]}, ensure_ascii=False), run_id))
        self.store.x("UPDATE wf_runs SET state=?, status=?, updated=? WHERE id=?", (json.dumps(st), status, time.time(), rid))
        return self.wf_run(user_id, rid)
