# Carga na API da vitrine

Comando: `python scripts/load_web.py --clients 20 --tasks 50 --scenarios 6` (servidor e clientes na mesma máquina,
todos do mesmo IP; limite de requisições desligado só durante a medição). Uma execução por versão.

Máquina: Linux x86_64 4 CPUs, Python 3.13.18. Data: 2026-11-28. Versão 0.5.0.

| Medida | Valor |
|---|---|
| Tarefas (`POST /api/task`), 20 clientes × 50 | 1000 — status {'200': 1000} |
| Vazão | 570 req/s |
| Latência p50 / p99 | 34.2 ms / 50.4 ms |
| Sessões ativas ao final | 20 (uma por cliente; cota por IP = 20) |
| Rajada de 6 cenários `concurrent` | status {'200': 2, '503': 4} em 1.17 s (vagas: 2) |

v0.4.0 na mesma máquina (medição anterior): 593 req/s, p50 32,7 ms, p99 46,8 ms. A diferença está dentro da variação
observada entre execuções nesta máquina compartilhada; não há evidência de regressão nem de ganho.

Leitura: tarefas usam especialistas em processo (simulados), por isso são rápidas. Cenários criam processos reais;
acima de 2 simultâneos o servidor recusa com 503 em vez de enfileirar, por projeto.
Os números dependem da máquina e não valem como garantia de capacidade em hospedagem.
