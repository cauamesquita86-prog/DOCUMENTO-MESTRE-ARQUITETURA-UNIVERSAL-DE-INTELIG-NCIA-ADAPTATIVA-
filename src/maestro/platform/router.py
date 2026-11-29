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

import math
from typing import Any

STRATEGIES: dict[str, dict[str, float]] = {
    "cheapest": {"cost": 1.0},
    "fastest": {"latency": 1.0},
    "quality": {"quality": 1.0},
    "reliable": {"reliability": 1.0},
    # pesos escolhidos no benchmark simulado (scripts/router_benchmark.py, sementes de VALIDAÇÃO 100–119): maior
    # acurácia com custo ≤ metade do custo de "sempre o modelo mais caro"; resultados de TESTE (sementes 0–19) em
    # benchmarks/results/ROUTER.md. Antes: 0,35/0,25/0,2/0,2.
    "balanced": {"quality": 0.6, "reliability": 0.2, "cost": 0.1, "latency": 0.1},
}
METRICS = ("quality", "reliability", "cost", "latency")
NEUTRAL = 0.5


def _invert_minmax(vals: dict[str, float | None]) -> dict[str, float | None]:
    known = [v for v in vals.values() if v is not None]
    if not known:
        return {k: None for k in vals}
    lo, hi = min(known), max(known)
    return {k: (None if v is None else (1.0 if hi == lo else (hi - v) / (hi - lo))) for k, v in vals.items()}


def _minmax(vals: dict[str, float | None]) -> dict[str, float | None]:
    known = [v for v in vals.values() if v is not None]
    if not known:
        return {k: None for k in vals}
    lo, hi = min(known), max(known)
    return {k: (None if v is None else (1.0 if hi == lo else (v - lo) / (hi - lo))) for k, v in vals.items()}


def _mean_known(vals: dict[str, float | None]) -> float:
    known = [v for v in vals.values() if v is not None]
    return sum(known) / len(known) if known else NEUTRAL


def rank(candidates: list[dict[str, Any]], strategy: str = "balanced", weights: dict[str, float] | None = None,
         require_tag: str | None = None, min_context: int | None = None, max_cost_per_call: float | None = None,
         prompt_chars: int = 0, max_tokens: int = 1024, explore_min_calls: int = 0, ucb: float = 0.0) -> dict[str, Any]:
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
    raw: dict[str, dict[str, float | None]] = {m: {} for m in METRICS}
    for k, _c, est in eligible:
        st = s[k]
        n, ok = st.get("calls", 0), st.get("ok", 0)
        r_n, r_sum = st.get("ratings", 0), st.get("rating_sum", 0.0)
        raw["quality"][k] = (r_sum + 1) / (r_n + 2) if r_n else None  # média das notas (Laplace)
        if ucb > 0:
            # v0.9.1 — aprendizado com incerteza (UCB): qualidade = média das notas + bônus que encolhe com o número de
            # notas. Modelo sem notas não fica "na média" (o que fazia o mais barato vencer para sempre): recebe o maior
            # bônus e é experimentado; com notas suficientes, vence quem tem mais acertos. Ver benchmarks/results/MODES.md.
            total = sum(((c2.get("stats") or {}).get("ratings", 0)) for _k, c2, _e in eligible)
            raw["quality"][k] = (r_sum + 1) / (r_n + 2) + ucb * math.sqrt(math.log(total + 2) / (r_n + 1))
        raw["reliability"][k] = (ok + 1) / (n + 2) if n else None
        raw["cost"][k] = st.get("mean_cost") if st.get("mean_cost") is not None else est
        raw["latency"][k] = st.get("mean_latency")
    # v0.8: TODAS as métricas na mesma escala (0..1 entre os candidatos). Antes só custo e latência eram
    # normalizados, e qualquer diferença de preço dominava diferenças de qualidade (benchmark: "equilibrada"
    # virava "menor custo"). Métrica desconhecida recebe a MÉDIA dos conhecidos (antes: 0,5 fixo, que penalizava
    # modelos ainda não avaliados).
    norm = {m: (_invert_minmax(raw[m]) if m in ("cost", "latency") else _minmax(raw[m])) for m in METRICS}
    rows = []
    for k, c, est in eligible:
        st = s[k]
        n, ok = st.get("calls", 0), st.get("ok", 0)
        r_n = st.get("ratings", 0)
        comp = {m: norm[m][k] for m in METRICS}
        filled = {m: (comp[m] if comp[m] is not None else _mean_known(norm[m])) for m in METRICS}
        sources = {
            "quality": (f"avaliado ({r_n} notas) + bônus de incerteza (UCB)" if ucb > 0 else f"avaliado ({r_n} notas)") if r_n
            else ("desconhecido (sem notas) — bônus máximo de incerteza (UCB)" if ucb > 0 else "desconhecido (sem notas)"),
            "reliability": f"observado ({ok}/{n} chamadas ok)" if n else "desconhecido (sem chamadas)",
            "cost": ("observado" if st.get("mean_cost") is not None else "estimado com preço informado") if raw["cost"][k] is not None
            else "desconhecido (sem preço)",
            "latency": f"observado ({st['mean_latency']:.2f}s médios)" if raw["latency"][k] is not None else "desconhecido (sem chamadas)",
        }
        score = sum(w * filled[m] for m, w in weights.items()) / total_w
        unknown = [m for m in weights if comp[m] is None]
        rows.append({"key": k, "credential_id": c["credential_id"], "credential": c["credential"], "provider": c["provider"],
                     "model": c["model"], "score": round(score, 4),
                     "components": {m: (None if v is None else round(v, 4)) for m, v in comp.items()},
                     "raw": {m: (None if v is None else round(v, 6)) for m, v in ((m, raw[m][k]) for m in METRICS)},
                     "sources": sources, "unknown_in_strategy": unknown, "estimated_cost_usd": est})
    # desempate determinístico: mais métricas conhecidas, depois nome
    rows.sort(key=lambda r: (-r["score"], len(r["unknown_in_strategy"]), r["provider"], r["model"]))
    # v0.9.1 — exploração opcional (padrão desligada): sem ela, o roteador pode ficar preso no primeiro modelo barato
    # que deu certo, porque os outros nunca são observados (medido em scripts/modes_benchmark.py). Com
    # ``explore_min_calls=k``, candidatos com menos de k chamadas observadas vão para o topo (menos chamados primeiro),
    # e a explicação diz isso. Custa chamadas extras em modelos ainda desconhecidos — por isso é escolha do usuário.
    if explore_min_calls > 0:
        calls = {k: (c.get("stats") or {}).get("calls", 0) for k, c, _ in eligible}
        for r in rows:
            r["exploring"] = calls[r["key"]] < explore_min_calls
        rows.sort(key=lambda r: (not r["exploring"], calls[r["key"]] if r["exploring"] else 0))
    return {"strategy": strategy, "weights": weights, "ranking": rows, "excluded": excluded,
            "note": "pontuação = média ponderada das métricas normalizadas entre os candidatos (0 = pior, 1 = melhor); "
                    "métrica desconhecida recebe a média dos candidatos conhecidos"
                    + (f"; exploração ativa: modelos com menos de {explore_min_calls} chamadas observadas vêm primeiro"
                       if explore_min_calls > 0 else "")
                    + (f"; aprendizado UCB ({ucb}): modelos com poucas notas recebem bônus de incerteza" if ucb > 0 else "")}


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
