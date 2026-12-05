# Relatório de escalabilidade e arquitetura distribuída (2026-12-05)

## Classificação honesta

| capacidade | estado |
|---|---|
| vários processos na MESMA máquina sobre o mesmo SQLite (reservas de orçamento, teto global) | **implementação funcional + teste real entre processos** (`test_global_cap_holds_across_real_processes`, `test_store_chaos.py` com SIGKILL) |
| recuperação após morte de processo (chamadas em andamento, reservas órfãs) | **implementação funcional + testada** (`test_call_interrupted_by_process_death…`, `test_reservation_of_dead_process_is_released_on_next_start`) |
| várias MÁQUINAS, fila, workers, locks distribuídos, reentrega, ordenação | **não implementado; não testado** |
| capacidade distribuída comprovada | **NÃO comprovada** |

## Evidências medidas

* SQLite em WAL, `BEGIN IMMEDIATE` (escritor único por arquivo): 4 processos concorrentes gravando sem erro de
  bloqueio, transações atômicas sob SIGKILL (RELATORIO_STRESS_TESTING.md).
* Um processo do núcleo: ~1.200–2.400 tarefas/s (simulado); servidor HTTP ~900 req/s.

## Limites estruturais da arquitetura atual

1. **SQLite é o ponto de coordenação**: proteção de orçamento vale só entre processos que enxergam o MESMO arquivo
   local (não em NFS, não entre máquinas). A liveness de reservas usa PID local.
2. Estado do roteador adaptativo é por processo/sessão (não compartilhado entre réplicas): duas réplicas aprendem
   independentemente.
3. Chamadas a provedores não são idempotentes (ver MATRIZ_CONTRATOS_PROVEDORES.md).

## Arquitetura de referência para crescimento (projetada, NÃO implementada)

* Banco transacional servidor (PostgreSQL) substitui o SQLite nas tabelas de dinheiro; reservas com `SELECT … FOR
  UPDATE`/linha por usuário e expiração por lease (tempo), não por PID.
* Fila durável com entrega pelo-menos-uma-vez; cada tarefa com chave de idempotência gravada junto com o resultado
  na mesma transação (dedupe de reentregas); workers sem estado.
* Estado do roteador: estatísticas suficientes (contagens/somas por categoria×especialista) versionadas no banco,
  atualizadas por incremento comutativo (ordem de eventos irrelevante para a média; o detector de mudança exige
  ordem por categoria → partição por categoria).
* Backpressure: teto de tarefas em voo por usuário (já existe por processo) movido para o banco.

Critério para declarar "distribuído comprovado": teste com ≥ 2 máquinas/instâncias independentes, falha injetada de
worker e de rede, mostrando zero perda, zero duplicação contabilizada e orçamento nunca excedido. **Pendente.**
