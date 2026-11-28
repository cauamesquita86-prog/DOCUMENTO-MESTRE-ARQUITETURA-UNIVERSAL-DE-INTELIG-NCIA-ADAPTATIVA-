"""Decomposição de tarefas: um modelo planejador propõe subtarefas com dependências; o MAESTRO valida
(estrutura, limites, ausência de ciclos) antes de qualquer execução, e o usuário pode revisar e aprovar.
O plano proposto por um modelo é tratado como DADO: só campos esperados e limitados são aceitos."""

from __future__ import annotations

import json
import re
from typing import Any

MAX_SUBTASKS = 8
ID_RE = re.compile(r"^[a-z0-9_-]{1,20}$")

PLANNER_PROMPT = (
    "Divida a TAREFA em no máximo {n} subtarefas para especialistas diferentes. Responda SOMENTE com JSON no formato "
    '{{"subtasks":[{{"id":"s1","title":"...","instructions":"...","role":"...","depends_on":[]}}]}}. '
    "Use depends_on só quando uma subtarefa precisar do resultado de outra. Não inclua a etapa de consolidação final "
    "(o MAESTRO faz). Se a tarefa for simples, use 1 subtarefa.\n\nTAREFA:\n{task}")


class PlanError(ValueError):
    pass


def parse(text: str) -> dict[str, Any]:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise PlanError("o planejador não devolveu JSON")
    try:
        raw = json.loads(m.group(0))
    except ValueError:
        raise PlanError("JSON do planejador inválido") from None
    return validate(raw)


def validate(raw: Any) -> dict[str, Any]:
    subs = raw.get("subtasks") if isinstance(raw, dict) else None
    if not isinstance(subs, list) or not 1 <= len(subs) <= MAX_SUBTASKS:
        raise PlanError(f"o plano precisa de 1 a {MAX_SUBTASKS} subtarefas")
    clean, ids = [], set()
    for s in subs:
        if not isinstance(s, dict):
            raise PlanError("subtarefa inválida")
        sid = str(s.get("id", "")).strip().lower()
        if not ID_RE.match(sid) or sid in ids:
            raise PlanError(f"id de subtarefa inválido ou repetido: {sid!r}")
        ids.add(sid)
        title = str(s.get("title", ""))[:200].strip() or sid
        instr = str(s.get("instructions", ""))[:4000].strip()
        if not instr:
            raise PlanError(f"subtarefa {sid} sem instruções")
        deps = s.get("depends_on") or []
        if not isinstance(deps, list) or not all(isinstance(d, str) for d in deps):
            raise PlanError(f"depends_on inválido em {sid}")
        clean.append({"id": sid, "title": title, "instructions": instr, "role": str(s.get("role") or "")[:200] or None,
                      "depends_on": [d.strip().lower() for d in deps][:MAX_SUBTASKS]})
    for s in clean:
        for d in s["depends_on"]:
            if d not in ids or d == s["id"]:
                raise PlanError(f"dependência inexistente ou circular: {s['id']} -> {d}")
    levels(clean)  # detecta ciclos
    return {"subtasks": clean}


def levels(subs: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Ordenação topológica em níveis: tudo num nível roda em paralelo."""
    done: set[str] = set()
    pending = list(subs)
    out = []
    while pending:
        ready = [s for s in pending if all(d in done for d in s["depends_on"])]
        if not ready:
            raise PlanError("o plano tem dependências circulares")
        out.append(ready)
        done |= {s["id"] for s in ready}
        pending = [s for s in pending if s["id"] not in done]
    return out
