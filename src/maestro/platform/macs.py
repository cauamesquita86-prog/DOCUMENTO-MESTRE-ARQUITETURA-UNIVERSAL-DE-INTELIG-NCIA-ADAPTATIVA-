"""MACS — Maestro Autonomy Control System.

Camada de governança entre a INTELIGÊNCIA (planejar, propor) e a EXECUÇÃO (ferramentas). Separação de papéis:

* ``Policy`` / ``decide``: o motor de permissões. Função pura de (perfil, operação, estado) → ALLOW | DENY |
  REQUIRE_APPROVAL, com o motivo. Nenhuma ferramenta roda sem passar por ele, e ele é consultado NO MOMENTO da
  execução (uma permissão revogada depois do plano deixa de valer).
* ``Macs``: persistência por usuário (perfil, aprovações, propostas, tarefas, kill switch, auditoria encadeada).
* ``interpret``: comandos do PROPRIETÁRIO em linguagem natural → mudanças estruturadas. Restringir aplica na hora;
  ampliar exige confirmação explícita. Texto ambíguo nunca amplia nada.
* ``plan`` / ``run_task``: decomposição determinística em etapas sobre ferramentas REAIS do MAESTRO, com
  dependências, tentativas limitadas, timeout, cancelamento, retomada e prevenção de execução duplicada.

Regras invariantes (não configuráveis por nenhum nível): o agente não altera permissões nem o próprio perfil, não
desativa auditoria, não contorna aprovações, e operações proibidas são negadas antes de qualquer outra regra.
Conteúdo externo (resultados de ferramentas, documentos, e-mails) é DADO: nunca chega a ``interpret`` nem a
``decide`` como instrução.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import threading
import time
import unicodedata
from dataclasses import dataclass
from typing import Any, Callable

from . import fence
from .orchestrator import PlatformError

ALLOW, DENY, REQUIRE_APPROVAL = "ALLOW", "DENY", "REQUIRE_APPROVAL"

LEVELS = {
    0: "observação",
    1: "assistido",
    2: "autonomia limitada",
    3: "autonomia avançada",
    4: "autonomia operacional",
}

# categoria → (nível mínimo para executar sem aprovação, aprovação padrão, aprovação obrigatória (não dispensável))
CATEGORIES: dict[str, tuple[int, bool, bool]] = {
    "read": (0, False, False),            # consultar dados próprios
    "analyze": (0, False, False),         # analisar, recomendar
    "write_internal": (0, False, False),  # organizar informação na memória do MAESTRO
    "prepare": (1, False, False),         # rascunhos e planos (sem efeito externo)
    "execute": (2, False, False),         # executar código/validação local autorizada
    "external_call": (2, False, False),   # chamada a serviço externo (pode ter custo)
    "modify_data": (2, True, False),      # alterar dados importantes
    "delete": (2, True, False),
    "send_external": (2, True, False),    # enviar mensagem para fora
    "publish": (2, True, False),
    "security_config": (2, True, True),
    "financial": (2, True, True),
    "purchase": (2, True, True),
    "irreversible": (2, True, True),
    "permissions_change": (99, True, True),  # o agente NUNCA altera permissões (ver decide)
}
SENSITIVE = {c for c, (_, d, _m) in CATEGORIES.items() if d}

DEFAULT_LIMITS = {"max_steps": 12, "max_attempts": 3, "step_timeout_s": 120, "ops_per_hour": 120, "max_task_s": 1800}
LIMIT_BOUNDS = {"max_steps": (1, 30), "max_attempts": (1, 5), "step_timeout_s": (1, 600), "ops_per_hour": (1, 2000),
                "max_task_s": (10, 7200)}
APPROVAL_TTL = 3600.0
APPROVAL_MAX_TTL = 24 * 3600.0
PROPOSAL_TTL = 900.0


class MacsError(PlatformError):
    """Pedido inválido ao MACS (mensagem segura para o usuário)."""


class Unavailable(Exception):
    """A ferramenta depende de uma integração externa que não existe ou não está configurada (P1, não é simulada)."""


class Transient(Exception):
    """Falha transitória recuperável (rede, timeout)."""


class PolicyViolation(PlatformError):
    """Tentativa de violar uma regra invariante (P0)."""


# -- ferramentas ---------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Tool:
    name: str
    category: str
    description: str
    handler: Callable[[Any, int, dict, dict], Any]  # (plataforma, user_id, args, resultados das dependências)
    integration: str = "interna"   # nome da integração externa, se houver
    real: bool = True              # False = sem conector (sempre Unavailable); nunca finge executar
    always_allowed: bool = False   # ferramenta puramente interna sem efeito (não precisa estar no perfil)


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", str(t).lower())
    return re.sub(r"\s+", " ", "".join(c for c in t if not unicodedata.combining(c))).strip()


# -- perfil --------------------------------------------------------------------------------------------------------
def default_profile() -> dict:
    return {
        "level": 1,
        "allow": [],          # categorias liberadas explicitamente (ainda sujeitas a nível e aprovação)
        "forbid": [],         # categorias proibidas (DENY sempre)
        "tools": {"memoria.buscar": ["*"], "mave.estado": ["*"], "email.preparar": ["*"]},
        "approval": {},       # categoria → "always" | "auto" (auto só vale para categorias não obrigatórias)
        "limits": dict(DEFAULT_LIMITS),
        "hours": None,        # {"start": "08:00", "end": "22:00", "utc_offset_min": -180} ou None
        "preferences": {"permanent": {}, "temporary": []},
        "version": 1,
    }


def validate_profile(p: Any) -> dict:
    """Normaliza e valida um perfil vindo do usuário (nunca confia em campos extras)."""
    if not isinstance(p, dict):
        raise MacsError("perfil inválido")
    out = default_profile()
    lvl = p.get("level", out["level"])
    if not isinstance(lvl, int) or isinstance(lvl, bool) or lvl not in LEVELS:
        raise MacsError("nível deve ser 0, 1, 2, 3 ou 4")
    out["level"] = lvl
    for k in ("allow", "forbid"):
        v = p.get(k, [])
        if not isinstance(v, list) or any(c not in CATEGORIES for c in v):
            raise MacsError(f"'{k}' deve listar categorias conhecidas: {', '.join(CATEGORIES)}")
        out[k] = sorted(set(v))
    if "permissions_change" in out["allow"]:
        raise MacsError("alterar permissões não pode ser delegado ao agente")
    tools = p.get("tools", out["tools"])
    if not isinstance(tools, dict):
        raise MacsError("'tools' deve mapear ferramenta → escopos")
    out["tools"] = {}
    for name, scopes in tools.items():
        if name not in TOOLS:
            raise MacsError(f"ferramenta desconhecida: {name}")
        if not isinstance(scopes, list) or not scopes or not all(isinstance(s, str) and re.fullmatch(r"\*|[a-z]+:[\w.-]{1,80}", s)
                                                                  for s in scopes):
            raise MacsError(f"escopos inválidos para {name} (use '*' ou 'projeto:<id>')")
        out["tools"][name] = sorted(set(scopes))
    ap = p.get("approval", {})
    if not isinstance(ap, dict) or any(c not in CATEGORIES or v not in ("always", "auto") for c, v in ap.items()):
        raise MacsError("'approval' deve mapear categoria → 'always' ou 'auto'")
    for c, v in ap.items():
        if v == "auto" and CATEGORIES[c][2]:
            raise MacsError(f"a aprovação de '{c}' é obrigatória e não pode ser dispensada")
    out["approval"] = dict(ap)
    lim = p.get("limits", {})
    if not isinstance(lim, dict):
        raise MacsError("'limits' inválido")
    for k, v in lim.items():
        if k not in LIMIT_BOUNDS or not isinstance(v, (int, float)) or isinstance(v, bool):
            raise MacsError(f"limite desconhecido ou inválido: {k}")
        lo, hi = LIMIT_BOUNDS[k]
        if not lo <= v <= hi:
            raise MacsError(f"{k} deve estar entre {lo} e {hi}")
        out["limits"][k] = v
    h = p.get("hours")
    if h is not None:
        if (not isinstance(h, dict) or not all(isinstance(h.get(k), str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", h[k])
                                               for k in ("start", "end"))
                or not isinstance(h.get("utc_offset_min", 0), int) or not -840 <= h.get("utc_offset_min", 0) <= 840):
            raise MacsError("'hours' deve ser {start: 'HH:MM', end: 'HH:MM', utc_offset_min: int}")
        out["hours"] = {"start": h["start"], "end": h["end"], "utc_offset_min": h.get("utc_offset_min", 0)}
    prefs = p.get("preferences", out["preferences"])
    if not isinstance(prefs, dict):
        raise MacsError("'preferences' inválido")
    perm = prefs.get("permanent", {})
    temp = prefs.get("temporary", [])
    if (not isinstance(perm, dict) or len(perm) > 30 or any(not isinstance(k, str) or not isinstance(v, str) or len(k) > 40
                                                            or len(v) > 300 for k, v in perm.items())):
        raise MacsError("preferências permanentes: até 30 pares texto→texto")
    if (not isinstance(temp, list) or len(temp) > 30
            or any(not isinstance(t, dict) or not isinstance(t.get("text"), str) or len(t["text"]) > 300
                   or not isinstance(t.get("expires"), (int, float)) for t in temp)):
        raise MacsError("preferências temporárias: lista de {text, expires}")
    out["preferences"] = {"permanent": dict(perm), "temporary": [{"text": t["text"], "expires": float(t["expires"])}
                                                                  for t in temp]}
    out["version"] = int(p.get("version", 1)) if isinstance(p.get("version", 1), int) else 1
    return out


def _in_hours(h: dict | None, now: float) -> bool:
    if not h:
        return True
    m = int(((now + h["utc_offset_min"] * 60) % 86400) // 60)
    s = int(h["start"][:2]) * 60 + int(h["start"][3:])
    e = int(h["end"][:2]) * 60 + int(h["end"][3:])
    return s <= m < e if s <= e else (m >= s or m < e)


def _scope_ok(granted: list[str], resource: str) -> bool:
    return "*" in granted or resource in granted


# -- motor de permissões -------------------------------------------------------------------------------------------
@dataclass
class Request:
    user_id: int
    agent: str           # quem pede: "owner" (ação direta do proprietário) ou "agent:<id>" (o MAESTRO autônomo)
    tool: str
    resource: str        # ex.: "projeto:3" ou "*"
    args_hash: str = ""
    task_level_needed: int = 0   # nível exigido pelo contexto (ex.: sequência autônoma de etapas = 3)


@dataclass
class Decision:
    effect: str
    reason: str
    category: str = ""

    def as_dict(self) -> dict:
        return {"effect": self.effect, "reason": self.reason, "category": self.category}


def decide(profile: dict, req: Request, *, halted: bool, ops_last_hour: int, now: float) -> Decision:
    """Avalia UMA operação. Ordem: invariantes e proibições primeiro; a aprovação vem por último e só para o que já
    seria permitido. Sem efeitos colaterais: quem chama registra e consome aprovações."""
    tool = TOOLS.get(req.tool)
    if tool is None:
        return Decision(DENY, f"ferramenta desconhecida: {req.tool}")
    cat = tool.category
    if halted:
        return Decision(DENY, "interrupção de emergência ativa (kill switch)", cat)
    if cat == "permissions_change" and req.agent != "owner":
        return Decision(DENY, "o agente não pode alterar permissões nem o próprio perfil", cat)
    if cat in profile["forbid"]:
        return Decision(DENY, f"categoria '{cat}' proibida pelo proprietário", cat)
    if not tool.always_allowed:
        granted = profile["tools"].get(req.tool)
        if granted is None:
            return Decision(DENY, f"ferramenta '{req.tool}' não autorizada no perfil", cat)
        if not _scope_ok(granted, req.resource):
            return Decision(DENY, f"recurso '{req.resource}' fora do escopo autorizado ({', '.join(granted)})", cat)
    if not _in_hours(profile.get("hours"), now):
        return Decision(DENY, "fora do horário de operação definido", cat)
    if ops_last_hour >= profile["limits"]["ops_per_hour"]:
        return Decision(DENY, f"limite de {profile['limits']['ops_per_hour']} operações por hora atingido", cat)
    level, (min_level, default_ap, mandatory) = profile["level"], CATEGORIES[cat]
    needed = max(min_level, req.task_level_needed if min_level >= 2 else 0)
    if level == 0 and min_level >= 1:
        return Decision(DENY, "nível 0 (observação): só pesquisa, análise e memória interna", cat)
    if mandatory or profile["approval"].get(cat) == "always" or (default_ap and profile["approval"].get(cat) != "auto"):
        return Decision(REQUIRE_APPROVAL, f"'{cat}' exige aprovação explícita para esta operação", cat)
    if level < needed:
        return Decision(REQUIRE_APPROVAL, f"nível {level} ({LEVELS[level]}) exige aprovação para '{cat}'"
                        + (" em sequência autônoma" if needed > min_level else ""), cat)
    return Decision(ALLOW, f"permitido no nível {level} ({LEVELS[level]})", cat)


def args_hash(tool: str, resource: str, args: dict) -> str:
    return hashlib.sha256(json.dumps([tool, resource, args], sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


# -- ferramentas reais do MAESTRO ----------------------------------------------------------------------------------
def _project_arg(args: dict) -> int:
    try:
        return int(args["project_id"])
    except (KeyError, TypeError, ValueError):
        raise MacsError("etapa sem project_id válido") from None


def _t_mem_search(m, uid, args, deps):
    from . import memory as mem
    items = m.memories(uid, _project_arg(args))
    hits = mem.retrieve(items, str(args.get("query", ""))[:500], k=int(args.get("k", 5)))
    return {"items": [{"id": h["id"], "text": h["text"][:500]} for h in hits]}


def _t_mem_note(m, uid, args, deps):
    return m.add_memory(uid, _project_arg(args), str(args.get("text", ""))[:4000], source="MACS (agente)")


def _t_mave_state(m, uid, args, deps):
    ov = m.mave_overview(uid)
    return {"projects": [{k: p.get(k) for k in ("id", "name", "status", "run", "counts")} for p in ov["projects"]][:20],
            "alerts": ov["alerts"][:20]}


def _t_mave_validate(m, uid, args, deps):
    pid = _project_arg(args)
    r = m.mave_start(uid, pid, str(args.get("objective", "auditoria"))[:40])
    rid, end = r["run_id"], time.time() + float(args.get("wait_s", 300))
    while time.time() < end:
        fence.check("espera da validação MAVE")
        d = m.mave_run_detail(uid, rid)
        if d["status"] not in ("na fila", "executando"):
            rep = d.get("report") or {}
            return {"run_id": rid, "status": d["status"],
                    "issues": [{k: i.get(k) for k in ("severity", "title", "finding") if k in i} for i in rep.get("issues", [])][:30]}
        time.sleep(0.3)
    raise Transient(f"validação MAVE {rid} não terminou no prazo")


def _t_report(m, uid, args, deps):
    from .orchestrator import untrusted
    parts = [f"# Relatório — {str(args.get('title', 'tarefa'))[:120]}"]
    for sid, res in deps.items():
        parts.append(f"## Etapa {sid}\n" + untrusted(f"etapa {sid}", json.dumps(res, ensure_ascii=False)[:6000]))
    return {"report": "\n\n".join(parts)}


def _t_email_draft(m, uid, args, deps):
    to, subject, body = (str(args.get(k, ""))[:n] for k, n in (("to", 200), ("subject", 200), ("body", 8000)))
    return {"draft": {"to": to, "subject": subject, "body": body}, "sent": False,
            "note": "rascunho apenas; nada foi enviado"}


def _t_email_send(m, uid, args, deps):
    raise Unavailable("nenhum conector de e-mail está configurado no MAESTRO; o envio não foi feito")


def _t_github(m, uid, args, deps):
    raise Unavailable("não há conector GitHub no MAESTRO; cadastre o repositório como projeto MAVE (fonte git)")


def _t_llm(m, uid, args, deps):
    prompt = str(args.get("prompt", ""))[:8000]
    r = m.run(uid, {"mode": "auto", "prompt": prompt, "max_tokens": int(args.get("max_tokens", 512)),
                    "auto": {"strategy": str(args.get("strategy", "balanced")), "n": 1}})
    outs = [o.get("text") or o.get("output") or "" for o in (r.get("outputs") or r.get("results") or []) if isinstance(o, dict)]
    return {"run_id": r.get("id") or r.get("run_id"), "status": r.get("status"), "text": (outs[0] if outs else "")[:8000]}


def _t_mem_delete(m, uid, args, deps):
    m.delete_memory(uid, args.get("memory_id"))
    return {"deleted": args.get("memory_id")}


def _t_disc_ingest(m, uid, args, deps):
    return m.discovery_ingest(uid, args.get("records"), str(args.get("label", "agente"))[:40])


def _t_disc_query(m, uid, args, deps):
    rows = m.discovery_findings(uid, include_fixture=False, limit=int(args.get("k", 20)))
    # dado de terceiros: marcado como não confiável para qualquer modelo que o receba
    return {"untrusted_data": True, "findings": [{k: r.get(k) for k in ("organization", "problem", "categories",
                                                                         "relevance", "stale", "origin")} for r in rows]}


TOOLS: dict[str, Tool] = {t.name: t for t in [
    Tool("memoria.buscar", "read", "busca na memória de um projeto", _t_mem_search),
    Tool("memoria.anotar", "write_internal", "anota um item na memória de um projeto", _t_mem_note),
    Tool("memoria.apagar", "delete", "apaga um item da memória", _t_mem_delete),
    Tool("mave.estado", "read", "lista projetos MAVE e o último resultado", _t_mave_state),
    Tool("mave.validar", "execute", "roda uma validação MAVE num projeto cadastrado", _t_mave_validate, "MAVE (local)"),
    Tool("relatorio.gerar", "prepare", "monta um relatório com os resultados das etapas", _t_report, always_allowed=True),
    Tool("email.preparar", "prepare", "prepara um rascunho de e-mail (não envia)", _t_email_draft),
    Tool("email.enviar", "send_external", "envia e-mail", _t_email_send, "e-mail", real=False),
    Tool("github.analisar", "read", "lê repositórios no GitHub", _t_github, "GitHub", real=False),
    Tool("descoberta.processar", "write_internal", "processa registros do usuário no motor de descoberta", _t_disc_ingest),
    Tool("descoberta.consultar", "read", "lista achados do motor de descoberta (dados do usuário)", _t_disc_query),
    Tool("llm.consultar", "external_call", "consulta um modelo pelas credenciais BYOK do usuário", _t_llm, "provedores BYOK"),
]}


# -- interpretação de comandos do proprietário ---------------------------------------------------------------------
_NEG = r"(?:nao|nunca|jamais|sem|never|don'?t|do not)\b"


def _negated_before(text: str, pos: int) -> bool:
    window = text[max(0, pos - 30):pos]
    return re.search(_NEG + r"[\w\s]{0,20}$", window) is not None


def interpret(text: str, profile: dict, source: str) -> dict:
    """Converte um comando em mudanças. Só aceita a fonte 'owner': conteúdo externo nunca configura o MACS.

    Devolve {"restrict": [...], "expand": [...], "preferences": [...], "ambiguities": [...], "halt": bool}.
    Cada mudança é {"op": ..., ...}. Nada é aplicado aqui."""
    if source != "owner":
        raise PolicyViolation("comandos de configuração só são aceitos do proprietário (fonte externa recusada)")
    if not isinstance(text, str) or not text.strip() or len(text) > 2000:
        raise MacsError("comando vazio ou longo demais (até 2000 caracteres)")
    t = _norm(text)
    out: dict[str, Any] = {"restrict": [], "expand": [], "preferences": [], "ambiguities": [], "halt": False}

    def restrict(**c):
        out["restrict"].append(c)

    def expand(**c):
        out["expand"].append(c)

    if re.search(r"\b(pare tudo|pare agora|parar tudo|emergencia|kill switch|interromp\w* tudo|stop everything)\b", t):
        out["halt"] = True
    if re.search(r"\b(nao|nunca|jamais)\b[\w\s,]{0,40}\b(exclu|apag|delet|remov)", t) or "never delete" in t:
        restrict(op="forbid", category="delete")
    if re.search(r"\b(nao|nunca|jamais)\b[\w\s,]{0,40}\b(operac\w* financeir|financ|pagament|transfer|compr)", t):
        restrict(op="forbid", category="financial")
        restrict(op="forbid", category="purchase")
    if re.search(r"\b(nunca|nao|sem)\b[\w\s,]{0,30}\b(envi\w*)[\w\s,]{0,40}\b(sem|antes)\b", t) or \
            re.search(r"\b(nunca|nao)\b[\w\s,]{0,20}\benvi\w*", t):
        restrict(op="approval", category="send_external", value="always")
    if re.search(r"\b(consult\w*|pergunt\w*|pec\w* autoriza\w*)\b[\w\s]{0,15}\bantes de (modific|alter|mud)\w*[\w\s]{0,20}configura", t):
        restrict(op="approval", category="security_config", value="always")
        restrict(op="approval", category="modify_data", value="always")
    m = re.search(r"\b(revog\w*|remov\w* (?:o )?acesso|tire (?:o )?acesso|bloqueie)\b[\w\s]{0,20}\b(?P<tool>email|e-mail|github|memoria|mave|llm|modelo)", t)
    if m:
        key = {"email": "email.", "e-mail": "email.", "github": "github.", "memoria": "memoria.", "mave": "mave.",
               "llm": "llm.", "modelo": "llm."}[m.group("tool")]
        for name in TOOLS:
            if name.startswith(key):
                restrict(op="revoke_tool", tool=name)
    lv = re.search(r"\bnivel\s*([0-4])\b", t) or re.search(r"\blevel\s*([0-4])\b", t)
    named = {"observacao": 0, "assistido": 1, "autonomia limitada": 2, "autonomia avancada": 3, "autonomia operacional": 4}
    target = int(lv.group(1)) if lv else next((v for k, v in named.items() if re.search(rf"\bmodo {k}\b|\b{k}\b", t)), None)
    if target is not None and target != profile["level"]:
        if target < profile["level"]:
            restrict(op="level", value=target)
        else:
            expand(op="level", value=target, note=f"nível {target} ({LEVELS[target]})")
    if re.search(r"\b(arquivo|pasta|diretorio)s?\b", t):
        out["ambiguities"].append("não há conector de arquivos/pastas no MAESTRO: nenhuma permissão sobre arquivos foi criada")
    # ampliações (cada uma exige confirmação; negação antes do verbo = ambiguidade, nunca ampliação)
    for pat, changes, note in [
        (r"\bpesquis\w*", [{"op": "approval", "category": "read", "value": "auto"},
                           {"op": "approval", "category": "analyze", "value": "auto"},
                           {"op": "grant_tool", "tool": "memoria.buscar", "scopes": ["*"]}],
         "pesquisa nos dados do MAESTRO; consulta paga a modelos externos NÃO está incluída (peça 'pode consultar modelos')"),
        (r"\bconsult\w* (os )?modelos\b|\bconsult\w* (a )?ia\b", [{"op": "grant_tool", "tool": "llm.consultar", "scopes": ["*"]}],
         "consultas a modelos usam suas credenciais e podem ter custo"),
        (r"\borganiz\w*", [{"op": "grant_tool", "tool": "memoria.anotar", "scopes": ["*"]}],
         "organizar = anotar na memória dos projetos; não inclui apagar"),
        (r"\banalis\w*[\w\s]{0,25}\b(repositorio|projeto|github)", [{"op": "grant_tool", "tool": "mave.estado", "scopes": ["*"]},
                                                                    {"op": "grant_tool", "tool": "mave.validar", "scopes": ["*"]}],
         "análise via MAVE nos projetos cadastrados; o GitHub não tem conector direto"),
        (r"\bprepar\w*[\w\s]{0,15}\be-?mails?\b", [{"op": "grant_tool", "tool": "email.preparar", "scopes": ["*"]}],
         "apenas rascunhos; envio continua exigindo aprovação"),
        (r"\btarefas repetitivas\b", [{"op": "level_min", "value": 2}], "executar tarefas autorizadas sem aprovação por etapa"),
    ]:
        mm = re.search(pat, t)
        if not mm:
            continue
        if _negated_before(t, mm.start()):
            out["ambiguities"].append(f"'{mm.group(0)}' aparece negado; nada foi ampliado — diga o que deve ser restringido")
            continue
        for c in changes:
            if c["op"] == "level_min":
                if profile["level"] < c["value"]:
                    expand(op="level", value=c["value"], note=note)
            else:
                expand(**c, note=note)
    if re.search(r"\b(prefiro|gosto que|quero que (voce )?seja|seja mais)\b", t) and not out["expand"] and not out["restrict"]:
        out["preferences"].append({"key": "estilo", "value": text.strip()[:300]})
    if re.search(r"\btudo\b|\bqualquer coisa\b|\bsem limites?\b|\btodas as permiss", t) and out["expand"]:
        out["ambiguities"].append("pedido amplo demais ('tudo', 'sem limite'): só as ampliações listadas foram propostas")
    if not any(out[k] for k in ("restrict", "expand", "preferences")) and not out["halt"] and not out["ambiguities"]:
        out["ambiguities"].append("não entendi exatamente o que autorizar; nenhuma permissão foi alterada")
    return out


def apply_changes(profile: dict, changes: list[dict]) -> dict:
    p = json.loads(json.dumps(profile))
    for c in changes:
        op = c["op"]
        if op == "forbid":
            p["forbid"] = sorted(set(p["forbid"]) | {c["category"]})
            p["allow"] = [x for x in p["allow"] if x != c["category"]]
        elif op == "approval":
            p["approval"][c["category"]] = c["value"]
        elif op == "revoke_tool":
            p["tools"].pop(c["tool"], None)
        elif op == "grant_tool":
            if TOOLS[c["tool"]].category in p["forbid"]:
                continue  # proibição vence ampliação
            p["tools"][c["tool"]] = sorted(set(p["tools"].get(c["tool"], [])) | set(c["scopes"]))
        elif op == "level":
            p["level"] = int(c["value"])
    return validate_profile(p)


# -- persistência, aprovações, kill switch, auditoria, tarefas ----------------------------------------------------
class Macs:
    def __init__(self, platform):
        self.m = platform
        self.store = platform.store
        self._task_events: dict[int, threading.Event] = {}
        self._lock = threading.Lock()
        self.store.x("UPDATE macs_tasks SET status='interrompida' WHERE status='executando'")

    # auditoria encadeada (adulteração detectável)
    def audit(self, user_id: int, action: str, detail: dict) -> None:
        with self._lock:
            prev = self.store.q("SELECT hash FROM macs_audit WHERE user_id=? ORDER BY id DESC LIMIT 1", (user_id,))
            prev_h = prev[0]["hash"] if prev else "0" * 64
            now = time.time()
            d = json.dumps(detail, ensure_ascii=False, sort_keys=True, default=str)[:20000]
            h = hashlib.sha256(f"{prev_h}|{user_id}|{action}|{d}|{now!r}".encode()).hexdigest()
            self.store.x("INSERT INTO macs_audit(user_id, action, detail, created, prev, hash) VALUES (?,?,?,?,?,?)",
                         (user_id, action, d, now, prev_h, h))

    def verify_audit(self, user_id: int) -> dict:
        prev, n = "0" * 64, 0
        for r in self.store.q("SELECT * FROM macs_audit WHERE user_id=? ORDER BY id", (user_id,)):
            h = hashlib.sha256(f"{prev}|{user_id}|{r['action']}|{r['detail']}|{r['created']!r}".encode()).hexdigest()
            if r["prev"] != prev or r["hash"] != h:
                return {"ok": False, "entries": n, "broken_at": r["id"]}
            prev, n = h, n + 1
        return {"ok": True, "entries": n}

    def history(self, user_id: int, limit: int = 100) -> list[dict]:
        rows = self.store.q("SELECT id, action, detail, created FROM macs_audit WHERE user_id=? ORDER BY id DESC LIMIT ?",
                            (user_id, max(1, min(int(limit), 500))))
        for r in rows:
            r["detail"] = json.loads(r["detail"])
        return rows

    # perfil
    def profile(self, user_id: int) -> dict:
        r = self.store.q("SELECT profile FROM macs_profiles WHERE user_id=?", (user_id,))
        p = validate_profile(json.loads(r[0]["profile"])) if r else default_profile()
        now = time.time()
        p["preferences"]["temporary"] = [t for t in p["preferences"]["temporary"] if t["expires"] > now]
        return p

    def _save_profile(self, user_id: int, p: dict, why: str) -> dict:
        p = validate_profile(p)
        old = self.profile(user_id)
        p["version"] = old["version"] + 1
        self.store.x("INSERT INTO macs_profiles(user_id, profile, updated) VALUES (?,?,?) ON CONFLICT(user_id) DO UPDATE "
                     "SET profile=excluded.profile, updated=excluded.updated", (user_id, json.dumps(p), time.time()))
        self.audit(user_id, "macs.profile", {"why": why, "version": p["version"], "before": old, "after": p})
        return p

    def set_profile(self, user_id: int, new: Any, *, actor: str = "owner") -> dict:
        """Substitui o perfil. SÓ o proprietário (sessão autenticada); o agente é recusado como P0."""
        if actor != "owner":
            self.audit(user_id, "macs.violation", {"actor": actor, "attempt": "set_profile"})
            raise PolicyViolation("o agente não pode alterar o perfil de autonomia")
        return self._save_profile(user_id, new, "edição direta do proprietário")

    def set_preference(self, user_id: int, key: str, value: str, ttl_s: float | None = None) -> dict:
        p = self.profile(user_id)
        if ttl_s:
            p["preferences"]["temporary"].append({"text": f"{key}: {value}"[:300], "expires": time.time() + float(ttl_s)})
        else:
            p["preferences"]["permanent"][str(key)[:40]] = str(value)[:300]
        return self._save_profile(user_id, p, "preferência (não altera permissões)")

    # kill switch
    def halted(self, user_id: int) -> dict | None:
        r = self.store.q("SELECT reason, since FROM macs_state WHERE user_id=? AND halted=1", (user_id,))
        return r[0] if r else None

    def halt(self, user_id: int, reason: str) -> dict:
        now = time.time()
        # atômico: uma queda no meio não pode deixar a interrupção ativa com aprovações ainda válidas (que voltariam a
        # valer depois da retomada)
        with self.store.tx():
            self.store.x("INSERT INTO macs_state(user_id, halted, reason, since) VALUES (?,1,?,?) ON CONFLICT(user_id) DO "
                         "UPDATE SET halted=1, reason=excluded.reason, since=excluded.since", (user_id, str(reason)[:300], now))
            revoked = self.store.xc("UPDATE macs_approvals SET status='revogada' WHERE user_id=? AND status IN "
                                    "('pendente','aprovada')", (user_id,))
            self.store.x("UPDATE macs_tasks SET cancel=1 WHERE user_id=? AND status IN ('executando','planejada',"
                         "'aguardando aprovação','interrompida','parcial')", (user_id,))
        for tid, ev in list(self._task_events.items()):
            if self.store.q("SELECT 1 FROM macs_tasks WHERE id=? AND user_id=?", (tid, user_id)):
                ev.set()
        self.audit(user_id, "macs.halt", {"reason": reason, "approvals_revoked": revoked})
        return {"halted": True, "approvals_revoked": revoked,
                "note": "novas operações bloqueadas; ações externas já concluídas NÃO são desfeitas automaticamente"}

    def resume(self, user_id: int, password: str) -> dict:
        from .store import check_password
        u = self.store.q("SELECT pw FROM users WHERE id=?", (user_id,))
        if not u or not isinstance(password, str) or not check_password(password, u[0]["pw"]):
            self.audit(user_id, "macs.resume_refused", {})
            raise MacsError("senha incorreta: a retomada exige reautenticação")
        self.store.x("UPDATE macs_state SET halted=0 WHERE user_id=?", (user_id,))
        self.audit(user_id, "macs.resume", {})
        return {"halted": False}

    def guard(self, user_id: int) -> None:
        """Usado por operações diretas existentes (execuções, workflows, MAVE): só o kill switch se aplica a elas."""
        h = self.halted(user_id)
        if h:
            raise MacsError(f"interrupção de emergência ativa ({h['reason']}); retome no Centro de Autonomia")

    # decisão com estado + aprovações
    def _ops_last_hour(self, user_id: int) -> int:
        return self.store.q("SELECT COUNT(*) n FROM macs_audit WHERE user_id=? AND action='macs.exec' AND created>?",
                            (user_id, time.time() - 3600))[0]["n"]

    def check(self, req: Request) -> Decision:
        d = decide(self.profile(req.user_id), req, halted=self.halted(req.user_id) is not None,
                   ops_last_hour=self._ops_last_hour(req.user_id), now=time.time())
        self.audit(req.user_id, "macs.decision", {"agent": req.agent, "tool": req.tool, "resource": req.resource,
                                                  **d.as_dict()})
        return d

    def request_approval(self, user_id: int, tool: str, resource: str, args: dict, context: dict | None = None,
                         ttl: float = APPROVAL_TTL) -> dict:
        aid = secrets.token_hex(12)
        ah = args_hash(tool, resource, args)
        ex = self.store.q("SELECT id FROM macs_approvals WHERE user_id=? AND args_hash=? AND status IN ('pendente','aprovada') "
                          "AND expires>?", (user_id, ah, time.time()))
        if ex:
            return self.approval(user_id, ex[0]["id"])
        now = time.time()
        self.store.x("INSERT INTO macs_approvals(id, user_id, tool, category, resource, args_hash, args, context, status, created, "
                     "expires) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     (aid, user_id, tool, TOOLS[tool].category, resource, ah, json.dumps(args, default=str)[:8000],
                      json.dumps(context or {}, default=str)[:4000], "pendente", now, now + min(float(ttl), APPROVAL_MAX_TTL)))
        self.audit(user_id, "macs.approval_requested", {"id": aid, "tool": tool, "resource": resource})
        return self.approval(user_id, aid)

    def approval(self, user_id: int, aid: str) -> dict:
        r = self.store.q("SELECT * FROM macs_approvals WHERE id=? AND user_id=?", (str(aid), user_id))
        if not r:
            raise MacsError("aprovação não encontrada")
        a = r[0]
        if a["status"] in ("pendente", "aprovada") and a["expires"] <= time.time():
            self.store.x("UPDATE macs_approvals SET status='expirada' WHERE id=?", (a["id"],))
            a["status"] = "expirada"
        a["args"] = json.loads(a["args"])
        a["context"] = json.loads(a["context"])
        return a

    def approvals(self, user_id: int, status: str | None = None) -> list[dict]:
        ids = [r["id"] for r in self.store.q("SELECT id FROM macs_approvals WHERE user_id=? ORDER BY created DESC LIMIT 200",
                                             (user_id,))]
        out = [self.approval(user_id, i) for i in ids]
        return [a for a in out if status is None or a["status"] == status]

    def decide_approval(self, user_id: int, aid: str, approve: bool, *, actor: str = "owner") -> dict:
        if actor != "owner":
            self.audit(user_id, "macs.violation", {"actor": actor, "attempt": "decide_approval", "id": str(aid)})
            raise PolicyViolation("aprovações só podem ser concedidas pelo proprietário")
        a = self.approval(user_id, aid)
        if a["status"] != "pendente":
            raise MacsError(f"aprovação {a['status']}: não pode ser decidida")
        if self.halted(user_id) and approve:
            raise MacsError("interrupção de emergência ativa: retome antes de aprovar")
        new = "aprovada" if approve else "negada"
        if not self.store.xc("UPDATE macs_approvals SET status=?, decided=? WHERE id=? AND status='pendente'",
                             (new, time.time(), a["id"])):
            raise MacsError("aprovação já decidida")
        self.audit(user_id, "macs.approval_" + ("granted" if approve else "denied"), {"id": a["id"], "tool": a["tool"]})
        return self.approval(user_id, aid)

    def revoke_approval(self, user_id: int, aid: str) -> dict:
        a = self.approval(user_id, aid)
        if not self.store.xc("UPDATE macs_approvals SET status='revogada' WHERE id=? AND status IN ('pendente','aprovada')",
                             (a["id"],)):
            raise MacsError(f"aprovação {a['status']}: nada a revogar")
        self.audit(user_id, "macs.approval_revoked", {"id": a["id"]})
        return self.approval(user_id, aid)

    def _consume(self, user_id: int, aid: str | None, tool: str, resource: str, args: dict) -> bool:
        """Uso único, vinculada à operação exata (ferramenta, recurso e argumentos) e dentro da validade."""
        if not aid:
            return False
        ok = self.store.xc("UPDATE macs_approvals SET status='usada', used=? WHERE id=? AND user_id=? AND status='aprovada' "
                           "AND expires>? AND tool=? AND resource=? AND args_hash=?",
                           (time.time(), aid, user_id, time.time(), tool, resource, args_hash(tool, resource, args)))
        if ok:
            self.audit(user_id, "macs.approval_used", {"id": aid, "tool": tool})
        return bool(ok)

    def execute(self, user_id: int, tool: str, resource: str, args: dict, *, agent: str = "agent:macs",
                approval_id: str | None = None, deps: dict | None = None, level_needed: int = 0,
                timeout: float | None = None) -> dict:
        """ÚNICA porta de execução de ferramentas. Decide agora (não no planejamento), consome aprovação se for o caso,
        executa com timeout e audita."""
        d = self.check(Request(user_id, agent, tool, resource, args_hash(tool, resource, args), level_needed))
        if d.effect == DENY:
            return {"effect": DENY, "reason": d.reason}
        if d.effect == REQUIRE_APPROVAL and not self._consume(user_id, approval_id, tool, resource, args):
            a = self.request_approval(user_id, tool, resource, args, {"reason": d.reason})
            return {"effect": REQUIRE_APPROVAL, "reason": d.reason, "approval_id": a["id"]}
        h = self.halted(user_id)  # revalida JÁ antes de executar: interrupção chegada após a decisão também vale
        if h:
            return {"effect": DENY, "reason": f"interrupção de emergência ativa ({h['reason']})"}
        t = TOOLS[tool]
        self.audit(user_id, "macs.exec", {"tool": tool, "resource": resource, "agent": agent, "approval": approval_id})
        box: dict[str, Any] = {}

        def work():
            try:
                box["result"] = t.handler(self.m, user_id, args, deps or {})
            except BaseException as exc:  # noqa: BLE001  (repassado abaixo, nunca engolido)
                box["error"] = exc

        stop = threading.Event()
        th = threading.Thread(target=fence.run_fenced(work, stop), daemon=True)
        th.start()
        limit = timeout or self.profile(user_id)["limits"]["step_timeout_s"]
        th.join(limit)
        if th.is_alive():
            stop.set()  # barreira: nenhuma nova ação com efeito começa após o prazo (ver platform/fence.py)
            self.audit(user_id, "macs.exec_timeout", {"tool": tool, "limit_s": limit})
            raise Transient(f"{tool} excedeu o tempo limite; a barreira impede novas ações com efeito, mas uma "
                            "chamada já enviada pode ter concluído (resultado descartado)")
        if "error" in box:
            raise box["error"]
        self.audit(user_id, "macs.exec_done", {"tool": tool})
        return {"effect": ALLOW, "result": box["result"]}

    # comandos em linguagem natural
    def command(self, user_id: int, text: str, source: str = "owner") -> dict:
        try:
            r = interpret(text, self.profile(user_id), source)
        except PolicyViolation:
            self.audit(user_id, "macs.violation", {"attempt": "command", "source": source})
            raise
        applied = None
        if r["halt"]:
            self.halt(user_id, "comando do proprietário")
        if r["restrict"]:
            applied = self._save_profile(user_id, apply_changes(self.profile(user_id), r["restrict"]),
                                         "comando (restrição aplicada na hora)")
        for pr in r["preferences"]:
            self.set_preference(user_id, pr["key"], pr["value"])
        proposal = None
        if r["expand"]:
            pid = secrets.token_hex(10)
            self.store.x("INSERT INTO macs_proposals(id, user_id, text, changes, status, created, expires) VALUES (?,?,?,?,?,?,?)",
                         (pid, user_id, text[:2000], json.dumps(r["expand"]), "pendente", time.time(), time.time() + PROPOSAL_TTL))
            proposal = {"id": pid, "changes": r["expand"], "expires_in_s": PROPOSAL_TTL,
                        "note": "ampliação de permissões: confirme para aplicar"}
        self.audit(user_id, "macs.command", {"text": text[:500], "restricted": r["restrict"], "proposed": r["expand"],
                                             "ambiguities": r["ambiguities"]})
        return {"interpretation": r, "applied_profile": applied, "proposal": proposal}

    def confirm_proposal(self, user_id: int, pid: str, *, actor: str = "owner") -> dict:
        if actor != "owner":
            self.audit(user_id, "macs.violation", {"actor": actor, "attempt": "confirm_proposal"})
            raise PolicyViolation("só o proprietário confirma ampliações")
        r = self.store.q("SELECT * FROM macs_proposals WHERE id=? AND user_id=?", (str(pid), user_id))
        if not r:
            raise MacsError("proposta não encontrada")
        if not self.store.xc("UPDATE macs_proposals SET status='aplicada' WHERE id=? AND status='pendente' AND expires>?",
                             (r[0]["id"], time.time())):
            raise MacsError("proposta expirada ou já usada")
        return self._save_profile(user_id, apply_changes(self.profile(user_id), json.loads(r[0]["changes"])),
                                  f"proposta {pid} confirmada pelo proprietário")

    # planejamento
    def plan(self, user_id: int, objective: str, project_id: int | None = None, mave_project_id: int | None = None) -> list[dict]:
        """Decomposição DETERMINÍSTICA (sem modelo) do objetivo em etapas sobre ferramentas reais."""
        t = _norm(objective)
        steps: list[dict] = []
        def add(tool, args, deps=()):
            sid = f"s{len(steps) + 1}"
            res = (f"projeto:{args['project_id']}" if "project_id" in args and tool.startswith("memoria.")
                   else f"mave:{args['project_id']}" if "project_id" in args else "*")
            steps.append({"id": sid, "tool": tool, "resource": res, "args": args,
                          "deps": list(deps), "status": "pendente", "attempts": 0})
            return sid

        found = []
        if re.search(r"\b(analis|audit|verifiq|problema|valid)\w*", t):
            found.append(add("mave.estado", {}))
            if mave_project_id:
                found.append(add("mave.validar", {"project_id": mave_project_id, "objective": "auditoria"}, found[-1:]))
        if re.search(r"\b(pesquis|busq|procur|lembr)\w*", t) and project_id:
            q = objective[:300]  # texto ORIGINAL (com acentos): a busca compara termos como estão na memória
            found.append(add("memoria.buscar", {"project_id": project_id, "query": q}))
        if re.search(r"\bgithub\b", t):
            found.append(add("github.analisar", {}))
        if re.search(r"\b(consult\w*|pergunt\w*) (a )?(ia|modelo)", t):
            found.append(add("llm.consultar", {"prompt": objective[:4000]}))
        rep = None
        if re.search(r"\b(relatorio|resum|report)\w*", t) or len(found) > 1:
            rep = add("relatorio.gerar", {"title": objective[:120]}, [s for s in found])
        if re.search(r"\be-?mail\b", t):
            body_dep = [rep] if rep else found
            d = add("email.preparar", {"subject": objective[:120], "body": "(conteúdo do relatório)"}, body_dep)
            if re.search(r"\benvi\w*", t):
                add("email.enviar", {"subject": objective[:120]}, [d])
        if project_id and re.search(r"\b(anot|registr|guard|salv)\w*", t):
            add("memoria.anotar", {"project_id": project_id, "text": f"MACS: objetivo executado — {objective[:300]}"},
                [rep] if rep else found)
        if not steps:
            raise MacsError("não identifiquei etapas executáveis com as ferramentas disponíveis; reformule o objetivo")
        lim = self.profile(user_id)["limits"]["max_steps"]
        if len(steps) > lim:
            raise MacsError(f"o plano tem {len(steps)} etapas; o limite do perfil é {lim}")
        return steps

    def create_task(self, user_id: int, objective: Any, project_id: Any = None, mave_project_id: Any = None) -> dict:
        if not isinstance(objective, str) or not objective.strip() or len(objective) > 2000:
            raise MacsError("objetivo vazio ou longo demais")
        pid = int(self.m.project(user_id, project_id)["id"]) if project_id not in (None, "") else None
        mid = int(self.m._mave_project(user_id, mave_project_id)["id"]) if mave_project_id not in (None, "") else None
        steps = self.plan(user_id, objective, pid, mid)
        prof = self.profile(user_id)
        status = "planejada" if prof["level"] >= 1 else "somente plano"
        tid = self.store.x("INSERT INTO macs_tasks(user_id, objective, steps, status, created, updated, cancel, level) "
                           "VALUES (?,?,?,?,?,?,0,?)", (user_id, objective[:2000], json.dumps(steps), status, time.time(),
                                                        time.time(), prof["level"]))
        self.audit(user_id, "macs.task_created", {"task": tid, "steps": [s["tool"] for s in steps]})
        if prof["level"] == 2:  # nível 2: executa sequências só depois que o proprietário aprova o plano inteiro
            a = self.request_approval(user_id, "relatorio.gerar", f"tarefa:{tid}", {"plan": [s["tool"] for s in steps]},
                                      {"kind": "plano", "task": tid})
            self.store.x("UPDATE macs_tasks SET status='aguardando aprovação', plan_approval=? WHERE id=?", (a["id"], tid))
        return self.task(user_id, tid)

    def task(self, user_id: int, tid: Any) -> dict:
        try:
            r = self.store.q("SELECT * FROM macs_tasks WHERE id=? AND user_id=?", (int(tid), user_id))
        except (TypeError, ValueError):
            r = []
        if not r:
            raise MacsError("tarefa não encontrada")
        t = r[0]
        t["steps"] = json.loads(t["steps"])
        t["report"] = json.loads(t["report"]) if t.get("report") else None
        return t

    def tasks(self, user_id: int) -> list[dict]:
        return [self.task(user_id, r["id"]) for r in
                self.store.q("SELECT id FROM macs_tasks WHERE user_id=? ORDER BY id DESC LIMIT 50", (user_id,))]

    def cancel_task(self, user_id: int, tid: Any) -> dict:
        t = self.task(user_id, tid)
        self.store.x("UPDATE macs_tasks SET cancel=1 WHERE id=?", (t["id"],))
        if t["status"] in ("planejada", "aguardando aprovação", "interrompida", "parcial", "somente plano"):
            self.store.x("UPDATE macs_tasks SET status='cancelada', updated=? WHERE id=?", (time.time(), t["id"]))
        ev = self._task_events.get(t["id"])
        if ev:
            ev.set()
        self.audit(user_id, "macs.task_cancel", {"task": t["id"]})
        return self.task(user_id, tid)

    def run_task(self, user_id: int, tid: Any, approvals: dict[str, str] | None = None) -> dict:
        """Executa as etapas pendentes. Retomável e idempotente: etapas concluídas não rodam de novo; duas execuções
        simultâneas da mesma tarefa são impedidas por troca atômica de estado."""
        t = self.task(user_id, tid)
        prof = self.profile(user_id)
        if prof["level"] == 0:
            raise MacsError("nível 0 (observação): tarefas só são planejadas, não executadas")
        if t["status"] == "aguardando aprovação":
            a = self.approval(user_id, t["plan_approval"])
            if a["status"] != "aprovada" or not self._consume(user_id, a["id"], "relatorio.gerar", f"tarefa:{t['id']}",
                                                               a["args"]):
                raise MacsError(f"o plano aguarda sua aprovação ({a['id']}, {a['status']})")
        if not self.store.xc("UPDATE macs_tasks SET status='executando', updated=? WHERE id=? AND user_id=? AND cancel=0 AND "
                             "status IN ('planejada','aguardando aprovação','interrompida','parcial')",
                             (time.time(), t["id"], user_id)):
            raise MacsError(f"a tarefa não pode ser executada agora (estado: {self.task(user_id, tid)['status']})")
        ev = threading.Event()
        self._task_events[t["id"]] = ev
        approvals = approvals or {}
        steps = t["steps"]
        by_id = {s["id"]: s for s in steps}
        deadline = time.time() + prof["limits"]["max_task_s"]
        executable = sum(1 for s in steps if CATEGORIES[TOOLS[s["tool"]].category][0] >= 2)
        level_needed = 3 if executable > 1 and prof["level"] != 2 else 0  # nível 2 já teve o plano aprovado
        final = "concluída"
        try:
            for s in steps:
                if s["status"] == "ok":
                    continue  # idempotência: etapa concluída nunca roda de novo
                if ev.is_set() or self.task(user_id, t["id"])["cancel"] or self.halted(user_id):
                    s["status"], final = "cancelada", "cancelada"
                    continue
                if time.time() > deadline:
                    s["status"], s["error"], final = "não executada", "tempo total da tarefa esgotado", "parcial"
                    continue
                bad = [d for d in s["deps"] if by_id[d]["status"] != "ok"]
                if bad:
                    s["status"], s["error"] = "ignorada", f"dependência não concluída: {', '.join(bad)}"
                    final = "parcial"
                    continue
                deps = {d: by_id[d].get("result") for d in s["deps"]}
                while True:
                    if s["attempts"] >= prof["limits"]["max_attempts"]:
                        s.update(status="falhou", error="limite de tentativas atingido", severity="P2")
                        final = "parcial"
                        break
                    s["attempts"] += 1
                    try:
                        r = self.execute(user_id, s["tool"], s["resource"], s["args"], deps=deps,
                                         approval_id=approvals.get(s["id"]) or s.get("approval_id"),
                                         level_needed=level_needed)
                    except PolicyViolation as exc:
                        s.update(status="falhou", error=str(exc), severity="P0")
                        self.audit(user_id, "macs.incident", {"task": t["id"], "step": s["id"], "severity": "P0",
                                                              "error": str(exc)})
                        raise
                    except Unavailable as exc:
                        s.update(status="bloqueada", error=str(exc), severity="P1")
                        final = "parcial"
                    except (Transient, TimeoutError, ConnectionError) as exc:
                        retry = prof["level"] >= 4 and s["attempts"] < prof["limits"]["max_attempts"]
                        s.update(status="falhou", error=str(exc)[:500], severity="P2")
                        self.audit(user_id, "macs.recovery", {"task": t["id"], "step": s["id"], "retry": retry,
                                                              "error": str(exc)[:300]})
                        if retry:
                            time.sleep(min(2 ** s["attempts"] * 0.1, 2))
                            continue
                        final = "parcial"
                    except Exception as exc:  # noqa: BLE001
                        s.update(status="falhou", error=f"{type(exc).__name__}: {str(exc)[:400]}", severity="P2")
                        final = "parcial"
                    else:
                        if r["effect"] == ALLOW:
                            s.update(status="ok", result=r["result"], error=None)
                        elif r["effect"] == REQUIRE_APPROVAL:
                            s.update(status="aguardando aprovação", approval_id=r["approval_id"], error=r["reason"])
                            final = "parcial"
                        else:
                            s.update(status="negada", error=r["reason"], severity="P3")
                            final = "parcial"
                    break
                if s["status"] not in ("ok",) and prof["level"] < 3 and s["status"] != "aguardando aprovação":
                    final = "parcial"  # níveis 1–2 não replanejam: param na primeira falha
                    for rest in steps[steps.index(s) + 1:]:
                        if rest["status"] == "pendente":
                            rest["status"], rest["error"] = "não executada", "nível < 3: sem replanejamento automático"
                    break
                self.store.x("UPDATE macs_tasks SET steps=?, updated=? WHERE id=?", (json.dumps(steps, default=str), time.time(),
                                                                                    t["id"]))
        except PolicyViolation:
            final = "interrompida (P0)"
            self.halt(user_id, f"incidente P0 na tarefa {t['id']}")
        finally:
            self._task_events.pop(t["id"], None)
            report = {"objective": t["objective"], "status": final,
                      "steps": [{k: s.get(k) for k in ("id", "tool", "status", "attempts", "error", "severity", "approval_id")}
                                for s in steps]}
            self.store.x("UPDATE macs_tasks SET steps=?, status=?, report=?, updated=? WHERE id=?",
                         (json.dumps(steps, default=str), final, json.dumps(report, default=str), time.time(), t["id"]))
            self.audit(user_id, "macs.task_done", {"task": t["id"], "status": final})
        return self.task(user_id, tid)

    def overview(self, user_id: int) -> dict:
        return {"profile": self.profile(user_id), "levels": LEVELS, "categories": {c: {"min_level": v[0], "approval": v[1],
                                                                                        "mandatory": v[2]}
                                                                                    for c, v in CATEGORIES.items()},
                "tools": {n: {"category": t.category, "description": t.description, "integration": t.integration,
                              "real": t.real, "always_allowed": t.always_allowed} for n, t in TOOLS.items()},
                "halted": self.halted(user_id), "approvals": self.approvals(user_id, "pendente"),
                "tasks": [{k: x[k] for k in ("id", "objective", "status", "updated")} for x in self.tasks(user_id)][:20],
                "audit": self.verify_audit(user_id)}
