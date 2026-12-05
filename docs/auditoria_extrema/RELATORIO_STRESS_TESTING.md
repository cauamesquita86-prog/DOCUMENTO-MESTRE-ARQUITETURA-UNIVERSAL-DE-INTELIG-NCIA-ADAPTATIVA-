# Relatório de stress testing (2026-12-05)

Ambiente: contêiner Linux, 4 CPUs, 16 GB, Python 3.13.18, processo único. Limites abaixo são do Maestro NESTA
máquina; não são capacidade de produção.

## Núcleo (coordenador + roteador adaptativo + memória de experiência) — `python scripts/stress_core.py --max 400000`

Volume (6 especialistas, 5 categorias, histórico 500, memória SQLite em memória):

| tarefas | s | tarefas/s | heap Python atual (MB) | episódios | RSS pico (MB) |
|---|---|---|---|---|---|
| 1.000 | 0,48 | 2.093 | 0,24 | 1.000 | 24,0 |
| 10.000 | 4,59 | 2.178 | 0,23 | 10.000 | 26,8 |
| 100.000 | 41,1 | 2.434 | 0,22 | 100.000 | 53,2 |
| 200.000 | 85,8 | 2.330 | 0,22 | 200.000 | 82,6 |
| 400.000 | 189,2 | 2.114 | 0,22 | 400.000 | 141,3 |

* Estruturas Python LIMITADAS: eventos e decisões ficam em 500 (`max_history`); heap estável em ~0,22 MB.
* **Crescimento linear real:** a memória de experiência guarda TODO episódio (≈ 0,29 KB/episódio de RSS). É o
  comportamento de memória persistente por projeto; no servidor de demonstração ela é limitada pelo TTL da sessão
  (30 min) e pela taxa de requisições. Não há poda por quantidade (há poda por tempo). Registrado como risco R-07.
* Vazão cai 13% de 100 k para 400 k episódios (degradação gradual, sem erro, sem perda).

Escala por especialistas e categorias (5.000 tarefas) — ANTES e DEPOIS da correção de `can_handle`:

| configuração | antes (tarefas/s) | depois (tarefas/s) |
|---|---|---|
| 12 esp., 4 categorias | 909 | 1.360 |
| 12 esp., 64 categorias | 991 | 1.303 |
| 12 esp., 512 categorias | 521 | 1.291 |
| 12 esp., 4.096 categorias | **104** | **1.181** (11,4×) |
| 32 especialistas | 1.459 | 1.539 |
| 128 especialistas | 569 | 746 |

**Primeiro limite real encontrado:** degradação superlinear com o nº de categorias declaradas. Causa-raiz (cProfile,
2.048 categorias): `Specialist.can_handle` varria todos os domínios com `startswith` — 15 milhões de chamadas, 86% do
tempo. Correção: índice `frozenset` + prefixos com ponto da categoria (O(profundidade)); teste diferencial contra a
definição original com 4.000 entradas aleatórias (`tests/test_can_handle_differential.py`). Restante: custo linear no
nº de especialistas (cada tarefa avalia todos os candidatos) — esperado.

## Servidor HTTP de demonstração — `python scripts/stress_http.py --levels 1,8,32,64,128,256 --seconds 3`

| clientes | req/s | p50 ms | p99 ms | status |
|---|---|---|---|---|
| 1 | 1.029 | 1,0 | 1,4 | 60×200, resto 429 |
| 8 | 830 | 9,5 | 14,3 | 429 |
| 32 | 835 | 38,3 | 48,3 | 429 |
| 64 | 855 | 75,9 | 89,4 | 429 |
| 128 | 895 | 145,7 | 176,4 | 429 |
| 256 | 916 | 153,7 | **3.061** | 429 |

* Teto de vazão ≈ 850–1.000 req/s (um processo Python; o limitador por IP responde 429 após 60/janela — esperado,
  todos os clientes vêm de 127.0.0.1).
* Com 256 conexões simultâneas (> fila de 128 + teto de 64 conexões ativas) o p99 vai a ~3 s: retransmissão de SYN
  do TCP (1 s, 3 s). **Degradação gradual, sem erro, sem queda, sem perda.** Limite de projeto, não alterado.

## Caos transacional — `tests/test_store_chaos.py`

4 processos independentes × 6 rodadas, todos mortos com SIGKILL em instantes aleatórios (24 mortes): `integrity_check`
ok, zero transações parciais, zero transações confirmadas perdidas, inteiro nano-USD == REAL×1e9 em toda linha.

## Não executado (bloqueado/limitado)

* Teste com milhões de usuários simultâneos, múltiplas máquinas ou rede real: fora do ambiente.
* Execução contínua de horas/dias: a mais longa aqui foi 189 s (400 k tarefas).
