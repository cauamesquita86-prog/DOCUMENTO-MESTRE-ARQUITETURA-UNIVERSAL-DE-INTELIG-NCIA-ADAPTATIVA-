# Relatório de benchmarks

**Todos os resultados abaixo são SIMULADOS ou de software contra simulador.** Nenhum mede a qualidade de uma IA
real. Cada linha diz como reproduzir. Data de geração: 2026-11-29, commit desta branch.

| Benchmark | Mede | Reproduzir | Resultado |
|---|---|---|---|
| Adaptadores + cenários A–G | 5 provedores × (credencial, cofre, modelos, tarefa, streaming, 401, 429, timeout, cancelamento, custo) + 7 cenários multimodelo | `python scripts/multimodel_scenarios.py` | 57/57 verificações ([SCENARIOS.md](../../benchmarks/results/SCENARIOS.md)) |
| Modos de uso | acurácia, custo, latência e falhas de individual / paralelo / roteamento / consolidação em mundo sintético, 6 categorias, calibração separada da avaliação | `python scripts/modes_benchmark.py` | [MODES.md](../../benchmarks/results/MODES.md) |
| Roteador | estratégias do roteador vs. escolha manual e oráculo | `python scripts/router_benchmark.py --seeds 20 --tasks 400 --rated 0.3` | [ROUTER.md](../../benchmarks/results/ROUTER.md) |
| Carga da plataforma | requisições concorrentes no servidor local | `python scripts/load_platform.py` | [PLATFORM_LOAD.md](../../benchmarks/results/PLATFORM_LOAD.md) |
| Ciclo de vida | iniciar, usar, encerrar, reiniciar, persistência, porta ocupada | `python scripts/smoke_platform.py` | aprovado em Linux; CI em Windows/macOS |

## Resultado dos modos (simulado, avaliação 0–19)

| modo | mundo generalista | mundo de especialistas |
|---|---|---|
| melhor modelo fixo (calibração) | 0,743 | 0,647 |
| paralelo por maioria | 0,723 | 0,655 |
| roteamento equilibrada (padrão) | 0,521 | 0,583 |
| roteamento + exploração mínima | 0,625 | 0,639 |
| roteamento qualidade + UCB (novo) | 0,685 | 0,689 |
| consolidação | 0,783 | 0,711 |

Investigação do roteador: [BENCHMARK_MODOS.md](../BENCHMARK_MODOS.md#investigação-por-que-o-roteador-ficava-abaixo-do-melhor-modelo-fixo).

## Resultados REAIS

**Nenhum até o momento.** Quando existirem, serão gerados por `scripts/real_benchmark.py` em
`benchmarks/results/REAL_*.md` e listados aqui, separados dos simulados.

## Conclusões permitidas e não permitidas

* **Permitido:** "no mundo generalista simulado, a consolidação ganhou 4 pontos de acurácia ao custo de 2,3× e 2× a
  latência; paralelo e consolidação não ficaram sem resposta quando um provedor falhou".
* **Permitido:** "o roteamento automático não supera o melhor modelo fixo quando um modelo é o melhor em tudo; com UCB
  e modelos especialistas por área, superou no mundo simulado (0,689 vs 0,647) a ~35% do custo".
* **Não permitido:** afirmar qualquer ganho com GPT, Claude, Gemini, DeepSeek ou Grok reais. Para isso, siga o
  protocolo real em [BENCHMARK_MODOS.md](../BENCHMARK_MODOS.md).
