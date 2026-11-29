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

## Resultado dos modos (simulado, sementes de avaliação 0–19)

| modo | acurácia | custo/tarefa (US$) | latência (s) | sem resposta |
|---|---|---|---|---|
| individual (melhor modelo fixo, escolhido na calibração) | 0.743 ± 0.027 | 0.01967 | 4.16 | 2.0% |
| paralelo (3 modelos, maioria) | 0.723 ± 0.024 | 0.02616 | 4.16 | 0.0% |
| roteamento automático (equilibrada) | 0.521 ± 0.030 | 0.00049 | 0.73 | 2.0% |
| roteamento automático + exploração | 0.625 ± 0.044 | 0.00699 | 2.06 | 6.2% |
| consolidação (3 + consolidador) | 0.783 ± 0.024 | 0.04589 | 8.32 | 0.0% |

## Conclusões permitidas e não permitidas

* **Permitido:** "no mundo simulado descrito, a consolidação ganhou 4 pontos de acurácia ao custo de 2,3× e 2× a
  latência; paralelo e consolidação não ficaram sem resposta quando um provedor falhou".
* **Permitido:** "o roteamento automático, no estado atual, não superou o melhor modelo fixo nesse cenário" — é uma
  limitação conhecida e em aberto.
* **Não permitido:** afirmar qualquer ganho com GPT, Claude, Gemini, DeepSeek ou Grok reais. Para isso, siga o
  protocolo real em [BENCHMARK_MODOS.md](../BENCHMARK_MODOS.md).
