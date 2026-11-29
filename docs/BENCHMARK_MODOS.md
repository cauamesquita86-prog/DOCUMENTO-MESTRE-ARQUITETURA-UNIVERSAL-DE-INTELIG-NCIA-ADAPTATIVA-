# Benchmark dos modos de uso — protocolo e resultados

Objetivo: medir quando vale usar o MAESTRO (paralelo, roteamento, consolidação) em vez de um único modelo, **sem
escolher só exemplos favoráveis**.

## Dois níveis, sempre separados

| Nível | O que é | Onde está | Pode ser citado como evidência de IA real? |
|---|---|---|---|
| Simulado | mundo sintético com acurácia/custo/latência/falha ocultos por categoria | `scripts/modes_benchmark.py` → [MODES.md](../benchmarks/results/MODES.md); `scripts/router_benchmark.py` → [ROUTER.md](../benchmarks/results/ROUTER.md) | **Não.** Mostra o comportamento do método sob hipóteses declaradas |
| Funcional (simulador de protocolo) | os 5 adaptadores reais + cenários A–G contra o simulador local | `scripts/multimodel_scenarios.py` → [SCENARIOS.md](../benchmarks/results/SCENARIOS.md) | **Não.** Mostra que o caminho de software funciona |
| Real | suas chaves, suas tarefas | protocolo abaixo | Sim, com metodologia e dados publicados |

## Metodologia do benchmark simulado

* 6 categorias: programação, análise de documentos, raciocínio, pesquisa estruturada, resolução de problemas, planejamento.
* 4 modelos sintéticos (grande/caro, médio, pequeno/barato, instável com 20% de falha); pequena variação por semente.
* **Calibração** (sementes 100–119): só aqui se escolhe o "melhor modelo fixo" do modo individual — o que favorece
  o modo individual, de propósito. **Avaliação** (sementes 0–19): todos os números publicados.
* Hipóteses desfavoráveis ao MAESTRO: 30% das tarefas difíceis para **todos** (erros correlacionados); o consolidador
  também erra quando não há maioria.
* Métricas: acurácia, custo por tarefa, latência por tarefa, fração sem resposta (falha de provedor), por categoria.

### Resultado simulado (avaliação 0–19) — tabelas completas em [MODES.md](../benchmarks/results/MODES.md)

| modo | mundo generalista (300 tarefas) | mundo de especialistas (3000 tarefas) |
|---|---|---|
| melhor modelo fixo (escolhido na calibração) | **0,743** | 0,647 |
| paralelo por maioria | 0,723 | 0,655 |
| roteamento equilibrada (padrão) | 0,521 | 0,583 |
| roteamento + exploração mínima | 0,625 | 0,639 |
| **roteamento por qualidade + UCB (novo)** | 0,685 | **0,689** (a ~35% do custo do modelo fixo) |
| consolidação | **0,783** (2,3× o custo) | **0,711** (2,3× o custo) |

## Investigação: por que o roteador ficava abaixo do melhor modelo fixo

Experimentos registrados (mesmas sementes, variando uma coisa por vez):

1. **Equilibrada escolhia 100% o modelo barato.** Qualidade desconhecida recebia a média dos conhecidos — ou seja,
   *igual para todos* — e o custo desempatava. O barato vencia, os outros nunca eram chamados, a qualidade deles nunca
   era observada. Defeito de projeto, não de implementação.
2. **Exploração mínima deixava as escolhas quase aleatórias** (~25% para cada modelo). Com só 30% das respostas
   avaliadas, a qualidade vinha de 1–2 notas; a normalização min-max transformava 0,62 contra 0,60 em 1 contra 0.
3. **"Qualidade" sem exploração acertava 0,742 por sorte**: o desempate é alfabético e o melhor modelo vinha primeiro.
   Reordenando os nomes, o resultado mudaria — não é aprendizado.
4. **Correção: UCB** (`ucb` no roteador; na interface, "aprender com as minhas notas"). Qualidade = média das notas +
   bônus que encolhe com o número de notas. Modelo sem notas recebe o maior bônus e é experimentado; com notas
   suficientes, vence quem acerta mais. Padrão continua desligado (gasta chamadas para aprender).
5. **Onde o roteamento pode ganhar:** só quando o melhor modelo **muda conforme o tipo de tarefa** (mundo de
   especialistas). Num mundo em que um modelo é o melhor em tudo, nenhum roteador supera escolher esse modelo — no
   máximo empata, pagando a exploração.
6. **Limitação que permanece (PENDENTE):** a plataforma guarda estatísticas por modelo, não por tipo de tarefa (exceto
   especialidades atribuídas à mão). O ganho do item 5 exige estatísticas por categoria; ainda não implementado.

Conclusão para o produto: hoje o valor demonstrável do MAESTRO está em **consolidação (acurácia), paralelo
(divergências visíveis e resistência a falhas) e controle de custo**, não no roteamento automático.

## Protocolo para benchmark REAL — `scripts/real_benchmark.py`

Ferramenta pronta: tarefas **geradas por programa com gabarito calculado** em 6 categorias (problemas, programação —
saída de um programa, análise de documento, raciocínio, dados estruturados, planejamento), calibração e avaliação
com sementes diferentes, verificação objetiva pela linha `RESPOSTA:`, modos individual / paralelo / consolidação /
roteamento UCB / sequencial em 2 etapas, teto de gasto total obrigatório, saída rotulada REAL. Limitações: amostra
pequena por padrão (3 por categoria), sem medir variação entre repetições, sem texto livre. Roteiro manual equivalente:

1. Defina **limite de orçamento** em *Consumo e orçamento* antes de tudo e cadastre os preços do seu contrato.
2. Monte dois conjuntos de tarefas **antes de ver qualquer resposta**: calibração (≥ 10 por categoria) e avaliação
   (≥ 20 por categoria), com resposta esperada ou rubrica escrita. Não troque tarefas depois de ver resultados.
3. Na calibração, escolha o melhor modelo fixo e os parâmetros (estratégia, n, consolidador). Congele.
4. Na avaliação, rode cada modo uma vez por tarefa; exporte o histórico (*Conta → Exportar meus dados*).
5. Pontue às cegas (sem saber qual modo gerou a resposta) ou com verificação automática quando houver resposta exata.
6. Publique: tarefas (ou descrição se forem privadas), modelos e datas, preços usados, acurácia, custo, latência,
   falhas e **todos** os resultados, inclusive os desfavoráveis. Rotule como **REAL**, separado dos simulados.
