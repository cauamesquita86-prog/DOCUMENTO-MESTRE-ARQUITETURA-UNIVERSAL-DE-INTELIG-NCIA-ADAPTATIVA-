# Auditoria de engenharia — 2026-11-28 (pós-integração na `main`)

Ponto de partida: `main` em `77b8743`. Cada achado foi **reproduzido** por um script ou teste antes de ser classificado.

* P0: crítico.
* P1: alto.
* P2: moderado.
* P3: baixo.
* P4: melhoria opcional.

## Corrigidos nesta auditoria (com teste de regressão)

| ID | Prio. | Achado | Reprodução | Correção | Teste |
|---|---|---|---|---|---|
| F1 | **P1** | Verificador que lança exceção derrubava o núcleo, quebrando a garantia de isolamento de falhas | `verifier=lambda t, v: 1/0` → `ZeroDivisionError` saía de `Coordinator.run` | Verificador isolado: a exceção vira evento `verifier_error` e "sem veredito" | `test_regression_f1_…` |
| F2 | P2 | Comparador de avaliação com defeito derrubava o núcleo | `Evaluator({"x": lambda v, e: 1/0})` | Avaliação isolada: evento `evaluator_error` | `test_regression_f2_…` |
| F3 | P2 | `policy_utilities()` deixava o roteador do chamador permanentemente guloso, desligando a exploração | `greedy` False → True após a chamada | Valor original restaurado em `finally` | `test_regression_f3_…` |
| F4 | P3 | A verificação prévia do orçamento ignorava `verifier_cost`; o orçamento podia ser excedido | orçamento 2,6 → gasto 3,0 | Estimativa por chamada inclui o custo do verificador | `test_regression_f4_…` |
| F5 | P3 | Snapshot não guardava o estado do RNG; roteador restaurado não reproduzia as escolhas | escolhas diferentes após `load_state_dict` | `rng_state` no snapshot (opcional, para compatibilidade com v0.2.0) | `test_regression_f5_…` |
| F6 | P3 | Timeout de rede no adaptador HTTP podia ser classificado como `error`, e não `timeout` | `BackendError` genérico | `BackendTimeout` (subclasse de `TimeoutError`) | `test_regression_http_timeout_…` |
| F7 | P3 | `ExperienceStore.failures()` carregava todos os episódios em memória | leitura completa da tabela | Filtro e limite no SQL | `test_failures_query_is_filtered_in_sql` |
| F8 | P4 | Sem observabilidade além da lista `events` | — | Eventos também vão para `logging.getLogger("maestro")` | `test_events_are_logged` |

**Impacto no benchmark (F4):** só a combinação *cascata × cenário `budget`* mudou, porque é a única que usa verificador com orçamento. O custo total passou de 449,65 para 449,63 e a utilidade mudou na 6ª casa decimal. Nenhuma conclusão mudou. Os resultados versionados foram regenerados.

## Consolidação v0.3.0 (mesma data, segunda rodada)

Problemas arquiteturais da rodada anterior, agora tratados, com evidência:

| Prio. | Problema | Solução | Evidência |
|---|---|---|---|
| P1 | Especialistas no mesmo processo; timeout não interrompia | `IsolatedSpecialist`: processo dedicado (spawn), JSON, terminate → kill, reinício com limite | `tests/test_isolation.py` (14, processos reais); timeout de 0,5 s encerra em 0,502 s (`scripts/perf.py`) |
| P2 | Núcleo não era seguro para várias threads | `RLock` no estado compartilhado, reserva atômica de orçamento, locks no roteador, breaker e conhecimento; especialistas fora do lock | `tests/test_concurrency.py` (10); o orçamento excedia 50 → 79 no código anterior |
| P2 | Page-Hinkley: alarmes falsos com especialistas ruidosos | δ e λ escalados pela variância da linha de base, ajustados em sementes de validação | `benchmarks/results/DETECTOR.md`: pior caso 10,9 → 0,29 por 1000 |
| P2 | Cadeia de hash: falso alarme de adulteração com custos inteiros | Normalização de tipos no digest | `test_regression_integer_costs_do_not_break_hash_chain` |
| P3 | Detector com NaN parava de funcionar silenciosamente | Dados ausentes ignorados | `test_regression_missing_data_ignored` |
| P3 | `check_integrity()` lançava exceção em banco danificado | Relata o dano em vez de lançar; `CorruptDatabase` na abertura | `tests/test_persistence.py` |
| P3 | Biblioteca imprimia avisos no stderr sem logging configurado | `NullHandler` | `test_demo_runs_real_failures_and_is_quiet_on_stderr` |
| P4 | Memória: um fsync por episódio | WAL + `synchronous=NORMAL` (opção `durable=True`) | 3 982 → 14 651 episódios/s |

