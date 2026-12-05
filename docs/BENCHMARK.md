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
  Não há defesa implementada (ex.: auditoria por amostragem com gabarito, juízes independentes, limite de variação).
* Reproduzir: `python -c "from maestro import benchmark as B; import json; print(json.dumps(B.run_challenge(range(10), ['adversarial_feedback'])['tests'], indent=1))"`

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
