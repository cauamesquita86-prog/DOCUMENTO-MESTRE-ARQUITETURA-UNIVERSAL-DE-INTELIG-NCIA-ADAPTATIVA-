# Carga na plataforma (SIMULADOR de provedores)

Comando: `python scripts/load_platform.py --users 8 --runs N` — 8 usuários simultâneos pela API HTTP real, cada um
com 2 conexões (simulador) executando o modo **consolidação** (3 chamadas por execução). Mede a orquestração do
MAESTRO (HTTP, autenticação, cofre, banco, threads); **não** mede provedores reais, cuja latência domina na prática.

Máquina: Linux x86_64, 4 CPUs, Python 3.13.18. Data: 2026-11-28. Uma execução por linha.

| execuções | erros | vazão | p50 | p99 | memória residente (início → pico) |
|---|---|---|---|---|---|
| 200 (600 chamadas) | 0 | 106 exec/s | 67 ms | 105 ms | 34 → 150 MB |
| 2000 (6000 chamadas) | 0 | — | — | 237 ms | 34 → 163 MB |

Leitura: com 10× mais execuções o pico de memória subiu 13 MB (patamar de threads e cache do SQLite, sem crescimento
linear), indicando ausência de vazamento proporcional ao histórico neste intervalo. O histórico cresce no banco
(disco), não na memória do processo.
