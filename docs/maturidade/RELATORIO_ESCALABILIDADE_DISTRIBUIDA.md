# Escalabilidade distribuída (2026-12-05)

## Classificação honesta

| capacidade | estado |
|---|---|
| fila durável + workers em **processos independentes** na mesma máquina | **implementado e testado** (`maestro/workqueue.py`, `tests/test_workqueue.py`) |
| recuperação de worker morto (SIGKILL), lento, duplicado; mensagem repetida | **testado entre processos reais** |
| falha do "coordenador" | não há processo coordenador: a fila é o arquivo; qualquer processo enfileira/reivindica |
| várias **máquinas** | **NÃO implementado, NÃO testado**. SQLite exige locks de arquivo confiáveis; em rede (NFS/SMB) não é seguro |
| containers isolados no mesmo host com volume compartilhado | não testado (sem Docker neste ambiente) |
| escala distribuída comprovada | **NÃO comprovada** |

## Decisão de projeto

Requisitos medidos hoje: vazão do núcleo de ~milhares de tarefas/s por processo; o gargalo real de uma tarefa com
provedor é a latência do provedor (segundos). A solução mais simples que atende: **SQLite em WAL como fila e registro
de resultados**. Sem Redis/Kafka/Kubernetes. Interface pequena (`enqueue`, `claim`, `heartbeat`, `complete`,
`fail`, `result`, `stats`, `dead_letters`, `requeue_dead`) para trocar o armazenamento por PostgreSQL
(`SELECT … FOR UPDATE SKIP LOCKED`) quando houver mais de uma máquina — próximo passo, não feito.

Semântica implementada:
* **pelo menos uma vez** na execução; **exatamente uma vez** no resultado — token de cerca (fencing) crescente a
  cada reivindicação; `complete/fail/heartbeat` só valem com o token vigente (`StaleLease` caso contrário);
* **idempotência** por `key` (mensagem repetida devolve a mesma tarefa);
* **lease** com `heartbeat`; lease vencido → reentrega; esgotou `max_attempts` → **dead-letter** (`requeue_dead`
  é decisão de operador);
* **backpressure**: `QueueFull` acima de `max_pending`;
* ordem: prioridade, depois chegada; sem garantia de ordem entre workers (documentado).

## Testes (11, todos passam)

| cenário | como | resultado |
|---|---|---|
| mensagem repetida | mesma `key` 2× | 1 tarefa |
| backpressure | `max_pending=3` | 4ª recusada; volta a aceitar após concluir |
| worker lento / sem conexão | lease vence, outro assume | resultado do lento recusado (`StaleLease`) |
| tarefa longa | `heartbeat` | não é reentregue |
| falha permanente | 2 falhas, `max_attempts=2` | dead-letter; `requeue_dead` reabre |
| falha transitória no handler | exceção 2×, depois ok | concluída na 3ª tentativa |
| **Maestro dentro do worker** | `Coordinator` real com especialista | resultados corretos na fila |
| **4 processos, nomes duplicados, SIGKILL de 1 no meio**, worker de recuperação | 400 tarefas | 400 concluídas, 0 dead, resultados corretos; execuções duplicadas ≤ 1 (a tarefa em curso do morto) |
| tarefas mais longas que o lease em 3 processos | lease 0,4 s, tarefa 1 s | não travam a fila: vão para dead-letter; as demais concluem |

## Vazão medida (`python scripts/stress_queue.py --tasks 4000 --workers 1 2 4 8 --work-ms 0 5`)

| trabalho por tarefa | 1 worker | 2 | 4 | 8 |
|---|---|---|---|---|
| 0 ms (só fila) | 4 134/s | 4 364/s | 4 129/s | 4 235/s |
| 5 ms | 182/s | 353/s | 683/s | 1 129/s |

Enfileirar: ~11–18 mil/s. Teto da fila: **~4,2 mil tarefas/s** (lock de escrita do SQLite; 2 transações por
tarefa) — capacidade do CÓDIGO nesta máquina. Com trabalho real a vazão escala quase linearmente até 8 processos em
4 CPUs (a espera de 5 ms libera CPU). Capacidade da infraestrutura (várias máquinas): não medida.

## Pendências

banco servidor + teste com ≥ 2 máquinas; reivindicação em lote (para passar de ~4 k/s); métricas de fila já
exportáveis (`observability.queue_gauges`).
