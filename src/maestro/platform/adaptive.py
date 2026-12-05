"""Roteamento adaptativo da plataforma: o ``AdaptiveRouter`` do núcleo aplicado aos modelos REAIS do usuário (N-02).

Antes, o roteador do núcleo (Thompson sampling descontado + Page-Hinkley) só operava sobre especialistas simulados,
e a plataforma ordenava modelos por média ponderada fixa. Este módulo liga os dois sem criar um caminho paralelo:

* **Elegibilidade e limites continuam no ``router.rank``** (conexão, exclusões, especialidade, contexto, custo máximo
  por chamada do orçamento). O adaptativo só REORDENA os elegíveis; nunca acrescenta um modelo que ``rank`` excluiu.
  A execução continua passando por ``Maestro.run`` → ``_macs_guard`` (kill switch / MACS) e pelo orçamento.
* **Sinal de aprendizado = nota explícita do usuário** (``ratings``, 0–1), por categoria. Resposta sem nota não
  ensina nada. Falha técnica (``status != 'ok'``) nunca vira "baixa qualidade": não pode receber nota e entra só
  na confiabilidade observada (``rank``) e no circuito abaixo.
* **Avaliações contaminadas são ignoradas**: só aprendem as etapas de resposta independente (``resposta``,
  ``respostas``). Consolidação e revisão cruzada dependem do texto de outros modelos; a nota delas não mede o modelo.
* **Estado = função pura do histórico** (replay determinístico das notas em ordem). Não há estado escondido para
  corromper: o mesmo banco produz a mesma política. **Rollback** = ``until`` (política como estava num instante).
  A decisão devolve ``state_hash`` (SHA-256 do estado) e o número de observações usadas: rastreável e reproduzível.
* **Proteção contra atualização incorreta**: uma nota por chamada (chave primária), só em chamada própria e bem
  sucedida (``Maestro.rate``); nota fora de [0, 1] é recusada; cada observação move a posterior em no máximo 1.
* **Circuito observado**: modelo com ≥ ``CIRCUIT_MIN`` chamadas recentes e taxa de falha técnica ≥ ``CIRCUIT_FAIL``
  vai para o fim (não é escolhido enquanto houver alternativa), com a razão na explicação.
* **Fallback seguro**: sem candidatos ou em qualquer erro interno, devolve a ordem de ``rank`` (estratégia
  "balanced") e diz por quê.

Limitação honesta: a categoria vem do pedido (``category``) ou da especialidade (``tag``); não há classificação
automática de texto. Sem categoria, tudo cai em ``geral``.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from ..routing import AdaptiveRouter
from ..specialists import Specialist
from ..types import Task

LEARNING_STEPS = ("resposta", "respostas")
CIRCUIT_MIN = 3
CIRCUIT_FAIL = 0.5
CIRCUIT_WINDOW = 10
# Custo do replay limitado (N-06): com desconto γ=0,98 por atualização no contexto, uma nota com mais de ~1000
# atualizações depois pesa < 2·10⁻⁹ na posterior; 5000 notas mais recentes reproduzem o estado na prática e mantêm
# a reconstrução em ~25 ms (medido: 20 000 notas ≈ 100 ms). O corte é informado em ``learning.truncated``.
REPLAY_MAX = 5000
_CAT = re.compile(r"[a-z][a-z0-9_]{0,30}(\.[a-z0-9_]{1,30})?")


def category_of(opts: dict[str, Any]) -> str:
    raw = opts.get("category") or opts.get("tag") or "geral"
    cat = str(raw).strip().lower()
    if not _CAT.fullmatch(cat):
        raise ValueError("categoria inválida (ex.: 'codigo' ou 'codigo.python')")
    return cat


class _Arm(Specialist):
    """Braço do bandit: um modelo de uma conexão. Não executa nada (a execução é do orquestrador)."""

    kind = "llm"

    def solve(self, task, attempt=0):  # pragma: no cover - nunca chamado
        raise RuntimeError("braço de roteamento não executa tarefas")


def _norm(x: float | None, hi: float) -> float:
    return 0.0 if x is None or hi <= 0 else min(1.0, max(0.0, float(x) / hi))


def learning_rows(store, user_id: int, until: float | None = None) -> list[dict[str, Any]]:
    """Observações que podem ensinar: notas do próprio usuário em respostas independentes e bem sucedidas."""
    sql = ("SELECT r.call_id, r.score, r.created AS rated, c.provider, c.model, c.latency, c.cost_est, c.cost_known, "
           "COALESCE(rc.category, 'geral') AS category FROM ratings r JOIN calls c ON c.id = r.call_id "
           "LEFT JOIN run_categories rc ON rc.run_id = c.run_id "
           "WHERE r.user_id = ? AND c.user_id = ? AND c.status = 'ok' AND c.step IN (?, ?)")
    args: list[Any] = [user_id, user_id, *LEARNING_STEPS]
    if until is not None:
        sql += " AND r.created <= ?"
        args.append(float(until))
    rows = store.q(sql + " ORDER BY r.created DESC, r.call_id DESC LIMIT ?", (*args, REPLAY_MAX + 1))
    rows.reverse()  # replay em ordem cronológica
    return rows


def build(store, user_id: int, until: float | None = None, seed_extra: int = 0) -> tuple[AdaptiveRouter, dict[str, Any]]:
    rows = learning_rows(store, user_id, until)
    truncated = len(rows) > REPLAY_MAX
    rows = rows[1:] if truncated else rows
    max_cost = max([r["cost_est"] for r in rows if r["cost_known"] and r["cost_est"]] or [0.0])
    max_lat = max([r["latency"] for r in rows if r["latency"]] or [0.0])
    seed = int(hashlib.sha256(f"{user_id}:{len(rows)}:{seed_extra}".encode()).hexdigest()[:12], 16)
    ar = AdaptiveRouter(cost_weight=0.1, latency_weight=0.1, discount=0.98, change_detection=True, seed=seed)
    for r in rows:
        key = f"{r['provider']}|{r['model']}"
        cost = _norm(r["cost_est"], max_cost) if r["cost_known"] else 0.0
        ar.update(r["category"], key, float(r["score"]), cost, _norm(r["latency"], max_lat))
    # hash do que foi APRENDIDO (parâmetros, estatísticas, detectores) — sem o gerador aleatório, cuja semente muda
    # a cada execução para que a exploração não se repita
    learned = {k: v for k, v in ar.state_dict().items() if k != "rng_state"}
    state = json.dumps(learned, sort_keys=True, default=str)
    meta = {"observations": len(rows), "state_hash": hashlib.sha256(state.encode()).hexdigest(),
            "regime_changes": list(ar.events), "truncated": truncated, "max_cost": max_cost, "max_latency": max_lat}
    return ar, meta


def _circuit(store, user_id: int) -> dict[str, tuple[int, int]]:
    out: dict[str, tuple[int, int]] = {}
    for r in store.q("SELECT provider, model, status FROM calls WHERE user_id=? ORDER BY id DESC LIMIT 500", (user_id,)):
        k = f"{r['provider']}|{r['model']}"
        n, bad = out.get(k, (0, 0))
        if n < CIRCUIT_WINDOW:
            out[k] = (n + 1, bad + (r["status"] != "ok"))
    return out


def rerank(store, user_id: int, ranked: dict[str, Any], category: str, until: float | None = None,
           seed_extra: int = 0) -> dict[str, Any]:
    """Reordena ``ranked['ranking']`` (saída de ``router.rank``) pelo bandit. Nunca acrescenta candidatos."""
    base = list(ranked["ranking"])
    res = dict(ranked, strategy="adaptive", baseline=[r["key"] for r in base], category=category)
    if not base:
        res["note"] = "adaptativo: nenhum candidato elegível (ver exclusões)"
        return res
    try:
        ar, meta = build(store, user_id, until, seed_extra)
        circ = _circuit(store, user_id)
        hi = max([x.get("estimated_cost_usd") or 0.0 for x in base] + [meta["max_cost"]])
        arms = [_Arm(f"{r['provider']}|{r['model']}", (category,), _norm(r.get("estimated_cost_usd"), hi), 0.0)
                for r in base]
        _, scores = ar.select(Task(id="route", category=category, payload=None), arms)
        expl = {e["specialist"]: e for e in ar.explain(category, arms)}

        def opened(r):
            n, bad = circ.get(f"{r['provider']}|{r['model']}", (0, 0))
            return n >= CIRCUIT_MIN and bad / n >= CIRCUIT_FAIL

        ordered = sorted(base, key=lambda r: (opened(r), -scores[f"{r['provider']}|{r['model']}"], r["key"]))
        rows = []
        for r in ordered:
            name = f"{r['provider']}|{r['model']}"
            e = expl[name]
            n, bad = circ.get(name, (0, 0))
            rows.append(dict(r, score=round(scores[name], 4), adaptive={
                "sampled_utility": round(scores[name], 4), "mean_quality": round(e["mean_quality"], 4),
                "alpha": round(e["alpha"], 3), "beta": round(e["beta"], 3), "uncertainty": round(e["uncertainty"], 4),
                "recent_calls": n, "recent_failures": bad,
                "circuit_open": opened(r)}))
        res.update(ranking=rows, learning=meta,
                   note=(f"adaptativo (Thompson sampling descontado + Page-Hinkley) na categoria '{category}' com "
                         f"{meta['observations']} nota(s) de respostas independentes; elegibilidade e limites de "
                         "custo vêm do ranking 'balanced'; modelos com circuito aberto vão para o fim"))
    except Exception as exc:  # fallback seguro: a ordem determinística de rank
        res.update(fallback=True, note=f"adaptativo indisponível ({type(exc).__name__}); usada a ordem 'balanced'")
    return res
