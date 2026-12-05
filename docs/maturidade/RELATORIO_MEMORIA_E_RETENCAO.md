# Memória e retenção (2026-12-05)

Ambiente: Linux, Python 3.13, 4 CPUs, disco local. Dados sintéticos (episódios gerados por `scripts/stress_memory.py`).

## Diagnóstico (reproduzido antes de corrigir)

| estrutura | crescimento antes | evidência |
|---|---|---|
| `ExperienceStore` (episódios) | sem limite; só expiração por idade (`retention_seconds`) | `stress_memory.py --unbounded`: 275 MB de disco em 1 M episódios |
| `ExperienceStore` em `:memory:` (sessões do servidor HTTP) | **RAM** sem limite por sessão | `server.py` criava `ExperienceStore(":memory:")` por visitante |
| tabela `events` | sem limite | código |
| `AdaptiveRouter.events` | sem limite (só cresce em mudança de regime) | código |
| `Coordinator.decisions/events` | já limitados por `max_history` | código |

Correção do diagnóstico anterior: o "RSS linear ~0,29 KB/episódio" medido na auditoria passada vinha de bancos
`:memory:`. Com banco em ARQUIVO o RSS fica constante (~32 MB) mesmo sem limite; o crescimento é de disco.

## O que foi implementado

* `ExperienceStore(max_episodes=N, max_events=M, compact_slack=0.1)` (schema v3, migração automática):
  ao passar de N·(1+slack) episódios, compacta de volta a N. Os episódios removidos são **agregados** em
  `episode_summary` (contagem, somas de qualidade/custo/latência, erros, primeiro/último ts) — `stats()` e
  `replay_into()` continuam usando esse conhecimento; a recente fica íntegra. Custo amortizado (não a cada inserção).
* Compactação numa transação `BEGIN IMMEDIATE`: queda no meio não perde nem duplica; cadeia de hash continua
  verificável (âncora). `compact()` manual, `summaries()`, `size()`.
* `replay_into(summary_weight=20)`: agregados antigos pesam no máximo 20 atualizações (evidência antiga pesa menos).
* Eventos limitados (`max_events`). `AdaptiveRouter.MAX_EVENTS = 10 000` com `events_dropped` — o coordenador lê
  por posição absoluta e não perde eventos novos.
* Servidor: memória de sessão limitada a 2000 episódios/eventos.
* Política não implementada (por decisão, sem medição que a justifique): retenção por "relevância" além da
  recência + agregação; limites por usuário (o namespace já isola).

## Medições (`python scripts/stress_memory.py --n 1000000 --cap 50000 --unbounded`)

| modo | episódios | RSS | disco | linhas | gravações/s | p50 | p99 | máx |
|---|---|---|---|---|---|---|---|---|
| sem limite | 200 k | 31,4 MB | 58,3 MB | 200 000 | 11 910 | 31 µs | 205 µs | 1237 ms* |
| sem limite | 1 M | 32,4 MB | 275,4 MB | 1 000 000 | 11 821 | 36 µs | 202 µs | 33 ms |
| limite 50 k | 200 k | 32,7 MB | 19,6 MB | 54 971 | 10 795 | 36 µs | 229 µs | 467 ms |
| limite 50 k | 1 M | 32,9 MB | 20,9 MB | 54 811 | 11 402 | 33 µs | 217 µs | 34 ms |

\* picos de máx. são checkpoints do WAL / primeira compactação. Custo da retenção: ~4% de vazão; disco constante.
Limite operacional medido: ~11–12 mil episódios/s por processo (escritor único, `synchronous=NORMAL`).

## Medições da fase final (2026-12-05, após a correção da cadeia multiprocesso; `mem_*.json`)

| modo | episódios | RSS | disco | linhas | gravações/s | p50 | p95 | p99 | compactações (média/máx) | reabrir+verificar |
|---|---|---|---|---|---|---|---|---|---|---|
| limite 50 k | 100 k | 28,5 MB | 19,2 MB | 54 991 | 9 150 | 37 µs | 80 µs | 325 µs | 9 (15,6/20,5 ms) | 1,0 s |
| limite 50 k | 1 M | 33,1 MB | 20,9 MB | 54 811 | 11 037 | 28 µs | 62 µs | 201 µs | 189 (14,7/35,1 ms) | 0,98 s |
| sem limite | 1 M | 32,7 MB | 275,4 MB | 1 000 000 | 13 030 | 28 µs | 60 µs | 226 µs | 0 | 16,5 s |

Correções: cadeia de hash bifurcava com vários processos (agora `BEGIN IMMEDIATE`; teste com 8 processos) e corrida
de migração na primeira abertura simultânea. Detalhes em `RELATORIO_FASE_FINAL.md`.

## Testes (`tests/test_memory_retention.py`, 10 testes)

estatísticas idênticas ao armazenamento sem limite após 5000 episódios (média, n, erros); limite respeitado em
todo momento; recentes e falhas mais novas preservadas; reinício mantém agregados; replay com peso limitado; eventos
limitados; namespaces isolados; 4 escritores + 1 leitor concorrentes com compactação (contagem total exata, cadeia
íntegra); **SIGKILL repetido durante compactação contínua** (4 mortes): banco íntegro, cadeia íntegra, total ≥
confirmado; roteador poda eventos sem o coordenador perder nenhum.

## Limitações

* Um único escritor por arquivo SQLite (≈ 11 k gravações/s); acima disso, particionar por namespace/arquivo.
* Picos de latência de até ~1 s em checkpoint do WAL sob escrita contínua (não otimizado).
* Agregado perde a ordem temporal fina dos episódios compactados (intencional).