**Custos e regressões medidos:**

* Isolamento: ~93 µs por chamada (p99 141 µs), contra 5,6 µs em processo; inicialização de 77 ms.
* Núcleo com 1 thread: 25 326 → 25 050 tarefas/s (−1%).
* Com 8 threads e especialistas Python puros: 6 071 tarefas/s, menos que com 1 thread (GIL + disputa de lock).
* Detector: o `adaptive_cd` perde utilidade em `recovery` (−0,008) e `noisy_feedback` (−0,010); a significância contra as regras em `recovery` foi perdida.

## Abertos (documentados; correção exige mudança de arquitetura ou de contrato)

| Prio. | Achado | Por que não foi corrigido agora | Fase do roadmap |
|---|---|---|---|
| P2 | Especialistas **não isolados** (`FunctionSpecialist`, `ToolSpecialist`, `LLMSpecialist` usados diretamente) continuam no processo do núcleo, com timeout por thread que não interrompe | O isolamento é opt-in (custo de ~90 µs e exigência de JSON); usar `IsolatedSpecialist` para código não confiável | Fase 2 |
| P2 | Isolamento sem sandbox de sistema: o processo filho tem as permissões do usuário (arquivos, rede) | Exige contêiner, seccomp ou usuário dedicado; fora do escopo de uma biblioteca | Fase 5 |
| P3 | Uma instância de `IsolatedSpecialist` atende uma chamada por vez | Pool de processos é a próxima etapa | Fase 4 |
| P3 | Detector mais lento para mudanças em especialistas ruidosos (atraso mediano 8 → 21 obs.) | Troca deliberada por menos alarmes falsos | Fase 1 |
| P3 | Memória grava um commit por episódio (~280/s medidos no Windows) | Precisa de API de lote com semântica de cadeia de hash definida | Fase 4 |
| P3 | `run_with_timeout` cria uma thread por chamada quando há timeout | Custo baixo na escala atual | Fase 4 |
| P3 | Domínio declarado é o único critério de capacidade (sem verificação semântica) | Decisão de projeto; exige decomposição e interpretação de tarefas | Fase 2 |
| P4 | Métricas não exportadas em formato padrão (Prometheus/OpenTelemetry) | Adicionaria dependência; hoje há `logging` e `events` | Fase 5 |

## Avaliação geral

* **Arquitetura:** separação clara entre contratos (`Specialist`, `Router`, `Evaluator`) e núcleo. O núcleo não conhece fornecedores.
* **Acoplamento:** `benchmark.py` e `demo.py` dependem do núcleo, nunca o contrário.
* **Persistência:** SQLite com migração versionada, cadeia de hash, WAL e lock. Adequada para um processo; não é um banco compartilhado entre servidores.
* **Testabilidade:** 114 testes; cobertura de 90% medida na CI.
* **Compatibilidade:** CI em Linux, Windows e macOS, com Python de 3.10 a 3.13.
* **Prontidão para produção: NÃO.** Isolamento e concorrência agora existem e são testados, mas ainda faltam validação com modelos reais, sandbox de sistema, testes de longa duração (dias) e operação monitorada.
