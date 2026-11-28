# Carga na API da vitrine

Comando: `python scripts/load_web.py --clients 20 --tasks 50 --scenarios 6` (servidor e clientes na mesma máquina;
limite de requisições desligado só durante a medição).

Máquina: Linux x86_64 4 CPUs, Python 3.13.18. Data: 2026-11-28.

| Medida | Valor |
|---|---|
| Tarefas (`POST /api/task`), 20 clientes × 50 | 1000 — status {'200': 1000} |
| Vazão | 519 req/s |
| Latência p50 / p99 | 37.8 ms / 53.8 ms |
| Sessões criadas | 20 (uma por cliente) |
| Rajada de 6 cenários `concurrent` | status {'200': 2, '503': 4} em 0.78 s (vagas: 2) |

Leitura: as tarefas usam especialistas em processo (simulados), por isso são rápidas. Cenários criam processos
reais; acima de 2 simultâneos o servidor recusa com 503 em vez de enfileirar,
por projeto. Os números dependem da máquina e não valem como garantia de capacidade em hospedagem.
