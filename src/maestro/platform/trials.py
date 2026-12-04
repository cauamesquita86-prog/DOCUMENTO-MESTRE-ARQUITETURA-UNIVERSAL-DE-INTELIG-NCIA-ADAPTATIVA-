"""Demonstração gratuita com tempo limitado para potenciais clientes.

Reaproveita contas, sessões, limitador e auditoria da plataforma (nada de autenticação paralela):

* o DONO (conta comum) prepara um *pacote de demonstração* para uma organização e gera um convite de uso único;
* o convite vira uma conta DESCARTÁVEL (plano ``trial``): o isolamento entre clientes é o mesmo filtro por ``user_id``
  de toda a plataforma; o relógio começa no resgate (duração configurável, 5–120 min; ex.: 20–50);
* a conta de demonstração só alcança rotas permitidas (lista fechada), tem teto de operações, não cadastra chaves,
  não faz chamadas pagas e não exporta dados;
* ao fim do tempo, toda rota responde com a oferta de conversão; os dados da demonstração são apagados após a carência.

Regra de honestidade: cada item do pacote declara sua natureza. "fato", "declaração" e "medido" exigem fonte; benefícios
só podem ser "estimado", "simulado" ou "medido"; o que é simulado é sempre mostrado como SIMULADO.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import time
from typing import Any

from .orchestrator import PlatformError

MIN_MINUTES, MAX_MINUTES = 5, 120
MAX_OPS = 500
INVITE_TTL = 7 * 86400
GRACE_S = 3600            # depois do fim, a tela de conversão continua acessível por 1 h; depois os dados somem
MAX_ACTIVE_PER_OWNER = 20
KINDS = ("problema", "causa", "solução", "funcionalidade", "resultado", "benefício", "risco", "limitação")
STATUSES = ("fato", "declaração", "inferência", "hipótese", "simulado", "estimado", "medido", "desconhecido")
NEEDS_SOURCE = {"fato", "declaração", "medido"}
BENEFIT_OK = {"estimado", "simulado", "medido"}

# rotas que a conta de demonstração pode usar (método, regex). Todo o resto: 403.
ALLOWED = [("GET", r"/api/me"), ("GET", r"/api/trial/demo"), ("GET", r"/api/projects"),
           ("GET", r"/api/projects/\d{1,12}/memories"), ("POST", r"/api/projects"),
           ("POST", r"/api/projects/\d{1,12}/memories")]


def _h(tok: str) -> str:
    return hashlib.sha256(tok.encode()).hexdigest()


def _text(v, field: str, limit: int, required: bool = True) -> str:
    s = str(v or "").strip()
    if required and not s:
        raise PlatformError(f"{field}: obrigatório")
    if len(s) > limit:
        raise PlatformError(f"{field}: no máximo {limit} caracteres")
    return s


def validate_package(pkg: Any) -> dict:
    """Valida o pacote de demonstração e impõe a regra de honestidade."""
    if not isinstance(pkg, dict):
        raise PlatformError("pacote inválido: envie um objeto JSON")
    items = pkg.get("items")
    if not isinstance(items, list) or not 1 <= len(items) <= 100:
        raise PlatformError("pacote: informe de 1 a 100 itens")
    out_items = []
    for i, it in enumerate(items, 1):
        if not isinstance(it, dict):
            raise PlatformError(f"item {i}: inválido")
        kind, status = str(it.get("kind", "")), str(it.get("status", ""))
        if kind not in KINDS:
            raise PlatformError(f"item {i}: tipo deve ser um de {', '.join(KINDS)}")
        if status not in STATUSES:
            raise PlatformError(f"item {i}: natureza deve ser uma de {', '.join(STATUSES)}")
        source = _text(it.get("source"), f"item {i}: fonte", 500, required=False)
        if status in NEEDS_SOURCE and not source:
            raise PlatformError(f"item {i}: '{status}' exige fonte")
        if kind == "benefício" and status not in BENEFIT_OK:
            raise PlatformError(f"item {i}: benefício só pode ser estimado, simulado ou medido (não '{status}')")
        out_items.append({"kind": kind, "status": status, "text": _text(it.get("text"), f"item {i}: texto", 2000),
                          "source": source or None})
    offer = pkg.get("offer") or {}
    if not isinstance(offer, dict):
        raise PlatformError("oferta inválida")
    exp = offer.get("expansions") or []
    if not isinstance(exp, list) or len(exp) > 30:
        raise PlatformError("oferta: no máximo 30 expansões")
    return {"title": _text(pkg.get("title"), "título", 200), "summary": _text(pkg.get("summary"), "resumo", 4000, False),
            "items": out_items,
            "offer": {"text": _text(offer.get("text"), "oferta", 4000, False),
                      "expansions": [_text(x, "expansão", 300) for x in exp],
                      "contact": _text(offer.get("contact"), "contato", 300, False)}}


class Trials:
    def __init__(self, platform):
        self.p = platform
        self.s = platform.store

    # -- dono ---------------------------------------------------------------------------------------------------
    def create(self, owner: int, organization, minutes, max_ops, package) -> dict:
        if self.is_trial_user(owner):
            raise PlatformError("contas de demonstração não criam demonstrações")
        self.purge()
        org = _text(organization, "organização", 200)
        try:
            minutes, max_ops = int(minutes), int(max_ops if max_ops is not None else 60)
        except (TypeError, ValueError):
            raise PlatformError("duração e teto de operações devem ser números inteiros") from None
        if not MIN_MINUTES <= minutes <= MAX_MINUTES:
            raise PlatformError(f"duração entre {MIN_MINUTES} e {MAX_MINUTES} minutos")
        if not 1 <= max_ops <= MAX_OPS:
            raise PlatformError(f"teto de operações entre 1 e {MAX_OPS}")
        pkg = validate_package(package)
        active = self.s.q("SELECT COUNT(*) AS n FROM trials WHERE owner_id=? AND status IN ('convite','ativa')", (owner,))[0]["n"]
        if active >= MAX_ACTIVE_PER_OWNER:
            raise PlatformError(f"no máximo {MAX_ACTIVE_PER_OWNER} demonstrações abertas por conta")
        tok, now = secrets.token_urlsafe(24), time.time()
        tid = self.s.x("INSERT INTO trials(owner_id, organization, minutes, max_ops, package, token_hash, status, created, "
                       "invite_expires, ops_used) VALUES (?,?,?,?,?,?,'convite',?,?,0)",
                       (owner, org, minutes, max_ops, json.dumps(pkg, ensure_ascii=False), _h(tok), now, now + INVITE_TTL))
        self.s.audit(owner, "trial.create", {"trial": tid, "organization": org, "minutes": minutes})
        return {"trial": self.view(owner, tid), "invite": tok}  # o convite só é mostrado agora (guardamos só o hash)

    def list(self, owner: int) -> list[dict]:
        self.purge()
        return [self._public(r) for r in self.s.q("SELECT * FROM trials WHERE owner_id=? ORDER BY id DESC LIMIT 200", (owner,))]

    def view(self, owner: int, tid) -> dict:
        r = self.s.q("SELECT * FROM trials WHERE id=? AND owner_id=?", (int(tid), owner))
        if not r:
            raise PlatformError("demonstração não encontrada")
        return self._public(r[0])

    def revoke(self, owner: int, tid) -> dict:
        t = self.view(owner, tid)
        if t["status"] in ("convite", "ativa"):
            self._close(int(tid), "revogada")
            self.s.audit(owner, "trial.revoke", {"trial": int(tid)})
        return self.view(owner, tid)

    @staticmethod
    def _public(r) -> dict:
        return {"id": r["id"], "organization": r["organization"], "minutes": r["minutes"], "max_ops": r["max_ops"],
                "status": r["status"], "created": r["created"], "redeemed": r["redeemed"], "ends": r["ends"],
                "ops_used": r["ops_used"], "invite_expires": r["invite_expires"],
                "title": json.loads(r["package"])["title"]}

    # -- potencial cliente -------------------------------------------------------------------------------------
    def redeem(self, token) -> tuple[int, int]:
        """Convite → conta descartável. Devolve (user_id, segundos restantes). Uso único."""
        self.purge()
        tok = str(token or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{20,64}", tok):
            raise PlatformError("convite inválido")
        r = self.s.q("SELECT * FROM trials WHERE token_hash=?", (_h(tok),))
        now = time.time()
        if not r or r[0]["status"] != "convite" or r[0]["invite_expires"] < now:
            raise PlatformError("convite inválido, já usado ou expirado")
        t = r[0]
        # marca como usado ANTES de criar a conta: dois resgates simultâneos não abrem duas demonstrações
        n = self.s.xc("UPDATE trials SET status='ativa', redeemed=?, ends=? WHERE id=? AND status='convite'",
                     (now, now + t["minutes"] * 60, t["id"]))
        if n != 1:
            raise PlatformError("convite inválido, já usado ou expirado")
        uid = None
        try:
            uid = self.s.create_user(f"demo-{t['id']}-{secrets.token_hex(6)}@demo.invalid", secrets.token_urlsafe(32))
            self.s.x("UPDATE users SET plan='trial' WHERE id=?", (uid,))
            self.s.x("UPDATE trials SET demo_user=? WHERE id=?", (uid, t["id"]))
        except BaseException:
            # compensação: falha depois de marcar o convite não pode consumi-lo nem deixar conta órfã
            if uid is not None:
                self.s.delete_user(uid)
            self.s.xc("UPDATE trials SET status='convite', redeemed=NULL, ends=NULL, demo_user=NULL "
                      "WHERE id=? AND status='ativa'", (t["id"],))
            raise
        self.s.audit(t["owner_id"], "trial.redeem", {"trial": t["id"]})
        return uid, t["minutes"] * 60

    def is_trial_user(self, uid: int) -> bool:
        r = self.s.q("SELECT plan FROM users WHERE id=?", (uid,))
        return bool(r) and r[0]["plan"] == "trial"

    def _of(self, uid: int):
        r = self.s.q("SELECT * FROM trials WHERE demo_user=?", (uid,))
        return r[0] if r else None

    def gate(self, uid: int, method: str, path: str) -> tuple[int, dict] | None:
        """None = pode seguir. Senão (código HTTP, corpo). Chamado em TODA rota autenticada."""
        if not self.is_trial_user(uid):
            return None
        t = self._of(uid)
        now = time.time()
        if t is None or t["status"] not in ("ativa",) or (t["ends"] or 0) <= now:
            if t is not None and t["status"] == "ativa":
                self._close(t["id"], "encerrada", delete_user=False)
                t = self._of(uid)
            return 403, {"ok": False, "trial_ended": True, "error": "a demonstração terminou",
                         "conversion": self.conversion(t) if t else None}
        if not any(m == method and re.fullmatch(rx, path) for m, rx in ALLOWED):
            return 403, {"ok": False, "error": "recurso indisponível na demonstração gratuita"}
        if method == "POST":
            n = self.s.xc("UPDATE trials SET ops_used=ops_used+1 WHERE id=? AND ops_used < max_ops", (t["id"],))
            if n != 1:
                return 429, {"ok": False, "error": "limite de operações da demonstração atingido"}
        return None

    def demo(self, uid: int) -> dict:
        t = self._of(uid)
        if t is None:
            raise PlatformError("não é uma conta de demonstração")
        pkg = json.loads(t["package"])
        return {"organization": t["organization"], "title": pkg["title"], "summary": pkg["summary"], "items": pkg["items"],
                "ends": t["ends"], "remaining_s": max(0, int((t["ends"] or 0) - time.time())),
                "ops_used": t["ops_used"], "max_ops": t["max_ops"],
                "notice": "Itens marcados como SIMULADO ou ESTIMADO não são resultados medidos na sua operação."}

    def conversion(self, t) -> dict:
        pkg = json.loads(t["package"])
        delivered = [i for i in pkg["items"] if i["kind"] in ("funcionalidade", "solução")]
        proven = [i for i in pkg["items"] if i["kind"] == "benefício" and i["status"] == "medido"]
        return {"organization": t["organization"], "title": pkg["title"], "demonstrated": delivered,
                "benefits_measured": proven,
                "benefits_not_yet_measured": [i for i in pkg["items"] if i["kind"] == "benefício" and i["status"] != "medido"],
                "offer": pkg["offer"], "usage": {"ops_used": t["ops_used"], "minutes": t["minutes"]}}

    # -- encerramento e limpeza ----------------------------------------------------------------------------------
    def _close(self, tid: int, status: str, delete_user: bool = True) -> None:
        r = self.s.q("SELECT demo_user FROM trials WHERE id=?", (tid,))
        self.s.x("UPDATE trials SET status=?, ends=COALESCE(MIN(ends, ?), ?) WHERE id=?", (status, time.time(), time.time(), tid))
        if delete_user and r and r[0]["demo_user"]:
            self.s.delete_user(r[0]["demo_user"])
            self.s.x("UPDATE trials SET demo_user=NULL WHERE id=?", (tid,))

    def purge(self) -> None:
        """Encerra demonstrações vencidas, expira convites e apaga dados após a carência."""
        now = time.time()
        self.s.x("UPDATE trials SET status='expirada' WHERE status='convite' AND invite_expires < ?", (now,))
        for r in self.s.q("SELECT id FROM trials WHERE status='ativa' AND ends <= ?", (now,)):
            self._close(r["id"], "encerrada", delete_user=False)
        for r in self.s.q("SELECT id, demo_user FROM trials WHERE demo_user IS NOT NULL AND status != 'ativa' AND "
                          "COALESCE(ends, 0) + ? <= ?", (GRACE_S, now)):
            self.s.delete_user(r["demo_user"])
            self.s.x("UPDATE trials SET demo_user=NULL WHERE id=?", (r["id"],))
