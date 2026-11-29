# Benchmark dos modos de uso — SIMULADO

> **Mundo sintético.** Nenhum provedor real foi chamado. Os números mostram o comportamento do método sob as
> hipóteses declaradas em `scripts/modes_benchmark.py` — não são evidência de ganho com IAs reais.

Reproduzir: `python scripts/modes_benchmark.py --tasks 300` · calibração: sementes 100–119 (escolheu o melhor modelo fixo: **grande-a**) · avaliação: sementes 0–19 · 300 tarefas por semente, 6 categorias · 30% de tarefas difíceis para todos (erros correlacionados).

| modo | acurácia | custo/tarefa (US$) | latência/tarefa (s) | sem resposta |
|---|---|---|---|---|
| individual (melhor modelo fixo) | 0.743 ± 0.027 | 0.01967 | 4.16 | 2.033% |
| paralelo (3 modelos, maioria) | 0.723 ± 0.024 | 0.02616 | 4.16 | 0.000% |
| roteamento automático (equilibrada) | 0.521 ± 0.030 | 0.00049 | 0.73 | 2.033% |
| roteamento automático + exploração (3 chamadas) | 0.625 ± 0.044 | 0.00699 | 2.06 | 6.200% |
| consolidação (3 + consolidador) | 0.783 ± 0.024 | 0.04589 | 8.32 | 0.000% |

Acurácia por categoria (média na avaliação):

| modo | programacao | analise_documentos | raciocinio | pesquisa_estruturada | resolucao_problemas | planejamento |
|---|---|---|---|---|---|---|
| individual (melhor modelo fixo) | 0.75 | 0.75 | 0.77 | 0.71 | 0.73 | 0.74 |
| paralelo (3 modelos, maioria) | 0.76 | 0.74 | 0.72 | 0.70 | 0.70 | 0.71 |
| roteamento automático (equilibrada) | 0.52 | 0.60 | 0.45 | 0.56 | 0.45 | 0.55 |
| roteamento automático + exploração (3 chamadas) | 0.62 | 0.65 | 0.60 | 0.63 | 0.61 | 0.63 |
| consolidação (3 + consolidador) | 0.78 | 0.81 | 0.79 | 0.77 | 0.80 | 0.76 |

Leitura honesta:
* Consolidação e paralelo custam ~3–4× mais por tarefa e somam latência; ganho de acurácia existe só quando os
  erros dos modelos não são todos os mesmos — com erros correlacionados o ganho encolhe.
* **Defeito encontrado:** sem exploração, o roteamento automático fica preso no primeiro modelo barato que
  respondeu (os demais nunca são observados). A opção `explore` (padrão desligada; custa chamadas extras)
  força observar cada modelo algumas vezes antes de confiar no ranking.
* O roteamento depende de observar chamadas e notas: começa sem informação e melhora com o uso.
* Falhas de provedor: paralelo/consolidação continuam respondendo quando um provedor cai; o modo individual não.
* Para resultados reais, repita o protocolo com suas chaves (docs/BENCHMARK_MODOS.md) e publique-os separados.
