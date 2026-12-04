"""Memória persistente controlada pelo usuário, isolada por usuário E projeto.

* O usuário cria projetos, adiciona notas e escolhe, por execução, se a memória é consultada e se o
  resultado é guardado. Nada é guardado sem pedido explícito.
* Recuperação seletiva: só os trechos mais relevantes para a tarefa (sobreposição de termos ponderada
  por raridade, com bônus de recência), limitados em quantidade e tamanho; nunca o histórico inteiro.
* Proveniência: cada item registra a origem (nota manual ou execução #N) e a data; o trecho enviado
  ao modelo vai como DADO não confiável, com a origem.
* Retenção: itens podem expirar (por projeto, em dias); expirados nunca são recuperados e são apagados.
"""

from __future__ import annotations

import math
import re
import time
from typing import Any

MAX_ITEM = 8000
MAX_ITEMS_PER_PROJECT = 2000
_WORD = re.compile(r"[\wÀ-ÿ]{3,}", re.UNICODE)
STOP = set("que para com uma por dos das nos nas não mais como foi são está the and for with this that from have".split())


def terms(text: str) -> list[str]:
    return [w for w in (m.group(0).lower() for m in _WORD.finditer(text)) if w not in STOP]


def retrieve(items: list[dict[str, Any]], query: str, k: int = 5, max_chars: int = 4000) -> list[dict[str, Any]]:
    q = set(terms(query))
    if not q or not items:
        return []
    df: dict[str, int] = {}
    docs = []
    for it in items:
        ts = set(terms(it["text"]))
        docs.append(ts)
        for t in ts & q:
            df[t] = df.get(t, 0) + 1
    n, now, scored = len(items), time.time(), []
    for it, ts in zip(items, docs, strict=True):
        common = ts & q
        if not common:
            continue
        s = sum(math.log(1 + n / df[t]) for t in common)
        age_days = (now - it["created"]) / 86400
        s *= 1 + 0.25 / (1 + age_days / 30)  # recência pesa pouco: relevância manda
        scored.append((s, it))
    scored.sort(key=lambda x: -x[0])
    out, used = [], 0
    for s, it in scored[:k]:
        text = it["text"][: max(0, max_chars - used)]
        if not text:
            break
        used += len(text)
        out.append({"id": it["id"], "source": it["source"], "created": it["created"], "score": round(s, 3), "text": text})
    return out
