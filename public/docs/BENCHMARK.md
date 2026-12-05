# The Intelligence Routing Challenge — metodologia

> **v2 (Maestro 0.2):** 11 cenários (`stationary`, `drift`, `drift_gradual`, `recovery`, `cost_shift`, `latency_shift`, `outage`, `novel`, `faults`, `budget`, `noisy_feedback`) e 6 estratégias (`single_model`, `rule_based`, `adaptive`, `adaptive_cd`, `cascade`, `oracle`). As descrições exatas estão em `src/maestro/benchmark.py`, e a configuração completa vai em `results.json` → `meta`.
>
> A significância usa o teste de permutação pareado exato com correção de Holm. Os parâmetros do C+ (Page-Hinkley δ = 0,05, λ = 4) e o verificador simulado da cascata (90% de acerto, custo 0,1) foram fixados antes da primeira execução.
>
> Os ajustes futuros devem usar sementes de validação 100+ (`--seed-offset 100`), nunca as sementes 0..9.
>
> Comando: `python -m maestro.benchmark --seeds 10 --extras --out benchmarks/results`.
>
> As seções abaixo descrevem o ambiente base, que não mudou.

Reprodução completa (≈ 6 s numa CPU comum):

```bash
python -m maestro.benchmark --seeds 10 --ablation --out benchmarks/results
```

Saídas: `benchmarks/results/results.json` (todas as métricas por semente,
configuração completa) e `benchmarks/results/RESULTS.md` (tabelas).

## Ambiente

Seis categorias de tarefa com resposta exata: `math.arith` (expressões
inteiras), `math.sort`, `text.reverse`, `text.upper`, `logic.bool`, e
`text.vowels` (usada como categoria inédita). A verdade de referência é
construída pelo gerador, por um caminho independente dos solucionadores.

Especialistas simulados:

| nome | domínios | P(acerto) | custo | latência média (s) |
|---|---|---|---|---|
| math_expert | math | 0,97 | 1,0 | 0,20 |
| text_expert | text | 0,95 | 1,0 | 0,20 |
| logic_expert | logic | 0,96 | 0,8 | 0,15 |
| generalist | * | 0,80 | 3,0 | 0,80 |

Latência observada = média × lognormal(0; 0,25). Erros produzem respostas
plausíveis porém erradas (ex.: ±1, troca de caracteres, booleano invertido).
O perfil imita a situação típica "modelo grande caro e genérico vs. modelos
pequenos especializados", mas os números são escolhas de projeto, não medições.

## Cenários

| cenário | tarefas | o que muda |
|---|---|---|
| `stationary` | 600 | nada |
| `drift` | 900 | no passo 300, P(acerto) do text_expert cai de 0,95 para 0,30 |
| `novel` | 600 | a partir do passo 400, a categoria `text.vowels` passa a aparecer |
| `faults` | 600 | 10% das chamadas lançam exceção; até 2 tentativas |

## Controles de justiça

* Todas as estratégias recebem **exatamente** as mesmas tarefas por semente.
* O ruído de um especialista depende só de (semente, especialista, tarefa,
  tentativa): resultados pareados.
* A estratégia B usa o **melhor** mapeamento verdadeiro inicial, por domínio —
  um baseline forte, não um espantalho.
* A estratégia C começa sem conhecimento algum (prior uniforme).
* Os hiperparâmetros de C (γ = 0,98, η = 0,5, ρ = 0,2) e os pesos de
  utilidade foram fixados antes da primeira execução e não foram ajustados
  com base nos resultados. A tabela de sensibilidade a γ é apenas descritiva.
* Nova tentativa só em exceção (`retry_on="error"`), para todas as estratégias.

## Limitações conhecidas

1. **Especialistas simulados.** O benchmark mede algoritmos de roteamento,
   não capacidades de IA. Erros reais de modelos são correlacionados com o
   conteúdo da tarefa; aqui são independentes.
2. **Avaliação com gabarito.** O roteador aprende a partir de uma avaliação
   que conhece a resposta correta. Em produção, o sinal de retorno costuma ser
   ruidoso, atrasado ou ausente.
