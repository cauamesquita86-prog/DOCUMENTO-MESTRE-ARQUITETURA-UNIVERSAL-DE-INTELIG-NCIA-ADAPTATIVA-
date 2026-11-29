"""Validação com provedores REAIS, executada pelo próprio dono das chaves, no computador dele.

    python -m maestro platform-admin validate-real --email voce@exemplo.com --max-usd 0.05

As chaves já estão no cofre local (cadastradas pela interface); este módulo as usa SÓ dentro do processo, para as
chamadas, e nunca as escreve em tela, relatório ou log. O relatório contém: provedor, modelo, estado de cada
verificação, latência, tokens e custo calculado — sem chave, sem e-mail, sem a dica da chave.

Segurança de custo: (1) só usa modelos com preço cadastrado OU indicados explicitamente com ``--model``; (2) cada
chamada pede no máximo 48 tokens de saída; (3) o orçamento "por execução" da conta é trocado temporariamente por
``--max-usd`` e restaurado no fim, mesmo em erro.
"""

from __future__ import annotations

import threading
import time
from typing import Any

from .providers import Cancelled, ProviderError

PROMPT = "Responda apenas com o número, sem texto: quanto é 17 * 23 + 4?"
EXPECTED = "395"
MAX_TOKENS = 48


def _is_local(base_url: str | None) -> bool:
    return bool(base_url) and any(h in base_url for h in ("127.0.0.1", "localhost", "[::1]"))


def _pick_model(m, uid: int, cred: dict, override: dict[str, str]) -> tuple[str | None, str]:
    names = [x["id"] for x in cred["models"]]
    if cred["provider"] in override:
        mod = override[cred["provider"]]
        return (mod, "escolhido por você") if mod in names else (None, f"modelo '{mod}' não está na lista do provedor")
    priced = [(m.store.price(uid, cred["provider"], n), n) for n in names]
    priced = [(p["in_per_1m"] + p["out_per_1m"], n) for p, n in priced if p]
    if priced:
        return min(priced)[1], "o mais barato entre os que têm preço cadastrado"
    return None, "nenhum modelo com preço cadastrado; cadastre o preço em Modelos ou use --model provedor=modelo"


