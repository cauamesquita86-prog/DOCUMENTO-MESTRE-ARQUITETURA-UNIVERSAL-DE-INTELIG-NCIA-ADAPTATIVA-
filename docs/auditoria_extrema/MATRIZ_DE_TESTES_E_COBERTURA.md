# Matriz de testes e cobertura (2026-12-05)

Ambiente local: Linux, Python 3.13, 4 CPUs. CI remota: 3.10–3.13 × Linux/Windows/macOS.

## Totais medidos

| medida | antes desta auditoria | depois |
|---|---|---|
| suíte completa (pytest) | 1241 passaram, 9 pulados | **1289 passaram, 9 pulados** (277 s) |
| cobertura de linhas (`coverage`) | 88% | não remedida após as mudanças (os módulos novos têm testes próprios) |
| mutação núcleo (`scripts/mutation_check.py`) | 55/55 | **67/67 mortos** (12 mutantes novos) |
| mutação bridge (`scripts/bridge_mutation_check.py`) | – | 21/21 mortos |
| Python 3.11 local (testes novos sem `cryptography`) | – | 78 passaram (3.11 local não tem `_cffi_backend`; 3.12 local não tem pytest — limitação do ambiente; a CI cobre) |

Os 9 pulados são testes dependentes de plataforma/ferramenta ausente (inalterados). `faults.py` aparece com 0% porque roda
em subprocesso; é exercitado por `tests/test_v09_robustness.py`.

## Rastreabilidade por componente

| componente | arquivo(s) | tipos de teste | testes principais | estado |
|---|---|---|---|---|
| Roteamento adaptativo | `routing.py`, `coordinator.py` | unidade, propriedade, benchmark estatístico | `test_routing.py`, `test_v2_core.py`, `test_benchmark.py` | coberto |
| Defesa do juiz (`VerifierTrust`) | `feedback.py` | unidade, diferencial (CDF Beta × integração), adversarial, mutação | `test_feedback_trust.py` (15 funções), `test_benchmark_adversarial.py` | coberto; ataque parcial tardio = limite documentado |
| `can_handle` indexado | `specialists.py` | diferencial (4000 entradas aleatórias × definição linear), invalidação | `test_can_handle_differential.py` | coberto |
| Custo/uso de provedores | `platform/orchestrator.py` | adversarial (8 valores inválidos), regressão | `test_usage_integrity.py` | coberto (bug SEC-1..3 corrigido) |
| Store transacional | `platform/store.py` | concorrência, caos (SIGKILL entre processos) | `test_store_chaos.py`, `test_trials_redeem_atomic.py`, `test_concurrency.py` | coberto |
| Discovery offline | `discovery/engine.py`, `store.py` | unidade, integração | `test_discovery.py`, `test_discovery_integration.py` | coberto |
| Discovery rede (opt-in) | `discovery/net.py` | segurança (SSRF 10 conjuntos de IP, redirecionamento, tamanho, tipo, orçamento), prova de "sem rede" | `test_discovery_net.py` (12 funções, 29 casos) | coberto; nunca chamado contra a internet |
| Contratos de provedores | `platform/providers.py`, `openai_contract.py` | contrato contra respostas simuladas | `test_openai_wire_contract.py`, `test_platform*.py`, `test_azure.py` | coberto só com mocks (ver MATRIZ_CONTRATOS_PROVEDORES.md) |
| AI bridge | `bridge/` | unidade, bateria simulada, mutação | `test_ai_bridge*.py`, `test_multi_ai_bridge.py` | coberto (simulado) |
| Servidor HTTP | `server.py`, `platform/app.py` | integração, carga | `test_server.py`, `test_load.py`, `scripts/stress_http.py` | coberto; limite medido ~900 req/s |
| Segredos/redação | `redact.py`, `config.py`, `platform/vault.py` | unidade, segurança | `test_redact.py`, `test_config_secrets.py`, `test_v08_security.py` | coberto |
| Rede segura | `netsafe.py` | unidade | `test_netsafe.py` | coberto |
| Isolamento | `isolation.py` | unidade | `test_isolation.py` | coberto |
| Observabilidade | `observability.py` | unidade, CLI | `test_cli_observability.py` | parcial (eventos de quarentena agora com chave e categoria; sem métricas exportadas) |
| Escala distribuída | – | simulação apenas | – | **não implementado** |
| Execução de longa duração | `scripts/stress_core.py` | estresse | maior execução 189 s / 400 k tarefas | parcial |

## Tipos de teste exigidos pela missão

| tipo | onde | resultado |
|---|---|---|
| propriedade | `test_properties.py`, `test_can_handle_differential.py` | passa |
| fuzz | entradas aleatórias em `test_can_handle_differential.py`, valores inválidos em `test_usage_integrity.py` | passa |
| diferencial | CDF Beta × integração numérica (erro ≤ 4e-8); `can_handle` indexado × linear | passa |
| concorrência | `test_concurrency.py`, `test_store_chaos.py` (4 processos × 6 rodadas) | passa |
| injeção de falhas | `test_v09_robustness.py`, cenário `combined_failures` | passa |
| longa duração | `scripts/stress_core.py` | 400 k tarefas sem vazamento de heap |
| adversarial | 4 cenários de ataque + integrado; atacante que conhece o segredo | passa; limites documentados |
| mutação | 67/67 + 21/21 | todos mortos |

## Reprodução

    PYTHONPATH=src python -m pytest -q
    python scripts/mutation_check.py
    python scripts/bridge_mutation_check.py
