# Benchmark dos modos de uso — SIMULADO

> **Mundo sintético.** Nenhum provedor real foi chamado. Os números mostram o comportamento do método sob as
> hipóteses declaradas em `scripts/modes_benchmark.py` — não são evidência de ganho com IAs reais.

Reproduzir: `python scripts/modes_benchmark.py` · calibração: sementes 100–119 · avaliação: sementes 0–19 · 6 categorias · 30% de tarefas difíceis para todos (erros correlacionados) · o usuário avalia 30% das respostas.

## Mundo “generalista” — 300 tarefas por semente; melhor modelo fixo (calibração): **grande-a**

| modo | acurácia | custo/tarefa (US$) | latência/tarefa (s) | sem resposta |
|---|---|---|---|---|
| individual (melhor modelo fixo) | 0.743 ± 0.027 | 0.01967 | 4.16 | 2.033% |
| paralelo (3 modelos, maioria) | 0.723 ± 0.024 | 0.02616 | 4.16 | 0.000% |
| roteamento automático (equilibrada) | 0.521 ± 0.030 | 0.00049 | 0.73 | 2.033% |
| roteamento automático + exploração (3 chamadas) | 0.625 ± 0.044 | 0.00699 | 2.06 | 6.200% |
| roteamento por qualidade + UCB 0,2 (v0.9.1) | 0.685 ± 0.054 | 0.01045 | 2.66 | 5.100% |
| consolidação (3 + consolidador) | 0.783 ± 0.024 | 0.04589 | 8.32 | 0.000% |

| modo | programacao | analise_documentos | raciocinio | pesquisa_estruturada | resolucao_problemas | planejamento |
|---|---|---|---|---|---|---|
| individual (melhor modelo fixo) | 0.75 | 0.75 | 0.77 | 0.71 | 0.73 | 0.74 |
| paralelo (3 modelos, maioria) | 0.76 | 0.74 | 0.72 | 0.70 | 0.70 | 0.71 |
| roteamento automático (equilibrada) | 0.52 | 0.60 | 0.45 | 0.56 | 0.45 | 0.55 |
| roteamento automático + exploração (3 chamadas) | 0.62 | 0.65 | 0.60 | 0.63 | 0.61 | 0.63 |
| roteamento por qualidade + UCB 0,2 (v0.9.1) | 0.70 | 0.69 | 0.67 | 0.70 | 0.68 | 0.67 |
| consolidação (3 + consolidador) | 0.78 | 0.81 | 0.79 | 0.77 | 0.80 | 0.76 |

## Mundo “especialistas” — 3000 tarefas por semente; melhor modelo fixo (calibração): **grande-a**

| modo | acurácia | custo/tarefa (US$) | latência/tarefa (s) | sem resposta |
|---|---|---|---|---|
| individual (melhor modelo fixo) | 0.647 ± 0.017 | 0.01968 | 4.16 | 2.023% |
| paralelo (3 modelos, maioria) | 0.655 ± 0.009 | 0.02610 | 4.15 | 0.012% |
| roteamento automático (equilibrada) | 0.583 ± 0.013 | 0.00049 | 0.73 | 1.962% |
| roteamento automático + exploração (3 chamadas) | 0.639 ± 0.048 | 0.00681 | 1.99 | 5.210% |
| roteamento por qualidade + UCB 0,2 (v0.9.1) | 0.689 ± 0.036 | 0.00698 | 2.07 | 5.577% |
| consolidação (3 + consolidador) | 0.711 ± 0.008 | 0.04579 | 8.31 | 0.000% |

| modo | programacao | analise_documentos | raciocinio | pesquisa_estruturada | resolucao_problemas | planejamento |
|---|---|---|---|---|---|---|
| individual (melhor modelo fixo) | 0.78 | 0.59 | 0.77 | 0.58 | 0.59 | 0.58 |
| paralelo (3 modelos, maioria) | 0.69 | 0.69 | 0.67 | 0.67 | 0.60 | 0.60 |
| roteamento automático (equilibrada) | 0.48 | 0.51 | 0.49 | 0.51 | 0.74 | 0.77 |
| roteamento automático + exploração (3 chamadas) | 0.63 | 0.63 | 0.63 | 0.58 | 0.66 | 0.70 |
| roteamento por qualidade + UCB 0,2 (v0.9.1) | 0.72 | 0.72 | 0.66 | 0.70 | 0.63 | 0.72 |
| consolidação (3 + consolidador) | 0.75 | 0.74 | 0.74 | 0.71 | 0.66 | 0.66 |

## Leitura honesta

* **Mundo generalista** (um modelo é o melhor em tudo): nenhum roteamento supera o melhor modelo fixo — no
  máximo empata, pagando a exploração. Ali o valor do MAESTRO é a consolidação (mais acurácia, 2,3× o custo)
  e a resistência a falhas, não o roteamento.
* **Por que o roteador ficava abaixo:** (1) na “equilibrada”, qualidade desconhecida contava igual para todos e
  o custo desempatava, então o modelo barato vencia para sempre e os outros nunca eram observados; (2) com
  exploração mínima, notas escassas (30% das respostas) e a normalização min-max transformavam diferenças
  ínfimas em 0 contra 1, e as escolhas ficavam quase aleatórias.
* **Mundo de especialistas** (o melhor modelo muda por categoria): o UCB passa o melhor modelo fixo, mas só
  com horizonte longo e notas por categoria — aqui cada categoria é aprendida separadamente.
* **Limitação do produto:** a plataforma acumula estatísticas **por modelo**, não por tipo de tarefa (exceto
  por especialidades atribuídas pelo usuário). Logo, o ganho do mundo de especialistas ainda **não** está
  disponível na plataforma. Classificação: PENDENTE.
* Paralelo por maioria simples não supera o melhor modelo: votar com modelos piores dilui o melhor.
* Para resultados reais, use `scripts/real_benchmark.py` (docs/BENCHMARK_MODOS.md) e publique-os separados.
