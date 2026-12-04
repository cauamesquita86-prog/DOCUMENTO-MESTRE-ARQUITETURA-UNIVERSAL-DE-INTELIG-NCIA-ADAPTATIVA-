"""Teste de mutação dirigido aos controles do AI_EXTERNAL_BRIDGE (sem rede, sem custo).

    python scripts/bridge_mutation_check.py    # ~10 s

Introduz um defeito de cada vez (controle financeiro, TLS, desafio, redação, redirecionamento...) e roda
tests/test_ai_bridge.py. "Morta" = algum teste falhou (bom); "VIVA" = lacuna de teste. Sai com código 1 se alguma
sobreviver. O arquivo original é sempre restaurado.
"""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
MUTATIONS = [
 ("src/maestro/bridge/core.py", "        if not confirm_paid:\n", "        if False:\n", "confirmação --confirm-paid"),
 ("src/maestro/bridge/core.py", "        if ceiling > cfg.max_usd:", "        if False:", "teto de custo"),
 ("src/maestro/bridge/core.py", "        if cfg.max_usd is None:", "        if False:", "--max-usd obrigatório"),
 ("src/maestro/bridge/core.py", "        if cfg.price_in is None or cfg.price_out is None:", "        if False:", "preços obrigatórios"),
 ("src/maestro/bridge/core.py", "        if cfg.base_url.rstrip(\"/\") != OFFICIAL_BASE:", "        if False:", "endpoint oficial"),
 ("src/maestro/bridge/core.py", "        if u.scheme != \"https\":", "        if False:", "TLS obrigatório"),
 ("src/maestro/bridge/core.py", "    r.states[\"ROUNDTRIP VALIDADO\"] = authentic and ch.check(reply.text)", "    r.states[\"ROUNDTRIP VALIDADO\"] = authentic", "verificação do desafio"),
 ("src/maestro/bridge/core.py", "        authentic = authentic and _host(cfg) == OFFICIAL_HOST", "        pass", "host oficial na autenticidade"),
 ("src/maestro/bridge/core.py", "            lock.mark_paid()  # ANTES", "            pass  # ANTES", "cooldown"),
 ("src/maestro/bridge/core.py", "                if not _transient(exc) or attempt == cfg.retries:", "                if attempt == cfg.retries:", "retry só transitório"),
 ("src/maestro/bridge/core.py", "    return _printable(redact(msg, (cfg.api_key,) if cfg.api_key else ())[:300])", "    return _printable(msg[:300])", "redação da chave"),
 ("src/maestro/bridge/core.py", "c if c.isprintable() else \" \"", "c", "remoção de controle"),
 ("src/maestro/bridge/core.py", "    with open(p, \"x\", encoding=\"utf-8\")", "    with open(p, \"w\", encoding=\"utf-8\")", "evidência exclusiva"),
 ("src/maestro/bridge/core.py", "        if ref and (cfg.price_in < ref[0] or cfg.price_out < ref[1]):", "        if False:", "piso de preço oficial"),
 ("src/maestro/platform/providers.py", "        out: dict[str, Any] = {\"max_completion_tokens\": max_tokens}", "        out: dict[str, Any] = {\"max_tokens\": max_tokens}", "campo max_completion_tokens"),
 ("src/maestro/platform/providers.py", "        if self.spec.id != \"openai\":", "        if False:", "max_tokens mantido em DeepSeek/xAI"),
 ("src/maestro/bridge/core.py", "        return {\"reasoning_effort\": \"none\"}", "        return {\"temperature\": 0}", "raciocínio desligado no modelo padrão"),
 ("src/maestro/bridge/core.py", "    if not cfg.simulated and MODEL_STATUS.get(cfg.model) == \"shut down\":", "    if False:", "recusa de modelo desligado"),
 ("src/maestro/bridge/core.py", "    \"gpt-4.1-mini\": (0.40, 1.60),", "    \"gpt-4.1-mini\": (0.15, 0.60),", "preço por modelo"),
 ("src/maestro/netsafe.py", "        return None  # vira HTTPError", "        return super().redirect_request(req, fp, code, msg, headers, newurl)  #", "recusa de redirecionamento"),
 ("src/maestro/platform/providers.py", "ch.get(\"finish_reason\"), _clean_id(r.get(\"id\")), rid)", "ch.get(\"finish_reason\"), None, rid)", "preservação do response_id"),
]
dead = 0
for f, a, b, name in MUTATIONS:
    p = ROOT / f
    orig = p.read_text()
    assert orig.count(a) == 1, (name, a)
    p.write_text(orig.replace(a, b))
    try:
        rc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider",  str(ROOT / "tests/test_ai_bridge.py"),
                             str(ROOT / "tests/test_openai_wire_contract.py")], cwd=ROOT,
                            capture_output=True).returncode
    finally:
        p.write_text(orig)
    dead += rc != 0
    print(("[morta] " if rc else "[VIVA ] ") + name)
print(f"{dead}/{len(MUTATIONS)} mutações da ponte detectadas")
sys.exit(0 if dead == len(MUTATIONS) else 1)
