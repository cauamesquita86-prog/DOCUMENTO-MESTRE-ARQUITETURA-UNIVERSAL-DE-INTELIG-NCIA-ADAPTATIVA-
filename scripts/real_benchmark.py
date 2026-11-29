#!/usr/bin/env python3
"""Benchmark com provedores REAIS — executado pelo dono das chaves, no computador dele.

    python scripts/real_benchmark.py --email voce@exemplo.com \\
        --model openai=gpt-4o-mini --model anthropic=claude-3-5-haiku-latest --max-usd 1.00 --dry-run
    (tire o --dry-run para executar)

* Usa as chaves JÁ cadastradas na interface (cofre local); nenhuma chave em arquivo, tela ou relatório.
* Tarefas GERADAS com resposta calculada por programa (nada de gabarito escrito à mão), 6 categorias, com
  conjuntos de CALIBRAÇÃO e AVALIAÇÃO separados por semente. Critério objetivo: a linha "RESPOSTA: x" bate com o valor.
* Modos comparados: cada modelo sozinho; paralelo com maioria; consolidação; roteamento (qualidade + UCB, com as
  notas da calibração dadas automaticamente pelo verificador); sequencial rascunho→revisão (fluxo em 2 etapas).
* Teto de gasto obrigatório (--max-usd): para assim que o gasto calculado o atingir. Exige preço cadastrado.
* Saída: benchmarks/results/REAL_<data>.md e .json, rotulados REAL. Com --include-local (só testes), rótulo SIMULADOR.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import random
import re
import statistics
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

SUFFIX = "\n\nPense o quanto precisar, mas termine com uma linha exatamente no formato: RESPOSTA: <valor>"


def gen_tasks(seed: int, per_cat: int) -> list[dict]:
    rng = random.Random(seed)
    out = []
    for _ in range(per_cat):
        a, b, c = rng.randint(12, 97), rng.randint(3, 19), rng.randint(2, 9)
        out.append({"cat": "resolucao_problemas", "answer": str(a * b - c * b),
                    "prompt": f"Uma loja vende {b} caixas por dia, cada uma com {a} itens. Por dia, {c} itens de cada caixa "
                              f"são descartados. Quantos itens úteis saem por dia?"})
        xs = [rng.randint(1, 30) for _ in range(6)]
        k = rng.randint(2, 4)
        code = f"xs = {xs}\nprint(sum(x * {k} for x in xs if x % 2 == 0) - max(xs))"
        out.append({"cat": "programacao", "answer": str(sum(x * k for x in xs if x % 2 == 0) - max(xs)),
                    "prompt": f"Qual é a saída exata deste programa Python?\n```python\n{code}\n```"})
        names = rng.sample(["Ana", "Bruno", "Carla", "Davi", "Elisa", "Fábio"], 4)
        vals = {n: rng.randint(1000, 9000) for n in names}
        doc = " ".join(f"O contrato de {n} tem valor de R$ {v}." for n, v in vals.items())
        top = max(vals, key=vals.get)
        out.append({"cat": "analise_documentos", "answer": top,
                    "prompt": f"Leia o texto e diga quem tem o contrato de MAIOR valor (só o nome).\nTexto: {doc}"})
        order = rng.sample(["P", "Q", "R", "S"], 4)
        facts = [f"{order[i]} chegou antes de {order[i + 1]}" for i in range(3)]
        rng.shuffle(facts)
        out.append({"cat": "raciocinio", "answer": order[-1],
                    "prompt": "Fatos: " + "; ".join(facts) + ". Quem chegou por último? (uma letra)"})
        items = [{"produto": f"item{j}", "qtd": rng.randint(1, 9), "preco": rng.randint(5, 60)} for j in range(4)]
        out.append({"cat": "pesquisa_estruturada", "answer": str(sum(i["qtd"] * i["preco"] for i in items)),
                    "prompt": "Dados em JSON: " + json.dumps(items) + "\nQual é o valor total (soma de qtd × preco)?"})
        d = [rng.randint(1, 6) for _ in range(3)]
        out.append({"cat": "planejamento", "answer": str(d[0] + max(d[1], d[2])),
                    "prompt": f"A tarefa A leva {d[0]} h. B leva {d[1]} h e C leva {d[2]} h; B e C só começam depois de A e "
                              f"podem rodar em paralelo. Qual o menor tempo total, em horas?"})
    for t in out:
        t["prompt"] += SUFFIX
    return out


def extract(text: str | None) -> str | None:
    if not text:
        return None
    m = re.findall(r"RESPOSTA:\s*\**\s*([^\s*.,;]+)", text, flags=re.I)
    if m:
        return m[-1].strip()
    nums = re.findall(r"-?\d+", text)  # tolerância: último número (registrado como formato não seguido)
    return nums[-1] if nums else None


def correct(t: dict, text: str | None) -> bool:
    got = extract(text)
    return got is not None and got.lower() == t["answer"].lower()


def main() -> int:
    for st in (sys.stdout, sys.stderr):
        if hasattr(st, "reconfigure"):
            st.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", required=True)
    ap.add_argument("--data", default=os.path.expanduser("~/.maestro-platform"))
    ap.add_argument("--model", action="append", required=True, metavar="PROVEDOR=MODELO", help="2 a 4 modelos")
    ap.add_argument("--max-usd", type=float, required=True, help="teto TOTAL de gasto calculado")
    ap.add_argument("--per-cat", type=int, default=3, help="tarefas por categoria na AVALIAÇÃO (calibração usa 1)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "benchmarks", "results"))
    ap.add_argument("--include-local", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--password-env", help=argparse.SUPPRESS)  # testes automatizados
    a = ap.parse_args()
    from maestro.platform.services import Maestro
    m = Maestro(a.data)
    pw = os.environ.get(a.password_env, "") if (a.password_env and a.include_local) else (getpass.getpass("senha da conta: ") if sys.stdin.isatty() else sys.stdin.readline().rstrip("\n"))
    uid = m.store.authenticate(a.email, pw)
    if not uid:
        print("e-mail ou senha incorretos")
        return 1
    raw = {r["id"]: r for r in m.store.q("SELECT id, provider, base_url FROM credentials WHERE user_id=?", (uid,))}
    local = lambda cid: bool(raw[cid]["base_url"]) and "127.0.0.1" in raw[cid]["base_url"]  # noqa: E731
    targets = []
    for spec in a.model:
        prov, _, mod = spec.partition("=")
        cid = next((c for c, r in raw.items() if r["provider"] == prov and (a.include_local or not local(c))), None)
        if cid is None or not mod:
            print(f"sem conexão {'real ' if not a.include_local else ''}para '{prov}' (cadastre na interface) ou modelo vazio")
            return 1
        if not m.store.price(uid, prov, mod):
            print(f"cadastre o preço de {prov}/{mod} em Modelos: sem preço não há como respeitar --max-usd")
            return 1
        targets.append({"credential_id": cid, "model": mod, "provider": prov, "label": f"{prov}/{mod}"})
    if not 2 <= len(targets) <= 4:
        print("use de 2 a 4 --model")
        return 1
    cal, ev = gen_tasks(100, 1), gen_tasks(1, a.per_cat)
    n_calls = (len(cal) + len(ev)) * len(targets) + len(ev) * (len(targets) + 1 + 1 + 2)
    print(f"{len(cal)} tarefas de calibração, {len(ev)} de avaliação, até {n_calls} chamadas; teto US$ {a.max_usd}.")
    if a.dry_run:
        print("--dry-run: nada foi chamado.")
        return 0
    if not a.yes and input("Chamadas REAIS e pagas. Digite SIM para continuar: ").strip().upper() != "SIM":
        return 1
    spent = 0.0
    rows: list[dict] = []

    def call(mode: str, t: dict, req: dict, split: str) -> dict | None:
        nonlocal spent
        if spent >= a.max_usd:
            return None
        t0 = time.time()
        try:
            r = m.run(uid, {"prompt": t["prompt"], "max_tokens": 400, "confirm_unknown_cost": False, **req})
        except Exception as exc:  # noqa: BLE001 — orçamento, provedor fora, etc.
            row = {"mode": mode, "split": split, "cat": t["cat"], "ok": False, "failed": True, "error": str(exc)[:120],
                   "latency_s": round(time.time() - t0, 3), "cost_usd": 0.0}
            rows.append(row)
            return row
        cost = r["cost"]["known_usd"]
        spent += cost
        final = (r.get("consolidated") or {}).get("text") if mode.startswith("consolida") else \
            (r["steps"][-1].get("text") if r["steps"] else None)
        if mode.startswith("paralelo"):
            votes = [extract(s.get("text")) for s in r["steps"] if s["status"] == "ok"]
            best = max(set(votes), key=votes.count) if votes else None
            final = f"RESPOSTA: {best}" if best and votes.count(best) * 2 > len(votes) else None
        row = {"mode": mode, "split": split, "cat": t["cat"], "ok": correct(t, final),
               "failed": all(s["status"] != "ok" for s in r["steps"]), "latency_s": r["elapsed_s"], "cost_usd": cost,
               "format_followed": bool(final and "RESPOSTA" in final.upper())}
        rows.append(row)
        if split == "calibração" and r["steps"] and r["steps"][0].get("call_id"):  # notas automáticas do verificador
            for s in r["steps"]:
                if s.get("call_id") and s["status"] == "ok":
                    m.rate(uid, s["call_id"], 1 if correct(t, s.get("text")) else 0)
        return row

    strip = lambda x: {"credential_id": x["credential_id"], "model": x["model"]}  # noqa: E731
    for t in cal:  # calibração: cada modelo sozinho, gerando as notas que o roteador usará
        for x in targets:
            call(f"individual {x['label']}", t, {"mode": "single", "targets": [strip(x)]}, "calibração")
    for t in ev:
        for x in targets:
            call(f"individual {x['label']}", t, {"mode": "single", "targets": [strip(x)]}, "avaliação")
        call("paralelo (maioria)", t, {"mode": "parallel", "targets": [strip(x) for x in targets]}, "avaliação")
        call("consolidação", t, {"mode": "consolidate", "targets": [strip(x) for x in targets],
                                 "consolidator": strip(targets[0])}, "avaliação")
        rk = m.route(uid, {"strategy": "quality", "ucb": 0.2})["ranking"]  # só entre os modelos do benchmark
        pick = [p for p in rk if any(p["credential_id"] == x["credential_id"] and p["model"] == x["model"] for x in targets)][:1]
        if pick:
            call("roteamento (qualidade + UCB)", t, {"mode": "single", "targets": [strip(pick[0])]}, "avaliação")
        call("sequencial rascunho→revisão", t, {"mode": "sequential", "targets": [strip(targets[0]), strip(targets[1])]},
             "avaliação")
    tag = "REAL" if not a.include_local else "SIMULADOR (não conta como resultado real)"
    evrows = [r for r in rows if r["split"] == "avaliação"]
    modes = sorted({r["mode"] for r in evrows}, key=lambda k: (not k.startswith("individual"), k))
    L = [f"# Benchmark com provedores — {tag}", "", f"Data: {time.strftime('%Y-%m-%d %H:%M')} · modelos: "
         + ", ".join(x["label"] for x in targets) + f" · gasto calculado: US$ {spent:.4f} (teto {a.max_usd})"
         + f" · avaliação: {len(ev)} tarefas ({a.per_cat} por categoria), sementes de calibração ≠ avaliação", "",
         "| modo | acerto | n | sem resposta | latência média (s) | custo médio (US$) | seguiu o formato |", "|---|---|---|---|---|---|---|"]
    for k in modes:
        rs = [r for r in evrows if r["mode"] == k]
        L.append(f"| {k} | {statistics.mean(r['ok'] for r in rs):.2f} | {len(rs)} | {sum(r['failed'] for r in rs)} | "
                 f"{statistics.mean(r['latency_s'] for r in rs):.2f} | {statistics.mean(r['cost_usd'] for r in rs):.5f} | "
                 f"{sum(r.get('format_followed', False) for r in rs)}/{len(rs)} |")
    L += ["", "Limitações: amostra pequena (diferenças de poucos pontos não são conclusivas); tarefas com resposta exata",
          "não medem qualidade de texto livre; uma execução por tarefa (sem medir variação entre repetições).",
          "Se o teto foi atingido, os modos finais podem ter n menor."]
    os.makedirs(a.out, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M")
    base = os.path.join(a.out, ("REAL_" if not a.include_local else "SIMULADO_REAL_BENCH_") + stamp)
    open(base + ".md", "w", encoding="utf-8").write("\n".join(L) + "\n")
    json.dump({"real": not a.include_local, "models": [x["label"] for x in targets], "spent_usd": spent, "rows": rows},
              open(base + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n".join(L))
    print(f"\nrelatório: {base}.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