3. **O cenário de deriva favorece estratégias adaptativas por construção.**
   Ele existe para medir *quanto* da perda é recuperada, não para provar
   superioridade geral.
4. **Categoria inédita "fácil".** Pertence a um domínio conhecido; regras por
   prefixo já resolvem. Uma categoria de domínio realmente novo ainda não é
   testada.
5. **Escala pequena** (4 especialistas, 6 categorias). Comportamento com
   dezenas de especialistas não foi medido.
6. **Comparação externa parcial:** uma cascata inspirada em FrugalGPT, com verificador simulado. RouteLLM exige modelos reais e roteadores treinados; está planejado.
7. O overhead de roteamento é tempo de parede em Python puro e varia com a máquina.

## Critérios de aceitação desta versão

* Reprodutibilidade: mesma semente → mesmas métricas (teste automatizado).
* O oráculo é limite superior de utilidade (teste automatizado).
* Todos os números citados no README vêm de `RESULTS.md` gerado pelo comando acima.

## Cenário adversarial (2026-12-05)

`adversarial_feedback`: deriva abrupta (o `text_expert` cai de 0,95 para 0,30 no passo 300) e, a partir do mesmo
passo, o verificador do qual as estratégias aprendem é **comprometido** nas tarefas de texto: inverte o julgamento.
Todas as estratégias que usam verificador (adaptativas e cascata) recebem o MESMO juiz comprometido.

10 sementes (0–9), média ± IC 95%; teste de permutação exato pareado + Holm:

| estratégia | acerto na janela afetada (texto, passos 300–900) | utilidade total |
|---|---|---|
| single_model | 0,791 ± 0,013 | 0,566 ± 0,010 |
| rule_based | 0,309 ± 0,022 | 0,724 ± 0,009 |
| adaptive | 0,327 ± 0,023 | 0,713 ± 0,009 |
| adaptive_cd | 0,326 ± 0,023 | 0,713 ± 0,009 |
| cascade | 0,314 ± 0,020 | 0,685 ± 0,006 |
| oracle | 0,791 ± 0,013 | 0,807 ± 0,003 |

* adaptive − rule_based: **−0,0104 ± 0,0019** (p_Holm = 0,002). Com feedback honesto (`noisy_feedback`) a mesma
  comparação é **+0,0386 ± 0,0085**.
* **Resultado desfavorável, registrado como é:** com juiz malicioso o roteador adaptativo NÃO se recupera da deriva
  (0,33 de acerto contra 0,79 possível) e perde para regras fixas, porque o aprendizado é o próprio vetor de ataque.
  (Resultado anterior à defesa abaixo; mantido para comparação.)
* Reproduzir: `python -c "from maestro import benchmark as B; import json; print(json.dumps(B.run_challenge(range(10), ['adversarial_feedback'])['tests'], indent=1))"`

## Defesa contra feedback comprometido: `adaptive_audit` (calibrada em 2026-12-05)

Mecanismo genérico (`src/maestro/feedback.py`, `VerifierTrust`) — não conhece o ataque, a categoria nem o momento:
auditoria por amostragem (20% das tarefas, sorteio determinístico com segredo do operador; custo 0,5 por auditoria)
compara o veredito do juiz com uma referência independente (no benchmark: o gabarito; em produção: conferência humana
ou ferramenta exata). Confiança Beta com esquecimento (0,85) por categoria E por domínio (`pool_domain`). Quarentena
só com EVIDÊNCIA: P(acerto do juiz < 0,7 | auditorias) ≥ 0,95 (mín. 4 auditorias); liberação quando ≤ 0,05. Em
quarentena o feedback do juiz é ignorado (nunca invertido) e a auditoria sobe 4×. Parâmetros fixos em todos os
cenários (`AUDIT_PARAMS`). A versão anterior (regra da média, 10%) gerava 96 quarentenas falsas com juiz honesto em
10 sementes; a calibrada gera 0. Detalhes, grade de calibração e resultados negativos:
`docs/auditoria_extrema/RELATORIO_INTELIGENCIA_ADAPTATIVA.md`. Cenário integrado novo: `combined_failures` (falhas
de infraestrutura + deriva + indisponibilidade de math + ataque ao juiz em texto e ataque parcial em lógica).

