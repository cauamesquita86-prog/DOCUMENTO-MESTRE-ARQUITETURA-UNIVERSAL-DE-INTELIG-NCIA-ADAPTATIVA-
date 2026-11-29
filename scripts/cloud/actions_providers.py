#!/usr/bin/env python3
"""Validação e benchmark com provedores REAIS dentro do GitHub Actions (disparado pelo celular).

Chaves: vêm SÓ de GitHub Secrets (OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY, DEEPSEEK_API_KEY, XAI_API_KEY),
são cifradas num banco temporário do próprio job e descartadas no fim. Nunca são impressas (o GitHub também as mascara).
Preços: do arquivo NÃO secreto ``cloud/precos.json`` (você edita pelo celular); sem preço, não há chamada paga.

Ações:
  verificar-chaves   — gratuito: autentica e lista os modelos de cada provedor com chave (nenhuma geração de texto)
  validar            — lista de verificação real (≈ 48 tokens por chamada; teto --max-usd por execução)
  benchmark-simulacao — mostra quantas chamadas o benchmark faria (nada é chamado)
  benchmark          — benchmark real com teto TOTAL --max-usd (exige --confirmar SIM)
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
ENV = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY",
       "deepseek": "DEEPSEEK_API_KEY", "xai": "XAI_API_KEY"}
MAX_USD_CEILING = 2.0


def out(md: str, path: str | None) -> None:
    print(md)
    for p in filter(None, (path, os.environ.get("GITHUB_STEP_SUMMARY"))):
        with open(p, "a", encoding="utf-8") as fh:
            fh.write(md + "\n")


def main() -> int:
    for st in (sys.stdout, sys.stderr):
        if hasattr(st, "reconfigure"):
            st.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("acao", choices=["verificar-chaves", "validar", "benchmark-simulacao", "benchmark"])
    ap.add_argument("--modelos", default="", help="ex.: 'openai=gpt-4o-mini anthropic=claude-3-5-haiku-latest'")
    ap.add_argument("--max-usd", type=float, default=0.05)
    ap.add_argument("--confirmar", default="")
    ap.add_argument("--precos", default=os.path.join(ROOT, "cloud", "precos.json"))
    ap.add_argument("--relatorio", default=os.path.join(ROOT, "relatorio-provedores.md"))
    ap.add_argument("--base-url", action="append", default=[], help=argparse.SUPPRESS)  # testes: provedor=url do simulador
    a = ap.parse_args()
    if not 0 < a.max_usd <= MAX_USD_CEILING:
        out(f"**Recusado:** max_usd deve estar entre 0 e {MAX_USD_CEILING} (dólares).", a.relatorio)
        return 1
    from maestro.platform.services import Maestro
    os.environ.pop("MAESTRO_MASTER_KEY", None)
    data = tempfile.mkdtemp(prefix="maestro-actions-")
    m = Maestro(data)
    pw = secrets.token_urlsafe(24)
    uid = m.store.create_user("actions@maestro.invalid", pw)
    bases = dict(x.split("=", 1) for x in a.base_url)
    models = dict(x.split("=", 1) for x in a.modelos.split() if "=" in x)
    try:
        prices = json.load(open(a.precos, encoding="utf-8")).get("precos", {})
    except FileNotFoundError:
        prices = {}
    for key, pr in prices.items():  # "provedor/modelo": {"entrada": x, "saida": y} (US$ por 1M tokens)
        prov, _, mod = key.partition("/")
        if isinstance(pr, dict) and pr.get("entrada") is not None and pr.get("saida") is not None:
            m.set_price(uid, prov, mod, float(pr["entrada"]), float(pr["saida"]))
    rows = []
    # Azure: endereço do recurso + chave (secret) OU identidade federada OIDC do GitHub (sem segredo guardado)
    for prov, pre in (("azure-openai", "AZURE_OPENAI"), ("azure-foundry", "AZURE_FOUNDRY")):
        ep = os.environ.get(f"{pre}_ENDPOINT", "").strip()
        if not ep:
            rows.append((prov, "não configurado", f"defina a variável {pre}_ENDPOINT (e {pre}_API_KEY ou a identidade OIDC)", ""))
            continue
        key, how = os.environ.get(f"{pre}_API_KEY", "").strip(), "chave (secret)"
        if not key and os.environ.get("AZURE_CLIENT_ID") and os.environ.get("AZURE_TENANT_ID"):
            from maestro.platform import azure
            try:
                key = "entra:" + azure.client_token(os.environ["AZURE_TENANT_ID"], os.environ["AZURE_CLIENT_ID"],
                                                    azure.COGNITIVE_SCOPE, assertion=azure.github_oidc_token())
                how = "identidade federada (OIDC, sem segredo)"
            except azure.AzureError as exc:
                rows.append((prov, "erro", f"OIDC: {str(exc)[:160]}", ""))
                continue
        if not key:
            rows.append((prov, "sem credencial", f"cadastre o secret {pre}_API_KEY ou configure AZURE_CLIENT_ID/AZURE_TENANT_ID (OIDC)", ""))
            continue
        try:
            sel = models.get(prov, "")
            c = m.connect(uid, prov, f"actions-{prov}", key, bases.get(prov) or ep, trusted_base=bool(bases.get(prov)),
                          deployments=sel or None)
            rows.append((prov, c["status"], c["status_detail"], f"{how}; implantações: " + ", ".join(x["id"] for x in c["models"])[:300]))
            if sel and not m.store.price(uid, prov, sel):
                rows[-1] = rows[-1][:3] + (rows[-1][3] + f" — sem preço em cloud/precos.json (\"{prov}/{sel}\")",)
        except Exception as exc:  # noqa: BLE001
            rows.append((prov, "erro", str(exc)[:200], ""))
        del key
    for prov, var in ENV.items():
        key = os.environ.get(var, "").strip()
        if not key:
            rows.append((prov, "sem chave", f"cadastre o secret {var}", ""))
            continue
        try:
            c = m.connect(uid, prov, f"actions-{prov}", key, bases.get(prov), trusted_base=bool(bases.get(prov)))
            names = [x["id"] for x in c["models"]]
            sel = models.get(prov, "")
            note = (f"modelo escolhido: {sel}" + ("" if sel in names else " — NÃO está na lista do provedor")) if sel else ""
            if sel and not m.store.price(uid, prov, sel):
                note += f" — sem preço em cloud/precos.json (\"{prov}/{sel}\")"
            rows.append((prov, c["status"], c["status_detail"], note))
            if a.acao == "verificar-chaves":
                rows[-1] = rows[-1][:3] + (note + (" · modelos: " + ", ".join(names[:40]) if names else ""),)
        except Exception as exc:  # noqa: BLE001
            rows.append((prov, "erro", str(exc)[:200], ""))
        del key
    real = not bases
    tag = "REAL" if real else "SIMULADOR (não conta como validação real)"
    md = [f"## Provedores — {a.acao} — {tag}", "", "| provedor | estado | detalhe | observação |", "|---|---|---|---|"]
    md += [f"| {p} | {s} | {d.replace('|', '/')} | {n.replace('|', '/')} |" for p, s, d, n in rows]
    out("\n".join(md) + "\n", a.relatorio)
    if a.acao == "verificar-chaves":
        return 0
    if a.acao == "validar":
        from maestro.platform.realcheck import run_validation, to_markdown
        rep = run_validation(m, uid, a.max_usd, models, include_local=not real)
        out(to_markdown(rep), a.relatorio)
        fails = [c for p in rep["providers"] for c in p["checks"] if c["ok"] is False]
        return 0 if rep["providers"] and not fails else 1
    sel = [f"{p}={mo}" for p, mo in models.items()]
    if len(sel) < 2:
        out("**Benchmark precisa de 2 a 4 modelos** em `modelos` (ex.: `openai=gpt-4o-mini anthropic=claude-3-5-haiku-latest`).",
            a.relatorio)
        return 1
    if a.acao == "benchmark" and a.confirmar.strip().upper() != "SIM":
        out("**Recusado:** benchmark real exige `confirmar = SIM`. Rode antes `benchmark-simulacao`.", a.relatorio)
        return 1
    m.store.close()
    cmd = [sys.executable, os.path.join(ROOT, "scripts", "real_benchmark.py"), "--email", "actions@maestro.invalid",
           "--data", data, "--max-usd", str(a.max_usd), "--yes", "--password-env", "MAESTRO_BENCH_PW",
           "--out", os.path.dirname(os.path.abspath(a.relatorio))]
    for x in sel:
        cmd += ["--model", x]
    if not real:
        cmd.append("--include-local")
    if a.acao == "benchmark-simulacao":
        cmd.append("--dry-run")
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       env={**os.environ, "MAESTRO_BENCH_PW": pw, **{v: "" for v in ENV.values()}})
    out("```\n" + (r.stdout[-6000:] or r.stderr[-3000:]) + "\n```", a.relatorio)
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
