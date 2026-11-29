#!/usr/bin/env python3
"""Auditoria dos 5 adaptadores + cenários multimodelo A–G — CONTRA O SIMULADOR LOCAL (não é validação real).

Exercita o caminho HTTP verdadeiro (cabeçalhos, JSON, SSE, códigos de erro) dos adaptadores de produção contra o
simulador de ``maestro.platform.simulator``. As RESPOSTAS são sintéticas: nada aqui mede a qualidade de uma IA real.

    python scripts/multimodel_scenarios.py                 # imprime e grava benchmarks/results/SCENARIOS.md
    python scripts/multimodel_scenarios.py --out /tmp/x    # outro diretório

Cada verificação vira uma linha APROVADO/FALHOU com a evidência observada. Código de saída 1 se alguma falhar.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from maestro.platform.providers import (PROVIDERS, AuthError, Cancelled, Provider, ProviderTimeout,  # noqa: E402
                                        RateLimited)
from maestro.platform.services import Maestro  # noqa: E402
from maestro.platform.simulator import Simulator  # noqa: E402

PIDS = ["openai", "anthropic", "gemini", "deepseek", "xai"]
RESULTS: list[dict] = []
DATA = ""


def check(group: str, name: str, fn) -> None:
    t0 = time.time()
    try:
        ev = fn()
        ok = True
    except Exception as exc:  # noqa: BLE001 — queremos registrar qualquer falha
        ok, ev = False, f"{type(exc).__name__}: {exc}"
    RESULTS.append({"group": group, "check": name, "ok": ok, "evidence": str(ev)[:300], "s": round(time.time() - t0, 3)})


def must(cond, ev):
    if not cond:
        raise AssertionError(ev)
    return ev


def wait_job(m, uid, jid, timeout=30):
    t = time.time()
    while time.time() - t < timeout:
        j = m.job(uid, jid).view()
        if j["finished"]:
            return j
        time.sleep(0.05)
    raise AssertionError("job não terminou")


def provider_audit(sim: Simulator, m: Maestro, uid: int) -> dict[str, int]:
    creds = {}
    for pid in PIDS:
        g = f"provedor:{pid}"
        base = sim.base_url(pid)

        def conn(pid=pid, base=base):
            c = m.connect(uid, pid, f"sim-{pid}", f"sim-key-{pid}-0001", base, trusted_base=True)
            creds[pid] = c["id"]
            return must(c["status"] == "conectada", f"{c['status']} — {c['status_detail']}")
        check(g, "credencial: conectar e validar autenticação", conn)

        def stored(pid=pid):
            row = m.store.q("SELECT secret, hint FROM credentials WHERE id=?", (creds[pid],))[0]
            return must(f"sim-key-{pid}-0001".encode() not in row["secret"] if isinstance(row["secret"], bytes)
                        else f"sim-key-{pid}-0001" not in row["secret"], f"cifrada no banco; dica {row['hint']}")
        check(g, "armazenamento: chave cifrada, só a dica fica legível", stored)

        p = Provider(PROVIDERS[pid], f"sim-key-{pid}-0001", base)
        check(g, "consulta de modelos", lambda p=p: must(p.list_models(), [x.id for x in p.list_models()]))
        model = p.list_models()[0].id
        check(g, "execução de uma tarefa", lambda p=p, model=model: must("42" in p.chat(model, "s", "Quanto é 6 * 7?").text, "42 na resposta"))

        def stream(p=p, model=model):
            parts = []
            r = p.chat_stream(model, "s", "Quanto é 6 * 7?", parts.append)
            return must(len(parts) > 1 and "".join(parts) == r.text, f"{len(parts)} pedaços; tokens {r.tokens_in}/{r.tokens_out}")
        check(g, "streaming (SSE)", stream)

        def bad(pid=pid, base=base):
            try:
                Provider(PROVIDERS[pid], "sim-bad-key-0001", base).list_models()
            except AuthError as e:
                return must("sim-bad-key-0001" not in str(e), f"AuthError sem eco da chave: {e}")
            raise AssertionError("chave inválida aceita")
        check(g, "erro de autenticação (401) reconhecido", bad)

        def limited(pid=pid, base=base, model=model):
            try:
                Provider(PROVIDERS[pid], "sim-429-key-0001", base).chat(model, "s", "oi")
            except RateLimited as e:
                return f"RateLimited: {e}"
            raise AssertionError("429 não reconhecido")
        check(g, "limite de taxa (429) reconhecido", limited)

        def tmo(pid=pid, base=base, model=model):
            try:
                Provider(PROVIDERS[pid], "sim-slow-key-0001", base).chat(model, "s", "oi", timeout=0.5)
            except ProviderTimeout as e:
                return f"ProviderTimeout: {e}"
            raise AssertionError("timeout não disparou")
        check(g, "timeout", tmo)

        def cancel(pid=pid, base=base, model=model):
            ev = threading.Event()
            threading.Timer(0.4, ev.set).start()
            t0 = time.time()
            try:
                Provider(PROVIDERS[pid], "sim-drip-key-0001", base).chat_stream(model, "s", "Quanto é 6 * 7?", lambda t: None, cancel=ev)
            except Cancelled as e:
                return must(time.time() - t0 < 2.5, f"interrompido em {time.time() - t0:.2f}s; parcial={bool(e.partial)}")
            raise AssertionError("não cancelou")
        check(g, "cancelamento durante streaming", cancel)

        def cost(pid=pid, model=model):
            m.set_price(uid, pid, model, 2.0, 8.0)
            r = m.run(uid, {"mode": "single", "prompt": "Quanto é 6 * 7?", "targets": [{"credential_id": creds[pid], "model": model}]})
            s = r["steps"][0]
            exp = (s["tokens_in"] * 2.0 + s["tokens_out"] * 8.0) / 1e6
            return must(s["cost_usd"] is not None and abs(s["cost_usd"] - exp) < 1e-9,
                        f"tokens {s['tokens_in']}/{s['tokens_out']} × preço cadastrado = US$ {s['cost_usd']:.8f} (registrado)")
        check(g, "estimativa e registro de custo", cost)
    return creds


def scenarios(sim: Simulator, m: Maestro, uid: int, creds: dict[str, int]) -> None:
    t = lambda pid, model: {"credential_id": creds[pid], "model": model}  # noqa: E731
    q = "Quanto é 17 * 23 + 4? Explique em uma frase."

    def a():
        r = m.run(uid, {"mode": "single", "prompt": q, "targets": [t("anthropic", "sim-claude-a")]})
        return must(r["status"] == "concluída" and "395" in r["steps"][0]["text"], r["steps"][0]["text"])
    check("cenário", "A — execução individual", a)

    targets = [t("openai", "sim-gpt-a"), t("openai", "sim-gpt-b"), t("gemini", "sim-gemini-a")]
    for pid, mdl in (("openai", "sim-gpt-a"), ("openai", "sim-gpt-b"), ("gemini", "sim-gemini-a")):
        m.set_price(uid, pid, mdl, 1.0, 4.0)

    def b():
        t0 = time.time()
        r = m.run(uid, {"mode": "parallel", "prompt": q, "targets": targets})
        return must(len(r["steps"]) == 3 and all(s["status"] == "ok" for s in r["steps"]),
                    f"3 respostas lado a lado em {time.time() - t0:.2f}s")
    check("cenário", "B — execução paralela", b)

    def c():
        r = m.run(uid, {"mode": "parallel", "prompt": q, "targets": targets})
        cmp_ = r["comparison"]
        return must("divergência" in cmp_["verdict"] and any("396" in p["numbers_only_in_b"] or "396" in p["numbers_only_in_a"]
                                                        for p in cmp_["pairs"]),
                    f"{cmp_['verdict']}; método: {cmp_['method']}")
    check("cenário", "C — comparação por critérios explícitos (sem nota inventada)", c)

    def d():
        r = m.run(uid, {"mode": "consolidate", "prompt": q, "targets": targets, "consolidator": t("anthropic", "sim-claude-a")})
        txt = r["consolidated"]["text"]
        return must("DIVERGÊNCIAS" in txt, "consolidação preserva a seção de divergências")
    check("cenário", "D — consolidação preservando divergências", d)

    def e():
        # notas do usuário: gpt-a acerta, gpt-b erra; preço: gemini mais barato
        r = m.run(uid, {"mode": "parallel", "prompt": "Quanto é 2 + 2?", "targets": targets})
        for s in r["steps"]:
            m.rate(uid, s["call_id"], 1 if "sim-gpt-b" not in s["label"] else 0)
        m.set_price(uid, "gemini", "sim-gemini-a", 0.1, 0.2)
        picks = {}
        for strat in ("quality", "cheapest", "fastest", "balanced"):
            rt = m.route(uid, {"strategy": strat})
            picks[strat] = rt["ranking"][0]["model"]
        must(picks["quality"] != "sim-gpt-b", picks)
        must(picks["cheapest"] in ("sim-gemini-a",), picks)
        return picks
    check("cenário", "E — roteamento muda conforme a estratégia (qualidade/custo/latência)", e)

    def f():
        spec = {"max_steps": 12, "steps": [
            {"id": "rascunho", "type": "model", "target": "auto", "role": "redator", "prompt": "Responda: {input}"},
            {"id": "revisao", "type": "model", "target": "auto", "role": "revisor", "prompt": "Revise: {steps.rascunho}"},
            {"id": "humano", "type": "approval", "message": "Entregar?"}, {"id": "fim", "type": "end"}]}
        wf = m.save_workflow(uid, "cenario-f", spec)
        run = m.start_workflow(uid, wf["id"], "Quanto é 6 * 7?", {"confirm_unknown_cost": True})
        must(run["status"] == "aguardando aprovação", run["status"])
        m2 = Maestro(DATA)  # "reinicia" o processo: o estado vem do banco
        persisted = m2.wf_run(uid, run["id"])
        must(persisted["status"] == "aguardando aprovação", persisted["status"])
        done = m2.decide_workflow(uid, run["id"], "approve")
        return must(done["status"] == "concluída", f"pausa persistida após reabrir; aprovado → {done['status']}")
    check("cenário", "F — workflow em etapas, persistência e retomada", f)

    def g():
        bad = m.connect(uid, "deepseek", "fora-do-ar", "sim-key-deepseek-0002", sim.base_url("deepseek"), trusted_base=True)
        m.set_price(uid, "deepseek", "sim-gpt-a", 1, 1)
        # simula indisponibilidade depois da conexão: aponta a credencial para uma porta fechada
        m.store.x("UPDATE credentials SET base_url=? WHERE id=?", ("http://127.0.0.1:9/v1", bad["id"]))
        r = m.run(uid, {"mode": "parallel", "prompt": q, "confirm_unknown_cost": True,
                        "targets": [t("anthropic", "sim-claude-a"), {"credential_id": bad["id"], "model": "sim-gpt-a"}]})
        st = {s["label"]: s["status"] for s in r["steps"]}
        must(list(st.values()).count("ok") == 1 and r["status"] != "falhou", st)
        return f"{st}; execução: {r['status']} (a falha de um provedor não derrubou o outro)"
    check("cenário", "G — falha de um provedor isolada", g)


def main() -> int:
    for st in (sys.stdout, sys.stderr):  # console do Windows (cp1252) não tem →, ±, —
        if hasattr(st, "reconfigure"):
            st.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "benchmarks", "results"))
    a = ap.parse_args()
    os.environ.pop("MAESTRO_MASTER_KEY", None)
    sim = Simulator()
    d = tempfile.mkdtemp(prefix="maestro-scen-")
    try:
        global DATA
        DATA = d
        m = Maestro(d)
        uid = m.store.create_user("cenarios@example.invalid", "senha-forte-123")
        creds = provider_audit(sim, m, uid)
        scenarios(sim, m, uid, creds)
    finally:
        sim.close()
    ok = sum(r["ok"] for r in RESULTS)
    lines = ["# Auditoria dos provedores e cenários multimodelo — SIMULADO", "",
             "> **Tudo abaixo roda contra o SIMULADOR LOCAL** (`maestro.platform.simulator`). O protocolo HTTP, a autenticação,",
             "> o SSE, os códigos de erro e o registro de custo são os de produção; as respostas são sintéticas.",
             "> **Isto não é validação com provedores reais** — para isso, veja `docs/VALIDACAO_REAL.md`.", "",
             f"Reproduzir: `python scripts/multimodel_scenarios.py` · resultado: **{ok}/{len(RESULTS)} verificações aprovadas**", "",
             "| grupo | verificação | resultado | evidência |", "|---|---|---|---|"]
    for r in RESULTS:
        lines.append(f"| {r['group']} | {r['check']} | {'APROVADO' if r['ok'] else '**FALHOU**'} | {r['evidence'].replace('|', '/')} |")
    lines += ["", "Limitações: o simulador não mede qualidade de resposta, latência real de rede, preços reais nem",
              "particularidades de cada provedor fora do protocolo (moderação, modelos novos, cotas de conta)."]
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "SCENARIOS.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    with open(os.path.join(a.out, "scenarios.json"), "w", encoding="utf-8") as fh:
        json.dump({"simulated": True, "passed": ok, "total": len(RESULTS), "results": RESULTS}, fh, ensure_ascii=False, indent=1)
    print("\n".join(lines))
    return 0 if ok == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
