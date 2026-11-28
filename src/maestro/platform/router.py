"""Roteador automático de modelos (seleção explicável).

Separação explícita das fontes de informação de cada métrica:

* **observado** — medido nas suas chamadas: taxa de sucesso, latência média, custo por chamada;
* **avaliado** — suas notas (👍/👎) em respostas: qualidade;
* **declarado** — o que a API do provedor informa (janela de contexto);
* **informado** — preço cadastrado por você;
* **desconhecido** — sem dado: a métrica recebe valor neutro (0,5) e a explicação diz isso.

Nenhuma reputação de fornecedor ou nome de modelo entra na pontuação.
"""

from __future__ import annotations

from typing import Any

STRATEGIES: dict[str, dict[str, float]] = {
    "cheapest": {"cost": 1.0},
    "fastest": {"latency": 1.0},
    "quality": {"quality": 1.0},
    "reliable": {"reliability": 1.0},
    "balanced": {"quality": 0.35, "reliability": 0.25, "cost": 0.2, "latency": 0.2},
}
METRICS = ("quality", "reliability", "cost", "latency")
NEUTRAL = 0.5


def _invert_minmax(vals: dict[str, float | None]) -> dict[str, float | None]:
    known = [v for v in vals.values() if v is not None]
    if not known:
        return {k: None for k in vals}
    lo, hi = min(known), max(known)
    return {k: (None if v is None else (1.0 if hi == lo else (hi - v) / (hi - lo))) for k, v in vals.items()}


def rank(candidates: list[dict[str, Any]], strategy: str = "balanced", weights: dict[str, float] | None = None,
         require_tag: str | None = None, min_context: int | None = None, max_cost_per_call: float | None = None,
         prompt_chars: int = 0, max_tokens: int = 1024) -> dict[str, Any]:
    """``candidates``: itens de ``Platform.models`` + ``stats`` + ``prefs``. Devolve ranking e exclusões explicadas."""
    if weights is None:
        if strategy not in STRATEGIES:
            raise ValueError(f"estratégia desconhecida; use {sorted(STRATEGIES)} ou pesos personalizados")
        weights = STRATEGIES[strategy]
    else:
        weights = {k: float(v) for k, v in weights.items() if k in METRICS and float(v) >= 0}
        if not weights or sum(weights.values()) <= 0:
            raise ValueError("pesos personalizados inválidos")
        strategy = "custom"
    total_w = sum(weights.values())

    eligible, excluded = [], []
    for c in candidates:
        key = f"{c['credential_id']}|{c['model']}"
        why = None
        prefs = c.get("prefs") or {}
        if c.get("credential_status") != "conectada":
            why = f"conexão '{c['credential']}' não está conectada ({c.get('credential_status')})"
        elif prefs.get("excluded"):
            why = "excluído por você"
        elif require_tag and require_tag not in (prefs.get("tags") or []):
            why = f"sem a especialidade '{require_tag}' (atribuída por você)"
        elif min_context and c.get("context_tokens") is not None and c["context_tokens"] < min_context:
            why = f"contexto declarado {c['context_tokens']} < {min_context} tokens"
        est = None
        if c.get("price"):
            est = (prompt_chars / 3.0 * c["price"]["in_per_1m"] + max_tokens * c["price"]["out_per_1m"]) / 1e6
            if why is None and max_cost_per_call is not None and est > max_cost_per_call:
                why = f"custo estimado US$ {est:.6f} acima do limite por chamada US$ {max_cost_per_call:.6f}"
        if why:
            excluded.append({"key": key, "credential": c["credential"], "model": c["model"], "reason": why})
        else:
            eligible.append((key, c, est))

    s = {k: c.get("stats") or {} for k, c, _ in eligible}
    raw_cost = {k: (s[k].get("mean_cost") if s[k].get("mean_cost") is not None else est) for k, c, est in eligible}
    raw_lat = {k: s[k].get("mean_latency") for k, _, _ in eligible}
    norm = {"cost": _invert_minmax(raw_cost), "latency": _invert_minmax(raw_lat)}
    rows = []
    for k, c, est in eligible:
        st = s[k]
        n, ok = st.get("calls", 0), st.get("ok", 0)
        rel = (ok + 1) / (n + 2)  # Laplace: sem histórico = 0,5
        r_n, r_sum = st.get("ratings", 0), st.get("rating_sum", 0.0)
        qual = (r_sum + NEUTRAL * 2) / (r_n + 2) if r_n else None
        comp = {"quality": qual, "reliability": rel if n else None, "cost": norm["cost"][k], "latency": norm["latency"][k]}
        sources = {
            "quality": f"avaliado ({r_n} notas)" if r_n else "desconhecido (sem notas)",
            "reliability": f"observado ({ok}/{n} chamadas ok)" if n else "desconhecido (sem chamadas)",
            "cost": ("observado" if st.get("mean_cost") is not None else "estimado com preço informado") if raw_cost[k] is not None
            else "desconhecido (sem preço)",
            "latency": f"observado ({st['mean_latency']:.2f}s médios)" if raw_lat[k] is not None else "desconhecido (sem chamadas)",
        }
        score = sum(w * (comp[m] if comp[m] is not None else NEUTRAL) for m, w in weights.items()) / total_w
        unknown = [m for m in weights if comp[m] is None]
        rows.append({"key": k, "credential_id": c["credential_id"], "credential": c["credential"], "provider": c["provider"],
                     "model": c["model"], "score": round(score, 4), "components": {m: (None if v is None else round(v, 4))
                                                                                   for m, v in comp.items()},
                     "sources": sources, "unknown_in_strategy": unknown, "estimated_cost_usd": est})
    # desempate determinístico: mais métricas conhecidas, depois nome
    rows.sort(key=lambda r: (-r["score"], len(r["unknown_in_strategy"]), r["provider"], r["model"]))
    return {"strategy": strategy, "weights": weights, "ranking": rows, "excluded": excluded,
            "note": "pontuação = média ponderada das métricas normalizadas; métrica desconhecida vale 0,5 (neutra)"}


def pick(ranking: list[dict[str, Any]], n: int, diverse: bool = True) -> list[dict[str, Any]]:
    """Os ``n`` melhores; com ``diverse``, prefere provedores distintos (respostas independentes)."""
    if not diverse:
        return ranking[:n]
    chosen, seen = [], set()
    for r in ranking:
        if r["provider"] not in seen:
            chosen.append(r)
            seen.add(r["provider"])
        if len(chosen) == n:
            return chosen
    for r in ranking:
        if r not in chosen:
            chosen.append(r)
        if len(chosen) == n:
            break
    return chosen
