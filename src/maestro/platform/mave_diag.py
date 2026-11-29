"""MAVE 2.0 — diagnóstico causal: falhas → problemas correlacionados → hipóteses de causa com evidência e confiança.

Regras:
* Todo diagnóstico nasce como ``HIPÓTESE``. Só vira ``CONFIRMADA`` quando uma intervenção dirigida à causa é aplicada
  e o problema desaparece na reverificação independente (registrado pelo motor, não aqui).
* Falhas com a mesma assinatura (tipo de erro + mensagem normalizada, ou mesmo quadro de código do projeto) são
  agrupadas como **causa comum provável**, em vez de virarem N problemas independentes.
* Quando nada sustenta uma causa, o resultado é ``INCONCLUSIVO`` — nunca um palpite apresentado como fato.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

FAILED_LINE = re.compile(r"^(FAILED|ERROR) (\S+?)(?: - (.*))?$")
FRAME = re.compile(r"^([\w./\\-]+\.py):(\d+): (\w+(?:Error|Exception|Exit|Interrupt)?)\b")
NOMOD = re.compile(r"No module named ['\"]([\w.]+)['\"]")
NETWORK = re.compile(r"Connection refused|ConnectionRefusedError|Name or service not known|getaddrinfo failed|"
                     r"OperationalError|could not connect", re.I)


def extract(text: str, cap: int = 400) -> list[str]:
    """Linhas diagnósticas da saída COMPLETA (antes de truncar a evidência)."""
    out = [ln.rstrip() for ln in text.splitlines() if FAILED_LINE.match(ln) or FRAME.match(ln) or NOMOD.search(ln)
           or NETWORK.search(ln) or re.match(r"^E\s+\w+(Error|Exception)", ln)]
    return out[:cap]


def _norm(msg: str) -> str:
    msg = re.sub(r"0x[0-9a-f]+|\b\d+(\.\d+)?\b", "N", msg or "")
    msg = re.sub(r"(['\"]).*?\1", "'…'", msg)
    return msg.strip()[:160]


def diagnose(lines: list[str], command: str, arch=None, check_id: str = "") -> list[dict[str, Any]]:
    fails = []
    for ln in lines:
        m = FAILED_LINE.match(ln)
        if m:
            kind, node, msg = m.group(1), m.group(2), m.group(3) or ""
            etype = (re.match(r"(\w+(?:Error|Exception))", msg) or [None, kind])[1]
            fails.append({"node": node, "type": etype, "msg": msg})
    frames = [FRAME.match(ln).groups() for ln in lines if FRAME.match(ln)]
    project_frames = [(f, int(n), e) for f, n, e in frames if "site-packages" not in f and "/lib/python" not in f]
    missing = sorted({m.group(1) for ln in lines for m in [NOMOD.search(ln)] if m})
    network = [ln for ln in lines if NETWORK.search(ln)][:5]

    groups: dict[str, list[dict]] = {}
    for f in fails:
        sig = f"{f['type']}|{_norm(f['msg'])}"
        groups.setdefault(sig, []).append(f)
    issues = []

    def mk(desc, cause, confidence, evidence, affected, alternatives, fixes, risks, proof, location=None, severity="média"):
        sig = hashlib.sha256(f"{check_id}|{cause}|{location}".encode()).hexdigest()[:12]
        comp = arch.owner_of(location.split(":")[0]) if (arch and location) else None
        impact = arch.impact(comp) if (arch and comp) else None
        issues.append({"id": f"P-{sig}", "description": desc, "location": location, "component": comp,
                       "evidence": evidence[:12], "reproduction": command, "affected": affected[:30],
                       "affected_count": len(affected), "impact": (impact or {}).get("risk_reason"),
                       "severity": severity, "probable_cause": cause, "confidence": confidence,
                       "status": "HIPÓTESE" if confidence != "nenhuma" else "INCONCLUSIVO",
                       "alternatives": alternatives, "fix_options": fixes, "fix_risks": risks, "proof_needed": proof})

    if missing:
        aff = [f["node"] for f in fails if any(x in f["msg"] for x in missing)] or [f["node"] for f in fails]
        mk(f"Módulo(s) ausente(s) no ambiente: {', '.join(missing)}",
           f"dependência não instalada ou nome de módulo incorreto: {', '.join(missing)}",
           "alta" if len(aff) >= 2 else "média", [ln for ln in lines if NOMOD.search(ln)], aff,
           ["o módulo foi renomeado/movido no projeto", "ambiente virtual diferente do esperado"],
           ["instalar a dependência no ambiente isolado (permissão 'instalar dependências')", "corrigir o import"],
           ["instalar versão incompatível", "mascarar erro de empacotamento"],
           ["reexecutar os testes afetados após instalar; todos devem coletar e passar"], severity="alta")
    if network:
        mk("Falhas de conexão com serviço externo/banco", "serviço necessário indisponível no ambiente de teste",
           "média", network, [f["node"] for f in fails if NETWORK.search(f["msg"])],
           ["configuração de endereço/porta errada", "credencial ausente"],
           ["iniciar o serviço declarado (maestro-validate.json) ou usar o modo simulado do projeto"],
           ["testar contra serviço real sem autorização"], ["health check do serviço antes dos testes"], severity="alta")
    for sig, fs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        if missing and all(any(x in f["msg"] for x in missing) for f in fs):
            continue
        loc = next((f"{p}:{n}" for p, n, e in project_frames if e and e in sig.split("|")[0]), None) or \
            next((f"{p}:{n}" for p, n, _e in project_frames if not re.search(r"(^|/)tests?/|test_", p)), None)
        typ, msg = sig.split("|", 1)
        if len(fs) >= 2:
            mk(f"{len(fs)} testes falham com a mesma assinatura ({typ})", f"causa comum provável: {typ}: {msg or '(sem mensagem)'}",
               "média" if loc else "baixa", [f"{f['node']} - {f['msg']}" for f in fs], [f["node"] for f in fs],
               ["coincidência de mensagem genérica (ex.: AssertionError sem texto)", "várias causas com o mesmo sintoma"],
               ["investigar o código no local indicado e corrigir a causa compartilhada"], ["corrigir só um teste e mascarar os demais"],
               [f"os {len(fs)} testes devem passar após UMA correção na causa comum"], loc, "alta")
        else:
            f = fs[0]
            informative = bool(msg) and msg.strip() != typ  # "AssertionError" sozinho não explica nada
            mk(f"Teste falhou: {f['node']}", f"{typ}: {msg}" if informative else "INCONCLUSIVO: falha sem mensagem explicativa",
               "baixa" if informative else "nenhuma", [f"{f['node']} - {f['msg']}"], [f["node"]],
               ["o teste está desatualizado em relação a uma mudança intencional", "dado de teste instável"],
               ["examinar o comportamento do componente no local indicado"], ["alterar o teste para passar (proibido)"],
               [f"{f['node']} deve passar sem alteração do teste"], loc)
    return issues
