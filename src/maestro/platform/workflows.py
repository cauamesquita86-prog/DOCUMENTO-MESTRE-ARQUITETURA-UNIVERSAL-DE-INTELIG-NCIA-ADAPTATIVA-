"""Motor de workflows: etapas de modelo, condições, aprovações humanas e laços limitados.

Especificação (JSON)::

    {"max_steps": 20,
     "steps": [
       {"id": "rascunho", "type": "model", "target": {"credential_id": 1, "model": "..."} | "auto",
        "role": "redator", "prompt": "Escreva sobre {input}"},
       {"id": "revisao", "type": "model", "target": "auto", "prompt": "Revise: {steps.rascunho}"},
       {"id": "ok", "type": "condition", "check": {"step": "revisao", "op": "contains", "value": "APROVADO"},
        "then": "fim", "else": "rascunho"},
       {"id": "aprovar", "type": "approval", "message": "Publicar?"},
       {"id": "fim", "type": "end"}]}

* Sem ``next``/``then``/``else``, segue para a etapa seguinte da lista.
* ``{input}`` e ``{steps.<id>}`` são substituídos pelo texto entre marcadores de DADO não confiável.
* ``max_steps`` (≤ 50) limita execuções de etapas, inclusive em laços: não há ciclo infinito.
* ``approval`` pausa a execução até o usuário aprovar ou rejeitar (rejeitar encerra).
* O workflow não executa ações externas: só chamadas a modelos. Ações irreversíveis ficam fora do motor.
"""

from __future__ import annotations

import re
from typing import Any

TYPES = ("model", "condition", "approval", "end")
OPS = ("contains", "not_contains", "regex", "min_length", "max_length", "equals")
ID_RE = re.compile(r"^[a-z0-9_-]{1,30}$")
MAX_STEPS_LIMIT = 50
_PLACE = re.compile(r"\{(input|steps\.([a-z0-9_-]{1,30}))\}")


class WorkflowError(ValueError):
    pass


def validate(spec: Any) -> dict[str, Any]:
    if not isinstance(spec, dict) or not isinstance(spec.get("steps"), list) or not 1 <= len(spec["steps"]) <= 30:
        raise WorkflowError("o workflow precisa de 1 a 30 etapas em 'steps'")
    try:
        max_steps = int(spec.get("max_steps", 20))
    except (TypeError, ValueError):
        raise WorkflowError("max_steps inválido") from None
    if not 1 <= max_steps <= MAX_STEPS_LIMIT:
        raise WorkflowError(f"max_steps entre 1 e {MAX_STEPS_LIMIT}")
    ids, out = set(), []
    for st in spec["steps"]:
        if not isinstance(st, dict) or st.get("type") not in TYPES:
            raise WorkflowError(f"tipo de etapa inválido; use {TYPES}")
        sid = str(st.get("id", "")).lower()
        if not ID_RE.match(sid) or sid in ids:
            raise WorkflowError(f"id inválido ou repetido: {sid!r}")
        ids.add(sid)
        c: dict[str, Any] = {"id": sid, "type": st["type"]}
        if st["type"] == "model":
            p = st.get("prompt")
            if not isinstance(p, str) or not p.strip() or len(p) > 8000:
                raise WorkflowError(f"etapa {sid}: prompt de 1 a 8000 caracteres")
            t = st.get("target", "auto")
            if t != "auto" and not (isinstance(t, dict) and "credential_id" in t and "model" in t):
                raise WorkflowError(f"etapa {sid}: target deve ser 'auto' ou {{credential_id, model}}")
            c.update(prompt=p, target=t, role=(str(st.get("role"))[:200] if st.get("role") else None))
        elif st["type"] == "condition":
            chk = st.get("check")
            if not isinstance(chk, dict) or chk.get("op") not in OPS or not isinstance(chk.get("step"), str):
                raise WorkflowError(f"etapa {sid}: check com step e op em {OPS}")
            v = chk.get("value", "")
            if chk["op"] == "regex":
                if not isinstance(v, str) or len(v) > 200:
                    raise WorkflowError(f"etapa {sid}: regex até 200 caracteres")
                try:
                    re.compile(v)
                except re.error:
                    raise WorkflowError(f"etapa {sid}: regex inválida") from None
            c.update(check={"step": chk["step"].lower(), "op": chk["op"], "value": v},
                     then=str(st.get("then", "")).lower() or None, **{"else": str(st.get("else", "")).lower() or None})
        elif st["type"] == "approval":
            c["message"] = str(st.get("message") or "Aprovar para continuar?")[:500]
        if st.get("next"):
            c["next"] = str(st["next"]).lower()
        out.append(c)
    for c in out:
        for k in ("next", "then", "else"):
            if c.get(k) and c[k] != "end" and c[k] not in ids:
                raise WorkflowError(f"etapa {c['id']}: destino {k}={c[k]!r} não existe")
        if c["type"] == "condition" and c["check"]["step"] not in ids:
            raise WorkflowError(f"etapa {c['id']}: check.step inexistente")
    return {"max_steps": max_steps, "steps": out}


def render(template: str, inp: str, outputs: dict[str, str], wrap) -> str:
    def sub(m):
        if m.group(1) == "input":
            return wrap("entrada do usuário", inp)
        sid = m.group(2)
        return wrap(f"etapa {sid}", outputs.get(sid, "(etapa ainda não executada)"))
    return _PLACE.sub(sub, template)


def check(chk: dict[str, Any], outputs: dict[str, str]) -> bool:
    text, op, v = outputs.get(chk["step"], ""), chk["op"], chk["value"]
    if op == "contains":
        return str(v) in text
    if op == "not_contains":
        return str(v) not in text
    if op == "equals":
        return text.strip() == str(v).strip()
    if op == "regex":
        return re.search(v, text[:20000]) is not None  # texto limitado: evita custo patológico
    try:
        n = int(v)
    except (TypeError, ValueError):
        return False
    return len(text) >= n if op == "min_length" else len(text) <= n
