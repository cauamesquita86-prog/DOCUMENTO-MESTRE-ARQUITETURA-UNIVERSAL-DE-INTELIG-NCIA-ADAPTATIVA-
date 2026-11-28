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

## Abertos (documentados; correção exige mudança de arquitetura ou de contrato)

| Prio. | Achado | Por que não foi corrigido agora | Fase do roadmap |
|---|---|---|---|
| P2 | O timeout por thread não interrompe o especialista; a thread órfã continua consumindo CPU | Exige isolamento por processo, o que muda o modelo de execução e os requisitos de serialização dos especialistas | Fase 2 |
| P2 | Especialistas rodam no mesmo processo e com as mesmas permissões do núcleo | Idem | Fase 2 |
| P2 | `Coordinator` não é thread-safe (`spent`, `decisions`, `events`) | Torná-lo seguro muda contrato e desempenho; hoje está documentado ("uma instância por fluxo") | Fase 2 |
| P2 | Page-Hinkley: 4,9 alarmes falsos por 1000 observações com especialistas de acerto 0,80 | O ajuste deve ser feito em sementes de validação, sem contaminar a avaliação | Fase 1 |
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
* **Prontidão para produção: NÃO.** Os testes passando não compensam a ausência de validação com modelos reais, de isolamento de processo, de thread-safety no núcleo e de operação monitorada.
