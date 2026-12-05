# Desempenho final (2026-12-05)

Máquina: Linux, 4 CPUs, Python 3.13.18. Capacidade do CÓDIGO nesta máquina; capacidade de infraestrutura não medida.

| medida | comando | resultado |
|---|---|---|
| núcleo (coordenador + roteador adaptativo), 600 tarefas | microbench (melhor de 3) | 17 334 tarefas/s sem métricas; **15 003 com métricas (−13%)** |
| orquestração por tarefa (demo B2B) | `demo_b2b.py` | p50 0,20 ms; p95 0,38 ms; p99 0,77 ms |
| memória de experiência (disco) | `stress_memory.py --n 1000000` | ~11,8 k gravações/s; p50 36 µs, p99 ~210 µs; RSS 32 MB constante |
| retenção (limite 50 k) | idem `--cap 50000` | ~11,4 k/s (−4%); disco 20,9 MB constante vs 275 MB |
| fila durável | `stress_queue.py` | teto ~4,2 k tarefas/s; com 5 ms de trabalho: 182 → 1129/s (1 → 8 workers) |
| enfileirar | idem | 11–18 k/s |
| `can_handle` 4096 categorias | auditoria anterior | 1181 tarefas/s (não remedido) |
| servidor HTTP (`/api/health`) | `stress_http.py` | ~1 000–1 140 req/s; acima da cota por cliente quase tudo é **429** (limite de taxa funcionando); p99 151 ms com 128 clientes, 4,3 s com 256 (fila de conexões) |
| detector (calibração) | `calibrate_verifier_trust.py --seeds 100` | 145 s para 11 políticas × 10 cenários |

Pontos de degradação: escritor único do SQLite (memória ~11 k/s; fila ~4,2 k/s); fila de conexões HTTP acima de
~192 clientes; checkpoint do WAL (picos de até ~1 s). Overhead adaptativo (roteamento) por tarefa: incluso no p50
acima. Overhead de segurança: retenção −4%; métricas −13% (opcional).

Observação honesta sobre o teste HTTP: o limite de taxa por cliente faz o teste medir majoritariamente o caminho de
recusa (429); a vazão de requisições aceitas por um cliente legítimo é limitada pela cota, por projeto.