def run_validation(m, uid: int, max_usd: float, override: dict[str, str] | None = None,
                   include_local: bool = False) -> dict[str, Any]:
    override = override or {}
    report: dict[str, Any] = {"started": time.time(), "max_usd": max_usd, "providers": [], "parallel": None,
                              "budget_check": None, "real": True}
    raw = {r["id"]: r for r in m.store.q("SELECT id, base_url FROM credentials WHERE user_id=?", (uid,))}
    creds = [c for c in m.credentials(uid) if include_local or not _is_local(raw[c["id"]]["base_url"])]
    if include_local and any(_is_local(raw[c["id"]]["base_url"]) for c in creds):
        report["real"] = False  # nunca rotular simulador como real
    old = m.store.budget(uid)
    m.store.set_budget(uid, max_usd, old["daily"], old["monthly"], old["confirm_unknown_cost"])
    chosen: list[dict] = []
    try:
        for c in creds:
            item: dict[str, Any] = {"provider": c["provider"], "checks": []}
            report["providers"].append(item)

            def add(name: str, ok: bool | None, detail: str, _item=item) -> None:
                _item["checks"].append({"check": name, "ok": ok, "detail": detail})

            t0 = time.time()
            try:
                v = m.test(uid, c["id"])
                add("autenticação", v["status"] == "conectada", f"{v['status']} — {v['status_detail']} ({time.time() - t0:.2f}s)")
            except Exception as exc:  # noqa: BLE001
                add("autenticação", False, str(exc))
                continue
            if v["status"] != "conectada":
                continue
            add("consulta de modelos", bool(v["models"]), f"{len(v['models'])} modelos")
            model, why = _pick_model(m, uid, v, override)
            if not model:
                add("modelo para o teste", None, why)
                continue
            item["model"], item["model_reason"] = model, why
            try:
                r = m.run(uid, {"mode": "single", "prompt": PROMPT, "max_tokens": MAX_TOKENS, "confirm_unknown_cost": True,
                                "targets": [{"credential_id": c["id"], "model": model}]})
                s = r["steps"][0]
                ok = s["status"] == "ok"
                add("tarefa real", ok and EXPECTED in (s.get("text") or ""),
                    (f"resposta contém {EXPECTED}" if ok and EXPECTED in s["text"] else f"estado {s['status']}: {(s.get('text') or s.get('error') or '')[:120]}"))
                add("latência registrada", s.get("latency_s") is not None, f"{s.get('latency_s')}s")
                add("custo registrado", s.get("cost_usd") is not None,
                    f"tokens {s.get('tokens_in')}/{s.get('tokens_out')} → US$ {s['cost_usd']:.6f}" if s.get("cost_usd") is not None
                    else "desconhecido (sem preço cadastrado para este modelo)")
                item["latency_s"], item["cost_usd"] = s.get("latency_s"), s.get("cost_usd")
                if ok:
                    chosen.append({"credential_id": c["id"], "model": model})
            except Exception as exc:  # noqa: BLE001 — ex.: orçamento recusou
                add("tarefa real", False, str(exc)[:200])
            prov, _row = m._provider(uid, c["id"])
            parts: list[str] = []
            try:
                rep = prov.chat_stream(model, "Responda curto.", PROMPT, parts.append, max_tokens=MAX_TOKENS)
                add("streaming", len(parts) >= 1 and "".join(parts) == rep.text, f"{len(parts)} pedaços recebidos")
            except Exception as exc:  # noqa: BLE001
                add("streaming", False, str(exc)[:200])
            ev = threading.Event()
            try:
                prov.chat_stream(model, "Escreva bastante.", "Conte de 1 a 200, um número por linha.",
                                 lambda _t, _ev=ev: _ev.set(), max_tokens=MAX_TOKENS, cancel=ev)
                add("cancelamento", None, "a resposta terminou antes de o cancelamento agir (resposta curta demais)")
            except Cancelled:
                add("cancelamento", True, "interrompido durante o fluxo; conexão fechada")
            except Exception as exc:  # noqa: BLE001
                add("cancelamento", False, str(exc)[:200])
            try:
                prov.chat("modelo-inexistente-maestro-teste", "s", "oi", max_tokens=8, timeout=30)
                add("tratamento de erro", False, "modelo inexistente foi aceito")
            except ProviderError as exc:
                add("tratamento de erro", True, f"{type(exc).__name__} reconhecido; mensagem sem a chave")
            del prov  # a chave decifrada só existiu dentro deste objeto
        if len(chosen) >= 2:
            t0 = time.time()
            try:
                r = m.run(uid, {"mode": "parallel", "prompt": PROMPT, "max_tokens": MAX_TOKENS, "confirm_unknown_cost": True,
                                "targets": chosen[:2]})
                sts = [s["status"] for s in r["steps"]]
                report["parallel"] = {"ok": all(x == "ok" for x in sts), "statuses": sts, "elapsed_s": round(time.time() - t0, 3),
                                      "comparison": (r.get("comparison") or {}).get("verdict")}
            except Exception as exc:  # noqa: BLE001
                report["parallel"] = {"ok": False, "error": str(exc)[:200]}
        priced = [x for x in chosen if m.store.price(uid, next(c["provider"] for c in creds if c["id"] == x["credential_id"]), x["model"])]
        if priced:
            m.store.set_budget(uid, 1e-9, old["daily"], old["monthly"], old["confirm_unknown_cost"])
            try:
                m.run(uid, {"mode": "single", "prompt": PROMPT, "max_tokens": MAX_TOKENS, "targets": priced[:1]})
                report["budget_check"] = {"ok": False, "detail": "execução acima do limite NÃO foi recusada"}
            except Exception as exc:  # noqa: BLE001
                report["budget_check"] = {"ok": "orçamento" in str(exc), "detail": str(exc)[:160]}
    finally:
        m.store.set_budget(uid, old["per_run"], old["daily"], old["monthly"], old["confirm_unknown_cost"])
    report["finished"] = time.time()
    report["total_cost_usd"] = round(sum(p.get("cost_usd") or 0 for p in report["providers"]), 6)
    return report


def to_markdown(rep: dict[str, Any]) -> str:
    tag = "REAL" if rep["real"] else "SIMULADOR (não conta como validação real)"
    L = [f"# Validação com provedores — {tag}", "",
         f"Data: {time.strftime('%Y-%m-%d %H:%M', time.localtime(rep['started']))} · teto por execução: US$ {rep['max_usd']} · "
         f"custo calculado total: US$ {rep['total_cost_usd']} (preço cadastrado × tokens informados; confira a fatura do provedor)", "",
         "| provedor | modelo | verificação | resultado | detalhe |", "|---|---|---|---|---|"]
    for p in rep["providers"]:
        for c in p["checks"]:
            res = {True: "APROVADO", False: "**FALHOU**", None: "não conclusivo"}[c["ok"]]
            L.append(f"| {p['provider']} | {p.get('model', '—')} | {c['check']} | {res} | {c['detail'].replace('|', '/')} |")
    par = rep["parallel"]
    L += ["", "Execução paralela (2 provedores): " + ("não executada (menos de 2 provedores aprovados)" if par is None else
          ("APROVADO" if par["ok"] else "**FALHOU**") + f" — {par}"),
          "Controle de orçamento: " + ("não testado (nenhum modelo com preço cadastrado)" if rep["budget_check"] is None else
          ("APROVADO" if rep["budget_check"]["ok"] else "**FALHOU**") + f" — {rep['budget_check']['detail']}"), "",
          "Este relatório não contém chaves, dicas de chave nem e-mail. Revise antes de compartilhar."]
    return "\n".join(L) + "\n"
