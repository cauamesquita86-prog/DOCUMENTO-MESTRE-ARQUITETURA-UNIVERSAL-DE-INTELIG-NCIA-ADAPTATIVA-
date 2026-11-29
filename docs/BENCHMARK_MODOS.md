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

### Resultado simulado (tarefas=300, avaliação 0–19)

Ver a tabela completa em [MODES.md](../benchmarks/results/MODES.md). Leitura:

* **Consolidação** teve a maior acurácia (0,783 vs 0,743 do melhor modelo fixo), a **2,3× o custo** e 2× a latência,
  e nenhuma tarefa sem resposta quando um provedor falhou.
* **Paralelo por maioria simples** ficou **abaixo** do melhor modelo fixo (0,723): votar com modelos piores dilui o
  melhor. O valor do paralelo está em ver divergências e resistir a falhas, não em acurácia automática.
* **Roteamento automático (equilibrada)** ficou preso no modelo barato (0,521) — **defeito encontrado nesta rodada**:
  sem exploração, modelos nunca usados nunca são observados. A opção `explore` (padrão desligada, porque custa
  chamadas) melhora para 0,625, ainda abaixo do modelo fixo. Classificação: **PENDENTE** (melhorar a estratégia de exploração).

## Protocolo para benchmark REAL (quando houver chaves)

1. Defina **limite de orçamento** em *Consumo e orçamento* antes de tudo e cadastre os preços do seu contrato.
2. Monte dois conjuntos de tarefas **antes de ver qualquer resposta**: calibração (≥ 10 por categoria) e avaliação
   (≥ 20 por categoria), com resposta esperada ou rubrica escrita. Não troque tarefas depois de ver resultados.
3. Na calibração, escolha o melhor modelo fixo e os parâmetros (estratégia, n, consolidador). Congele.
4. Na avaliação, rode cada modo uma vez por tarefa; exporte o histórico (*Conta → Exportar meus dados*).
5. Pontue às cegas (sem saber qual modo gerou a resposta) ou com verificação automática quando houver resposta exata.
6. Publique: tarefas (ou descrição se forem privadas), modelos e datas, preços usados, acurácia, custo, latência,
   falhas e **todos** os resultados, inclusive os desfavoráveis. Rotule como **REAL**, separado dos simulados.