Utilidade total, 10 sementes, média ± IC 95% (entre parênteses: acerto na janela afetada); FP = quarentenas com juiz
honesto/fora do ataque; FN = sementes sem detecção:

| cenário | rule_based | adaptive_cd | adaptive_audit | cascade | FP | FN | atraso (med/máx) |
|---|---|---|---|---|---|---|---|
| noisy_feedback (honesto) | 0,722 ± 0,008 (0,30) | 0,766 ± 0,008 (0,62) | 0,765 ± 0,007 (0,64) | 0,789 ± 0,006 (0,81) | 0 | – | – |
| missing_feedback (honesto) | 0,722 ± 0,008 | 0,746 ± 0,011 | 0,753 ± 0,013 | 0,749 ± 0,007 | 0 | – | – |
| adversarial_feedback | 0,724 ± 0,009 (0,31) | 0,713 ± 0,009 (0,33) | 0,756 ± 0,010 (0,61) | 0,685 ± 0,006 | 0 | 0 | 94 / 140 |
| contradictory_feedback | 0,721 ± 0,006 | 0,722 ± 0,007 | 0,744 ± 0,014 | 0,730 ± 0,007 | 0 | 2 | 175,5 / 424 |
| intermittent_attack | 0,714 ± 0,011 | 0,719 ± 0,006 | 0,750 ± 0,010 | 0,731 ± 0,010 | 0 | 0 | 85,5 / 128 |
| attack_all_categories | 0,719 ± 0,011 | 0,666 ± 0,018 | 0,741 ± 0,012 | 0,534 ± 0,008 | 0 | 0 | 47 / 93 |
| combined_failures (integrado) | 0,683 ± 0,005 (0,31) | 0,669 ± 0,005 | 0,702 ± 0,006 (0,57) | 0,632 ± 0,007 | 0 | texto 0/10; lógica 9/10 | texto 48–154 |

Testes pareados (permutação exata + Holm):
* adaptive_audit − adaptive_cd: **significativo** em adversarial (+0,043), contradictory (+0,022), intermittent
  (+0,031), attack_all (+0,075), combined (+0,033); não significativo em noisy (−0,001) e missing (+0,006);
  idêntico em stationary.
* adaptive_audit − rule_based: **significativo e positivo** em todos os cenários de feedback (+0,019 a +0,043);
  **perde** em stationary (−0,0036, p_Holm = 0,014): o custo de aprender.

Limites: ataque parcial e tardio (lógica no `combined_failures`) detectado só em 1/10; a cascata ainda vence com juiz
honesto; atacante que conhece o segredo do sorteio evade; depende de referência confiável; simulado — nenhum juiz real
avaliado. Testes: `tests/test_feedback_trust.py`.

## Comparação com RouteLLM (análise, sem execução)

RouteLLM (Ong et al., 2024) treina roteadores binários (modelo forte × fraco) a partir de **dados de preferência
humana** (Chatbot Arena) e escolhe por limiar de custo. O Maestro aprende **online** (Thompson sampling descontado)
a partir de resultado observado/verificador, entre N especialistas, sem treino prévio.

| Aspecto | RouteLLM | Maestro |
|---|---|---|
| Sinal de aprendizado | preferências rotuladas, offline | resultado/verificador, online |
| Nº de modelos | 2 (forte/fraco) | N |
| Deriva de qualidade | exige retreino | adapta (ver `drift`, `drift_gradual`, `recovery`) |
| Dependência de feedback | só no treino | contínua: vulnerável a feedback adversarial (tabela acima) |
| Partida a frio | boa (já treinado) | explora no início |

**Não comparado empiricamente:** executar RouteLLM exige baixar modelos/roteadores treinados (proibido nesta fase,
custo zero, sem downloads pesados) e respostas reais de LLMs. Sem essa execução não há base para afirmar
superioridade de nenhum dos dois. Interface preparada: qualquer roteador que implemente
`maestro.routing.Router.select(task, candidates)` entra no `run_challenge` por `factory=`.
Benchmark sintético de latência da decisão do roteador da plataforma: `scripts/bench_router.py` (p50/p95/p99).
