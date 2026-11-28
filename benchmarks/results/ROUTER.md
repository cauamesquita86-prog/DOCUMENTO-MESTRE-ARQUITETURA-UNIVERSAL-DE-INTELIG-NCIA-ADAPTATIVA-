# Benchmark do roteador da plataforma (SIMULADO)

Comando: `python scripts/router_benchmark.py --seeds 20 --tasks 400 --rated 0.3` (sementes de teste 0–19;
pesos da estratégia "equilibrada" escolhidos antes, nas sementes de validação 100–119). Data: 2026-11-28.

**Natureza:** 5 "modelos" sintéticos com qualidade, preço, latência e taxa de falha ocultos (tabela `PROFILES` no
script; pequena variação por semente). O roteador vê só o que veria em uso real: chamadas observadas e notas do usuário
em 30% das respostas. **Não mede modelos reais**; mede se a lógica de decisão usa bem a informação disponível.

"Manual" = sempre o mesmo modelo (neste mundo simulado, por construção, o melhor e mais caro). "Oráculo" = conhece a
qualidade oculta (limite superior).

| roteador | estratégia | acurácia | US$/tarefa | latência (s) | falhas |
|---|---|---|---|---|---|
| v0.7 | cheapest | 0.653 ± 0.027 | 0.00041 ± 0.00005 | 0.88 ± 0.05 | 0.023 ± 0.006 |
| v0.7 | fastest | 0.671 ± 0.026 | 0.00095 ± 0.00046 | 1.16 ± 0.20 | 0.026 ± 0.008 |
| v0.7 | quality | 0.847 ± 0.059 | 0.00714 ± 0.00263 | 3.82 ± 1.14 | 0.035 ± 0.048 |
| v0.7 | reliable | 0.866 ± 0.034 | 0.00810 ± 0.00145 | 3.90 ± 0.47 | 0.024 ± 0.008 |
| v0.7 | balanced | 0.655 ± 0.027 | 0.00043 ± 0.00010 | 0.89 ± 0.06 | 0.033 ± 0.043 |
| v0.8 | manual | 0.874 ± 0.029 | 0.00885 ± 0.00007 | 4.07 ± 0.05 | 0.017 ± 0.007 |
| v0.8 | cheapest | 0.653 ± 0.027 | 0.00041 ± 0.00005 | 0.88 ± 0.05 | 0.023 ± 0.006 |
| v0.8 | fastest | 0.671 ± 0.026 | 0.00095 ± 0.00046 | 1.16 ± 0.20 | 0.026 ± 0.008 |
| v0.8 | quality | 0.863 ± 0.031 | 0.00779 ± 0.00196 | 3.80 ± 0.62 | 0.024 ± 0.007 |
| v0.8 | reliable | 0.870 ± 0.028 | 0.00843 ± 0.00010 | 4.01 ± 0.05 | 0.023 ± 0.006 |
| v0.8 | balanced | 0.773 ± 0.088 | 0.00417 ± 0.00328 | 2.97 ± 1.86 | 0.025 ± 0.007 |
| v0.8 | oracle | 0.877 ± 0.026 | 0.00726 ± 0.00245 | 5.59 ± 2.34 | 0.017 ± 0.007 |

## Leitura

* **Defeito encontrado e corrigido (v0.7 → v0.8):** na v0.7 só custo e latência eram normalizados entre os
  candidatos; qualidade e confiabilidade não. Resultado: a "equilibrada" tinha a mesma acurácia que "menor custo"
  (0,655 vs 0,653). Agora todas as métricas estão na mesma escala e métrica desconhecida recebe a média dos
  candidatos conhecidos (antes, 0,5 fixo, abaixo da qualidade típica, o que desfavorecia modelos ainda não avaliados).
* **Maior qualidade:** 0,847 → 0,863 de acurácia, com desvio entre sementes caindo de 0,059 para 0,031 (menos
  execuções em que fica preso num modelo ruim).
* **Equilibrada:** 0,655 → 0,773 de acurácia, gastando **47% do custo** da escolha manual (US$ 0,00417 vs 0,00885),
  com variação alta entre sementes (± 0,088).
* **Nenhuma estratégia supera "sempre o melhor modelo"** em acurácia — aqui o manual escolhe, por construção, o melhor.
  O ganho do roteador é chegar perto disso **sem saber de antemão** qual é o melhor, ou trocar acurácia por custo de
  forma explícita.

## Limitações

* Simulação: as conclusões valem para a lógica, não para modelos específicos.
* A qualidade é por modelo, não por tipo de tarefa. Para especialização por tipo, use as especialidades
  (rótulos) do modelo; aprendizado por categoria é trabalho futuro.
* Sem notas do usuário, "maior qualidade" não tem informação e se comporta como as demais métricas.
