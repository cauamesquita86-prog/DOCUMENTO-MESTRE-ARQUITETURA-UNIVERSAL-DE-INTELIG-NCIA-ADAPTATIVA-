# Auditoria técnica — v0.1.0 → v0.2.0

Data: 2026-11-28. Branch `claude/adaptive-intelligence-architecture-u7zuhm`, ponto de partida no commit `1ecca88`.

## Procedimento

1. Inspeção do repositório: branch, commits, árvore de trabalho limpa, estrutura.
2. Leitura do documento-mestre, do README, da documentação e de todo o código.
3. Instalação limpa num venv novo, a partir de um clone (`pip install ".[dev]"`): **ok**. 45 testes: **todos passam**.
4. Reexecução do benchmark com 10 sementes e comparação com os resultados versionados: **idênticos** em todas as métricas (exceto o tempo de parede, que não é determinístico, como estava documentado).
5. Sondagem dirigida de defeitos com scripts próprios (abaixo). Cada defeito só foi registrado depois de reproduzido.

## Matriz de auditoria

| # | Componente | Estado encontrado | Evidência | Problema | Gravidade | Correção | Critério de aceitação (teste) |
|---|---|---|---|---|---|---|---|
| 1 | Solucionadores (`specialists.py`) | Avaliação por AST, sem limites | `solve_arith("*".join(["9"]*3000))` → `RecursionError` | Estouro de recursão e consumo de CPU sem limite em entradas grandes; `SyntaxError` vazava para fora | Alta (sobretudo com entrada pública no site) | Limites de tamanho/dígitos; `InvalidInput` padronizado | `test_regression_deep_expression_rejected_not_recursion_error` |
| 2 | `AdaptiveRouter.load_state_dict` | `setattr` de qualquer chave do snapshot | `{"params": {"name": "pwned"}}` mudava o nome do roteador; `_stats` sobrescrevível | Injeção de atributos a partir de um snapshot corrompido ou malicioso | Alta | Lista branca de parâmetros com tipos e faixas; validação das estatísticas | `test_regression_snapshot_cannot_inject_attributes` |
| 3 | `summarize` | Contava tarefas sem gabarito como acerto | Tarefa sem `expected` → acurácia 1,0 | Métrica de acurácia inflada | Média | Acurácia só sobre tarefas avaliadas (ou não atendidas); `evaluated_n` | `test_regression_unevaluated_not_counted_as_accuracy` |
| 4 | Orçamento (`Coordinator`) | Checagem usava só o custo nominal | Orçamento 1,5 terminava com gasto 10,0 | Orçamento excedido quando o custo real supera o declarado | Média | Estimativa = máx(nominal, custo observado) | `test_regression_budget_uses_observed_cost` |
| 5 | `ExperienceStore` | Uma conexão SQLite presa à thread criadora | Gravação de outra thread → `ProgrammingError` | Inutilizável com concorrência | Média | `check_same_thread=False` + `RLock` + WAL | `test_concurrent_writes_are_safe` |
| 6 | `AdaptiveRouter.update` | Percorria todas as estatísticas a cada atualização | 2000 atualizações com 2400 braços: 0,28 s | Custo O(total de braços), cresce com o número de categorias | Baixa | Índice por contexto | `test_regression_update_cost_independent_of_unrelated_arms` |
| 7 | Execução de especialistas | Sem timeout | Especialista com `sleep(3)` bloqueava o núcleo por 3 s | Travamento do núcleo por um especialista | Média | `run_with_timeout`, `timeout` por especialista e `max_latency` por tarefa | `test_timeout_and_classification` |
| 8 | Falhas repetidas | Sem circuit breaker | Especialista fora do ar continuava sendo chamado | Desperdício e latência | Média | `CircuitBreaker` por especialista (só falhas técnicas) | `test_coordinator_opens_circuit_and_routes_around` |
| 9 | Gabarito × produção | `retry_on="failure"` usava o gabarito | — (risco de projeto) | O gabarito não existe em produção | Média | `verifier` separado; `retry_on="verifier"`; `learn_from="verifier"` | `test_verifier_drives_retry_and_learning_not_ground_truth` |
| 10 | Memória | Sem migração, integridade, backup ou expiração | — | Evolução de schema e adulteração indetectáveis | Média | Schema v2 com `user_version`, cadeia SHA-256, backup, expiração, namespaces | `tests/test_v2_memory_policy_knowledge.py` |
| 11 | Promoção de política | Manual (`mark_validated`) | — | Uma política degradada podia ser adotada sem validação | Média | `PolicyGate` com comparação pareada em conjunto de validação | `test_policy_gate_promotes_good_and_rejects_degraded` |
| 12 | Benchmark | Acessava atributo privado `_reliability` | `benchmark.py` | Acoplamento a detalhes internos | Baixa | `reliability_table()` / `describe()` | suíte do benchmark |
| 13 | Regras do baseline B | Tabela escrita à mão | — | Risco de baseline inconsistente com o elenco | Baixa | Construída automaticamente a partir da utilidade verdadeira em t=0 | `meta.rules` em `results.json` |

Nenhuma credencial, segredo ou dado pessoal foi encontrado no repositório.

## Achados durante a evolução (também registrados)

* **Alarmes falsos do Page-Hinkley dependem do ruído do especialista.** Medido em 200 sequências de 2000 observações: 0,16 alarme falso por 1000 observações com p = 0,95, mas **4,9/1000 com p = 0,80**. O atraso médio de detecção numa queda de 0,95→0,30 é de 7 observações (máximo de 26). Um teste que exigia zero alarmes falsos foi substituído por um teste da taxa medida, e não simplesmente afrouxado.
* **Semântica de regras em novas tentativas.** Uma regra estática sem padrão alternativo volta ao mesmo especialista na nova tentativa. É o comportamento correto de uma regra fixa e está documentado.
* **Pyodide no ambiente de desenvolvimento.** O CDN jsDelivr é bloqueado neste ambiente. O runtime foi obtido do npm e da release oficial no GitHub, com o SHA-256 conferido contra o `pyodide-lock.json` oficial, e é usado só nos testes de navegador.

## O que NÃO pôde ser validado

| Item | Motivo | Situação |
|---|---|---|
| Adaptadores com provedores reais de LLM | Sem credenciais neste ambiente | **BLOQUEADA**. Testados só contra um servidor local que imita os protocolos |
| Comparação com RouteLLM | Exige modelos reais e roteadores treinados com dados de preferência; uma comparação nas mesmas condições não é possível no ambiente simulado | **PLANEJADA** |
| Comparação com FrugalGPT original | Mesmo motivo; foi comparada uma cascata inspirada nele, rotulada como tal | **PARCIAL** |
| Isolamento forte (subprocesso/sandbox) de especialistas | Não implementado; o timeout por thread não interrompe a execução | **PLANEJADA** |
