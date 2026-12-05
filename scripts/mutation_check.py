"""Teste de mutação dirigido: introduz um defeito de cada vez nos controles críticos e verifica se a suíte o detecta.

    python scripts/mutation_check.py          # ~2–3 min

Cada mutação reproduz um defeito plausível (controle de segurança removido, timeout que não mata, etc.).
"Morta" = algum teste falhou (bom). "Sobrevivente" = nenhum teste percebeu (lacuna de teste).
O arquivo original é sempre restaurado, inclusive em caso de interrupção.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MUTANTS = [
    # --- fase final: efeitos externos, custos, kill switch, cadeia multiprocesso, exclusão, prontidão ---
    ("workqueue.py", "            if row is not None and not retry_uncertain:\n", "            if False:\n", "tests/test_workqueue.py", "efeito iniciado e não confirmado é repetido"),
    ("workqueue.py", "            if row is not None and row[0] == \"done\":", "            if False:", "tests/test_workqueue.py", "efeito concluído executado de novo na reentrega"),
    ("platform/orchestrator.py", "        return float(res[\"cost_usd\"]) if res.get(\"cost_usd\") is not None and st == \"estimated\" else (est or 0.0)", "        return float(res.get(\"cost_usd\") or 0.0)", "tests/test_platform.py", "possivelmente cobrado gravado como zero"),
    ("platform/providers.py", "    return v if 0 <= v <= MAX_USAGE_TOKENS else None", "    return v", "tests/test_platform.py tests/test_ai_bridge.py", "tokens negativos/enormes aceitos"),
    ("feedback.py", "                and os.environ.get(\"MAESTRO_CUSUM_KILL\", \"\").strip() not in (\"1\", \"true\", \"yes\"))", "                and True)", "tests/test_feedback_trust.py", "kill switch do CUSUM sem efeito"),
    ("memory.py", "            self._db.execute(\"BEGIN IMMEDIATE\")\n            try:\n                prev = self._last_hash()", "            try:\n                prev = self._last_hash()", "tests/test_memory_retention.py", "cadeia de hash lida fora da transação (bifurca)"),
    ("platform/services.py", "        for pid in mave_ids:\n            self._mave_wipe_workspace(pid)\n", "", "tests/test_tenant_isolation.py", "exclusão de conta deixa arquivos MAVE"),
    ("server.py", "        if self.conn_slots._value <= 0:  # type: ignore[attr-defined]\n            return False", "        if False:\n            return False", "tests/test_server.py", "readiness ignora conexões esgotadas"),
    # --- fase de maturidade: fila, retenção, CUSUM, política de repetição segura ---
    ("workqueue.py", "WHERE id = ? AND token = ? AND status = 'leased'\",\n                             (json.dumps(", "WHERE id = ? AND status = 'leased'\",\n                             (json.dumps(", "tests/test_workqueue.py", "cerca ignorada: worker com lease vencido sobrescreve"),
    ("workqueue.py", "            if row:  # mensagem repetida: idempotente\n                return row[0]\n", "", "tests/test_workqueue.py", "mensagem repetida duplica tarefa"),
    ("workqueue.py", "                if n >= self.max_pending:", "                if False:", "tests/test_workqueue.py", "sem backpressure"),
    ("memory.py", "                if self._n_eps > self.max_episodes * (1.0 + self.compact_slack):", "                if False:", "tests/test_memory_retention.py", "retenção por volume desligada"),
    ("memory.py", "                    \" sum_latency, errors, first_ts, last_ts)\"", "                    \" sum_latency, errors, first_ts, last_ts) SELECT * FROM (SELECT 1) WHERE 0 AND\"", "tests/test_memory_retention.py", "compactação sem agregar (perde conhecimento)"),
    ("feedback.py", "            if c > self.cusum_h and key not in self.quarantined:", "            if False:", "tests/test_feedback_trust.py", "CUSUM sem efeito"),
    ("feedback.py", "        hot = category is not None and (not self.usable(category) or self.suspicious(category))", "        hot = category is not None and not self.usable(category)", "tests/test_feedback_trust.py", "sem auditoria extra sob suspeita"),
    ("platform/orchestrator.py", "transient = isinstance(exc, RateLimited) or code == 503 or (uncertain and RETRY_AFTER_TIMEOUT)", "transient = isinstance(exc, (RateLimited, ProviderTimeout)) or code in (502, 503, 504)", "tests/test_platform.py", "repete após timeout (cobrança dupla)"),
    ("platform/orchestrator.py", "                 or (maybe_billed and res[\"cost_usd\"] is None)\n", "", "tests/test_platform.py", "talvez cobrado registrado como zero"),
    ("bridge/core.py", "    if isinstance(exc, ProviderTimeout) or status in (502, 504):\n        return False\n", "", "tests/test_ai_bridge.py", "bridge repete após timeout"),
    ("server.py", 'if self.headers.get("X-Maestro-Request") != "1":', 'if False:', "tests/test_server.py", "sem cabeçalho anti-CSRF"),
    ("server.py", "if origin and origin.split", "if False and origin.split", "tests/test_server.py", "sem verificação de Origin"),
    ("server.py", "if not 0 <= length <= MAX_BODY:", "if not 0 <= length <= MAX_BODY * 1000:", "tests/test_server.py", "sem limite de corpo"),
    ("server.py", "if len(q) >= limit:", "if len(q) >= limit * 1000:", "tests/test_server.py", "sem limite de requisições"),
    ("server.py", "if not self.conn_slots.acquire(blocking=False):", "if False:", "tests/test_server.py", "sem teto de conexões"),
    ("server.py", "while len(mine) >= MAX_SESSIONS_PER_CLIENT:", "while False:", "tests/test_server.py", "sem cota de sessões por cliente"),
    ("server.py", "if not sem.acquire(blocking=False):", "if not sem.acquire(blocking=True):", "tests/test_server.py", "sem 503 quando ocupado"),
    ("isolation.py", '            self._kill(reason="execution_timeout")\n', "", "tests/test_isolation.py", "timeout que não mata o processo"),
    ("isolation.py", "    _watch_parent()\n    try:", "    try:", "tests/test_isolation.py", "filho sem vigia do pai (órfão)"),
    # o defeito original (v0.4) tinha as DUAS ausências; remover só uma delas é quase equivalente (a outra ainda protege)
    ("isolation.py", "t_wait = time.monotonic()\n        if not self._lock.acquire(timeout=timeout):", "t_wait = time.monotonic()\n        if not self._lock.acquire():",
     "tests/test_isolation.py", "fila sem prazo",
     [("return self._solve_locked(task, attempt, timeout - (time.monotonic() - t_wait))", "return self._solve_locked(task, attempt, timeout)")]),
    ("coordinator.py", "                self._reserved += per_call\n", "", "tests/test_concurrency.py", "sem reserva atômica de orçamento"),
    ("coordinator.py", 'return "busy"', 'return "timeout"', "tests/test_isolation.py", "ocupado tratado como defeito"),
    ("memory.py", "            if prev != expected_prev or _row_digest(prev, *r[1:14]) != h:",
     "            if False:", "tests/test_persistence.py tests/test_showcase.py", "cadeia de hash não verificada"),
    ("platform/vault.py", 'if d.get("u") != user_id:', "if False:", "tests/test_platform.py", "cofre sem amarração ao dono"),
    ("platform/orchestrator.py", 'rows = self.store.q("SELECT * FROM credentials WHERE id = ? AND user_id = ?", (cred_id, user_id))',
     'rows = self.store.q("SELECT * FROM credentials WHERE id = ?", (cred_id,))', "tests/test_platform.py", "credencial de outro usuário utilizável"),
    ("platform/orchestrator.py", 'clean = str(text).replace("<<<", "‹‹‹").replace(">>>", "›››")', "clean = str(text)",
     "tests/test_platform.py", "marcadores de dado não neutralizados"),
    ("platform/services.py", "if last and int(last[0]['value']) >= step:".replace("'", "\""), "if False:",
     "tests/test_platform_v07.py", "código 2FA reutilizável"),
    ("platform/services.py", 'r = self.store.q("SELECT * FROM projects WHERE id=? AND user_id=?", (p, user_id))',
     'r = self.store.q("SELECT * FROM projects WHERE id=?", (p,))', "tests/test_platform_v07.py", "projeto de outro usuário acessível"),
    ("platform/services.py", 'if st["executed"] >= spec["max_steps"]:', "if False:", "tests/test_platform_v07.py",
     "workflow sem limite de etapas"),
    ("platform/store.py", "        self.end_all_sessions(user_id)  # troca de senha derruba todas as sessões\n", "",
     "tests/test_platform_v07.py", "troca de senha não encerra sessões"),
    ("server.py", "    return name in LOOPBACK_NAMES or name in {e.lower() for e in extra}", "    return True",
     "tests/test_v08_security.py", "sem proteção contra DNS rebinding"),
    ("platform/services.py", "AND user_id=? AND status='interrompida'\",", "AND user_id=?\",", "tests/test_platform_v08.py",
     "retomada de workflow não atômica (execução duplicada)"),
    ("platform/orchestrator.py", '                if job is not None and job.cancel.is_set():\n                    raise Cancelled("cancelado antes do envio (o provedor não foi chamado)")\n', "",
     "tests/test_platform_v08.py", "cancelamento ainda envia chamadas pendentes"),
    ("platform/providers.py", "        if exc.code in (401, 403) or (exc.code == 400 and", "        if exc.code in (401, 403) or (False and",
     "tests/test_v08_security.py", "Gemini 400 de chave inválida não reconhecido"),
    ("platform/orchestrator.py", "self.vault = Vault(data_dir, allow_create=not has_secrets)", "self.vault = Vault(data_dir)",
     "tests/test_v09_robustness.py", "chave mestra perdida substituída em silêncio"),
    ("platform/orchestrator.py", "spent_d + pending + k", "spent_d + k",
     "tests/test_v09_robustness.py", "orçamento sem reserva concorrente"),
    ("platform/store.py", "SUM(cost_nusd)", "SUM(cost_nusd) * 0",
     "tests/test_platform_v07.py", "gasto em nano-dólar ignorado (N-23)"),
    ("platform/store.py", '"UPDATE budget_reservations SET nusd = "', '"UPDATE budget_reservations SET usd = usd WHERE 0 AND nusd = "',
     "tests/test_platform_v07.py", "reservas antigas não convertidas na migração v11 (N-23)"),
    ("resilience.py", "self.failures >= self.failure_threshold", "self.failures > self.failure_threshold",
     "tests/test_properties.py tests/test_isolation.py", "circuito abre uma falha tarde"),
    # MAVE 2.0: controles de integridade da correção automática
    ("platform/mave.py", "cand = [f for f in flagged if f not in excluded[\"testes (protegidos)\"] and f not in pre_dirty]",
     "cand = [f for f in flagged if f not in excluded[\"testes (protegidos)\"]]",
     "tests/test_mave2.py", "MAVE sobrescreve mudanças de terceiros"),
    ("platform/mave.py", "                        self.rollback(fix)  # desfaz só os arquivos desta correção", "                        pass",
     "tests/test_mave2.py", "MAVE não reverte correção que causou regressão"),
    ("platform/mave.py", "        if len(cand) > limit:", "        if False:",
     "tests/test_mave2.py", "MAVE aplica correção ampla sem autorização"),
    # analisadores de outras linguagens: inferência nunca vira fato
    ("platform/mave_langs.py", '                if kind == "não resolvido":', '                if False:',
     "tests/test_mave_langs.py", "importação com caminho calculado tratada como dependência confirmada"),
    ("platform/mave_langs.py", 'edges = {a: [b for b, e in ds.items() if e["kind"] == "estático"]', 'edges = {a: [b for b, e in ds.items() if True]',
     "tests/test_mave_langs.py", "import dinâmico fecha ciclo de carga"),
    # decisão humana: aprovação nunca amplia o escopo
    ("platform/mave.py", "            cand = [f for f in cand if f in allowed]", "            pass",
     "tests/test_mave2.py", "correção aprovada toca arquivos fora da proposta"),
    ("platform/services.py", '        if fix.get("decision"):', "        if False:",
     "tests/test_mave2.py", "proposta decidida mais de uma vez"),
    ("platform/trials.py", "        with self.s.tx():", "        if True:", "tests/test_trials_redeem_atomic.py",
     "resgate de convite sem transação"),
    ("platform/store.py", "        with self.tx():  # tudo ou nada", "        with self._lock:  # tudo ou nada",
     "tests/test_trials_redeem_atomic.py", "exclusão de conta sem transação"),
    ("platform/macs.py", "        with self.store.tx():\n            self.store.x(\"INSERT INTO macs_state",
     "        if True:\n            self.store.x(\"INSERT INTO macs_state", "tests/test_macs.py", "interrupção não atômica"),
    ("platform/macs.py", "        h = self.halted(user_id)  # revalida", "        h = None  # revalida", "tests/test_macs.py",
     "interrupção após a decisão ignorada"),
    ("adapters.py", "**limit_field(True, max_tokens), **generation_kwargs", "**limit_field(False, max_tokens), **generation_kwargs", "tests/test_adapters.py", "adaptador OpenAI oficial com max_tokens (N-01)"),
    ("openai_contract.py", 'return {"reasoning_effort": "none"}', 'return {"temperature": 0}', "tests/test_adapters.py", "raciocínio não desligado em modelo de raciocínio"),
    ("adapters.py", '"openai" if (urlsplit(self.base_url).hostname or "").lower() == "api.openai.com"', '"openai" if "api.openai.com" in self.base_url', "tests/test_adapters.py", "detecção do host oficial por substring"),
    ("platform/adaptive.py", "AND c.status = 'ok' AND c.step IN (?, ?)", "AND c.status = 'ok' AND c.step NOT IN (?, ?)", "tests/test_platform_adaptive.py", "adaptativo aprende com etapas contaminadas"),
    ("platform/adaptive.py", "return n >= CIRCUIT_MIN and bad / n >= CIRCUIT_FAIL", "return False", "tests/test_platform_adaptive.py", "adaptativo sem circuito de falhas técnicas"),
    ("platform/adaptive.py", "ordered = sorted(base, key=lambda r: (opened(r), -scores", "ordered = sorted(base, key=lambda r: (opened(r), scores", "tests/test_platform_adaptive.py", "adaptativo escolhe o pior"),
    ("platform/services.py", 'base = self.route(user_id, dict(opts, strategy="balanced", weights=None), prompt_chars, max_tokens)', 'base = self.route(user_id, dict(opts, strategy="balanced", weights=None, tag=None), prompt_chars, max_tokens)\n        base["excluded"] = []', "tests/test_platform_adaptive.py", "adaptativo ignora exclusões"),
    ("platform/macs.py", "            stop.set()  # barreira", "            pass  # barreira", "tests/test_macs.py", "MACS sem barreira após o tempo limite (P-23)"),
    ("platform/orchestrator.py", "ex.submit(fence.bind(self._call), user_id", "ex.submit(self._call, user_id", "tests/test_macs.py", "barreira não propagada às threads do modo paralelo"),
    ("platform/services.py", '        fence.check("add_memory")\n', "", "tests/test_macs.py", "escrita de memória sem barreira"),
    ("platform/mave.py", "return bool(shown) and h == shown and ev.output_bytes > len(ev.output_tail)", 'return "[… trecho omitido …]" in ev.output_tail', "tests/test_mave.py", "MAVE aceita marcador de truncamento forjado"),
    ("feedback.py", "enter, leave = t < self.threshold,", "enter, leave = t < 0.0,", "tests/test_feedback_trust.py", "juiz mentiroso nunca entra em quarentena"),
    ("feedback.py", "self._n[key] >= self.min_audits", "self._n[key] >= 0", "tests/test_feedback_trust.py", "quarentena sem mínimo de auditorias"),
    ("feedback.py", "(self.boost if hot else 1.0)", "1.0", "tests/test_feedback_trust.py", "quarentena sem reforço de auditoria"),
    ("coordinator.py", "elif vt is None or vt.usable(", "elif True or vt.usable(", "tests/test_feedback_trust.py", "aprende do juiz em quarentena"),
    ("feedback.py", "enter, leave = p_bad >= self.confidence,", "enter, leave = p_bad >= 0.0,", "tests/test_feedback_trust.py", "regra posterior sem exigência de evidência"),
    ("feedback.py", "return [category, category.split(\".\", 1)[0]]", "return [category]", "tests/test_feedback_trust.py", "sem agregação por domínio"),
    ("feedback.py", "return not any(k in self.quarantined for k in self._keys(category))", "return category not in self.quarantined", "tests/test_feedback_trust.py", "quarentena do domínio não bloqueia as categorias"),
    ("platform/orchestrator.py", "return v if 0 <= v <= MAX_USAGE_TOKENS else None", "return v", "tests/test_usage_integrity.py", "tokens negativos/enormes aceitos (custo negativo)"),
    ("platform/orchestrator.py", "or (res[\"status\"] == \"ok\" and res[\"cost_usd\"] is None)", "or False", "tests/test_usage_integrity.py", "custo desconhecido registrado como zero"),
    ("discovery/net.py", "        if not pol.enabled:\n", "        if False:\n", "tests/test_discovery_net.py", "rede habilitada por padrão"),
    ("discovery/net.py", "if not host or host not in pol.allowed_hosts:", "if not host:", "tests/test_discovery_net.py", "sem lista de hosts permitidos"),
    ("discovery/net.py", "or a.is_reserved or a.is_unspecified or not a.is_global):", "or a.is_reserved or a.is_unspecified):", "tests/test_discovery_net.py", "SSRF: CGNAT/não-global aceito"),
    ("discovery/net.py", "if 300 <= r.status < 400:", "if False:", "tests/test_discovery_net.py", "redirecionamento aceito"),
    ("discovery/net.py", "if len(body) > pol.max_bytes:", "if False:", "tests/test_discovery_net.py", "sem limite de tamanho"),
    ("discovery/engine.py", "return isinstance(s, NetworkSource) and s.origin == \"network\"", "return getattr(s, \"origin\", None) == \"network\"", "tests/test_discovery_net.py", "origem de rede declarada aceita"),
    ("specialists.py", "            if category[:i] in ds:\n                return True\n", "", "tests/test_can_handle_differential.py", "can_handle ignora domínio-prefixo"),
]


def main() -> int:
    survivors = 0
    for fname, old, new, tests, label, *extra in MUTANTS:
        path = ROOT / "src" / "maestro" / fname
        src = path.read_text(encoding="utf-8")
        pairs = [(old, new), *(extra[0] if extra else [])]
        if any(src.count(o) != 1 for o, _ in pairs):
            print(f"[ERRO ] {label}: trecho não encontrado exatamente uma vez em {fname}")
            survivors += 1
            continue
        mutated = src
        for o, n in pairs:
            mutated = mutated.replace(o, n)
        path.write_text(mutated, encoding="utf-8")
        hung = False
        try:
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *tests.split()],
                               cwd=ROOT, capture_output=True, text=True, timeout=240)
        except subprocess.TimeoutExpired:
            hung = True  # a suíte travou sob o mutante: o defeito foi percebido (não terminaria verde)
        finally:
            path.write_text(src, encoding="utf-8")
        killed = hung or r.returncode != 0
        if hung:
            label += " — detectada por travamento da suíte"
        survivors += not killed
        print(f"[{'morta' if killed else 'VIVA '}] {label}  ({fname}; {tests})")
    print(f"\n{len(MUTANTS) - survivors}/{len(MUTANTS)} mutações detectadas")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
