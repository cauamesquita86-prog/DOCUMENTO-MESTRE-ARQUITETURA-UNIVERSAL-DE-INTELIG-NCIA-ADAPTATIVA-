# Relatório de desempenho (2026-12-05)

Método: baseline → perfil (cProfile) → alteração → nova medição → teste de regressão. Ambiente: 4 CPUs, Python 3.13.18.

| item | baseline | depois | ganho | evidência |
|---|---|---|---|---|
| `can_handle` com 4.096 categorias (12 esp., 5.000 tarefas) | 104 tarefas/s | 1.181 tarefas/s | 11,4× | `scripts/stress_core.py`; perfil: 86% do tempo em `can_handle` |
| idem, 512 categorias | 521 | 1.291 | 2,5× | idem |
| 128 especialistas | 569 | 746 | 1,3× | idem |
| detector de juiz (VerifierTrust, regra posterior) | – | CDF Beta por fração contínua (≤ 400 iterações, converge em poucas) | – | custo desprezível no benchmark (900 tarefas × 7 estratégias × 10 sementes ≈ 30 s no total) |

Custos medidos (núcleo, 6 especialistas): ~0,4–0,5 ms por tarefa ponta a ponta com memória SQLite em memória;
servidor HTTP ~1 ms p50 com 1 cliente. Inicialização e recuperação: não medidas separadamente nesta auditoria.

Não otimizado (sem evidência de gargalo relevante): servidor HTTP (limitado por ser um processo Python), memória de
experiência (crescimento linear documentado em RELATORIO_STRESS_TESTING.md).
