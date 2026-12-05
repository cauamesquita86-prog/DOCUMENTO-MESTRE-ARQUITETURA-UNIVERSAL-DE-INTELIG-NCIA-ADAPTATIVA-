# Demonstração B2B reproduzível — 10 empresas fictícias (2026-12-05)

    python scripts/demo_b2b.py --seeds 5 --out docs/maturidade/demo_b2b_resultado.json

Custo zero, sem rede, determinística. **Tudo é simulado:** empresas fictícias, dados sintéticos, especialistas e
juízes simulados; nenhum provedor real; nenhum cliente real. As 10 empresas e as 5 sementes foram fixadas antes da
execução; todos os resultados estão abaixo, inclusive aqueles em que o Maestro perde.

Cada empresa tem banco de evidências, namespace, fila durável (`WorkQueue`) e métricas próprios. Baselines no mesmo
cenário e semente: `rule_based` (melhor especialista fixo por área — o que uma integração manual faria),
`single_model` (um modelo só), `adaptive` (adaptativo sem auditoria do juiz) e `oracle` (teto teórico).

## Utilidade média (5 sementes)

| empresa | condição | Maestro | regras fixas | modelo único | adaptativo s/ auditoria | oráculo | ganho vs regras fixas: média (mín…máx) | sementes com ganho |
|---|---|---|---|---|---|---|---|---|
| 01_alto_volume | atendimento com alto volume e ambiente estável | 0.8925 | 0.8932 | 0.5676 | 0.8925 | 0.8932 | -0.0007 (-0.0014…+0.0001) | 1/5 |
| 02_baixo_volume | escritório pequeno: 60 tarefas (pouco para aprender) | 0.8718 | 0.8893 | 0.5707 | 0.8718 | 0.8893 | -0.0175 (-0.0290…-0.0074) | 0/5 |
| 03_provedor_indisponivel | o especialista de cálculo fica fora do ar entre 300 e 450 | 0.8656 | 0.8694 | 0.5655 | 0.8664 | 0.8694 | -0.0038 (-0.0067…-0.0011) | 0/5 |
| 04_especialistas_inconsistentes | 10% das chamadas falham tecnicamente | 0.8481 | 0.8580 | 0.5449 | 0.8481 | 0.8580 | -0.0099 (-0.0226…-0.0031) | 0/5 |
| 05_tentativa_de_manipulacao | o juiz automático passa a mentir sobre textos | 0.7585 | 0.7186 | 0.5645 | 0.7086 | 0.8043 | +0.0398 (+0.0233…+0.0638) | 5/5 |
| 06_dados_insuficientes | o juiz se abstém em 60% das respostas | 0.7500 | 0.7198 | 0.5668 | 0.7480 | 0.8094 | +0.0302 (+0.0069…+0.0492) | 5/5 |
| 07_mudanca_de_comportamento | o especialista de texto piora aos poucos | 0.7962 | 0.7626 | 0.5693 | 0.7852 | 0.8132 | +0.0335 (+0.0178…+0.0493) | 5/5 |
| 08_falhas_de_worker | 5% das tarefas derrubam o worker na 1ª tentativa (reentrega pela fila) | 0.8481 | 0.8580 | 0.5449 | 0.8481 | 0.8580 | -0.0099 (-0.0226…-0.0031) | 0/5 |
| 09_interrupcao_e_recuperacao | o processo para na metade e é reiniciado do disco | 0.8128 | 0.8061 | 0.5623 | 0.7952 | 0.8473 | +0.0067 (-0.0128…+0.0191) | 3/5 |
| 10_orcamento_limitado | orçamento total de 0,75 por tarefa | 0.6701 | 0.6969 | 0.1391 | 0.6701 | 0.6969 | -0.0269 (-0.0571…-0.0068) | 0/5 |

## Leitura honesta

* **Ganho consistente (5/5 sementes) em 3 de 10 empresas**, todas ligadas ao sinal de qualidade: juiz que mente (05,
  +0,040), juiz que se abstém (06, +0,030) e especialista que piora aos poucos (07, +0,034).
* **Perde para regras fixas em 6 de 10**: alto volume estável (−0,0007, praticamente empate), baixo volume (−0,018:
  60 tarefas não bastam para aprender), provedor fora do ar (−0,004), falhas técnicas (−0,010), falhas de worker
  (−0,010) e orçamento limitado (−0,027). Nesses casos uma regra fixa bem escolhida é melhor e mais simples.
* **Interrupção e recuperação (09):** +0,0067 em média, ganho em 3/5 sementes. O reinício reaproveitou 450
  episódios do disco em cada semente; a utilidade com reinício (0,8128) ficou dentro do ruído da execução sem
  reinício (0,8049) — não há perda mensurável, mas também não se deve ler isso como vantagem do reinício.
* **Falhas de worker (08):** 142 reentregas pela fila nas 5 sementes, 0 em dead-letter, 100% das tarefas
  concluídas. A utilidade é igual à da empresa 04 porque a falha de worker não altera a decisão, só a entrega.
* **Manipulação (05):** quarentena do juiz em todas as sementes (3 por semente), 0 falsos negativos. Em 06 (juiz que
  só se abstém, honesto) 0 falsos positivos. Cadeia de evidências íntegra em todas as empresas e sementes.
* O ganho é medido contra regras escolhidas com conhecimento inicial do cenário; não há medição com modelos ou
  clientes reais.

## O que o Maestro faz / não faz

* **Faz (medido em simulação):** escolhe e reescolhe especialistas pelo resultado observado; detecta juiz
  mentiroso e piora gradual; registra cada decisão com evidência verificável; isola empresas; sobrevive a queda de
  worker e a reinício do processo sem perder tarefas nem memória.
* **Não faz / não comprovado:** ganho com modelos ou clientes reais; vantagem em ambiente estável, com pouco volume
  ou com orçamento apertado; escala entre máquinas.
