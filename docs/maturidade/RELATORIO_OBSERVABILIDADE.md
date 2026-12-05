# Observabilidade (2026-12-05)

## Implementado (`maestro/observability.py`, biblioteca padrão)

* **Logs estruturados** JSON com redação de segredos (já existia) — campos `maestro_execution` (id de correlação
  por execução), `task_id`, `specialist`, `error_kind`.
* **Métricas** `Metrics`: contadores, medidores e histogramas com rótulos; quantis exatos sobre janela recente;
  exportação **Prometheus** (texto 0.0.4); **cardinalidade limitada** (`max_series`, excedente vai para
  `_overflow`); valores de rótulo escapados; seguro entre threads.
* **Instrumentação do coordenador** (`Coordinator(metrics=...)`, desligada por padrão = custo zero).
* Medidores de **processo** (RSS, CPU, threads), **memória de experiência** (linhas por tabela) e **fila**
  (pendentes, em lease, concluídas, dead-letter, idade da mais antiga, ociosidade e produção por worker).
* Servidor HTTP: **`GET /metrics`** (até 68ee226 a rota estava atrás do filtro `/api/` e respondia 404 — documentada mas inacessível; corrigida e coberta por teste HTTP), `GET /api/live`, `GET /api/ready` (503 sem vaga) (Prometheus; agregado, sem dados de sessão nem conteúdo de tarefa).
* Rastreamento de decisão: `Coordinator.decisions` guarda os escores que justificaram cada escolha (já existia).

Não implementado: traces distribuídos (OpenTelemetry) — exigiria dependência; o id de correlação por execução cobre o
rastreamento dentro do processo. Sem painel visual (pedido: dados reais, não painel).

## Perguntas operacionais → métrica

| pergunta | métrica |
|---|---|
| 1 quantas tarefas | `maestro_tasks_total{domain,outcome}` |
| 2 latência média/p95/p99 | `maestro_task_seconds` (histograma + quantis), `maestro_specialist_seconds{specialist}` |
| 3 qual especialista | `maestro_selected_total{specialist,domain,attempt}` |
| 4 por que | `Coordinator.decisions[*].scores` (escores por candidato); exemplo em `scripts/demo_b2b.py` |
| 5 taxa de falhas | `maestro_attempts_total{specialist,result}` (ok, timeout, error, busy…) |
| 6 memória | `maestro_process_rss_bytes`, `maestro_store_rows{table}` |
| 7 custo por tarefa | `maestro_cost_total{domain}` ÷ `maestro_tasks_total` |
| 8 provedor degradado | `maestro_attempts_total{result!="ok"}` por especialista + `maestro_events_total{type="circuit_open"}` |
| 9 quando adaptou | `maestro_events_total{type="regime_change"}`, `maestro_last_event_timestamp_seconds{type}` |
| 10 quarentena do juiz | `maestro_events_total{type="verifier_quarantine"/"verifier_release"}` |
| 11 gargalo | `maestro_routing_overhead_seconds` vs `maestro_specialist_seconds` vs `maestro_queue_oldest_pending_age_seconds` |
| 12 tempo de recuperação | diferença entre `maestro_last_event_timestamp_seconds{type="circuit_open"}` e retomada de `result="ok"`; fila: idade do pendente mais antigo |

Plataforma (`platform/`): chamadas, custo por estado (`calls.cost_state`), reservas e chamadas em andamento já são
tabelas consultáveis; não exportadas em Prometheus nesta fase.

## Testes (`tests/test_observability_metrics.py`, 7)

valores e quantis exatos; formato Prometheus validado linha a linha; cardinalidade limitada (1000 rótulos → ≤ 11
séries, total preservado); escape de rótulos; coordenador responde às perguntas 1–5 sem expor ids/conteúdo de tarefa;
contagem de quarentenas igual à do benchmark; medidores de processo/memória/fila; 8 threads × 5000 operações.

## Custo da instrumentação

Medido no benchmark B2B: 900 tarefas por empresa com métricas ligadas; latência p50 de tarefa ≈ 0,2 ms incluindo
métricas. Sem métricas, nenhum custo (o ramo não executa).
