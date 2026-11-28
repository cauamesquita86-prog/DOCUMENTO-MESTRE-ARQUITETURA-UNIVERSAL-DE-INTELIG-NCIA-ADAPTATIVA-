# Roadmap

Cada item só é considerado concluído com especificação, implementação,
testes e critério de aceitação objetivo.

## Fase 1 — Formalização ✅ (v0.1.0)
- [x] Documentação da arquitetura e responsabilidades
- [x] Interfaces (especialista, roteador, avaliador, memória)
- [x] Modelo matemático de seleção e métricas
- [x] Hipóteses formuladas e rastreadas (`docs/HIPOTESES.md`)

## Fase 2 — Prova de conceito ✅ parcial (v0.1.0)
- [x] Núcleo coordenador
- [x] Três especialistas (+ generalista) — **simulados**
- [x] Roteamento A/B/C
- [x] Testes automatizados e CI
- [x] Benchmark com 4 cenários
- [ ] Especialistas baseados em modelos reais (ao menos 2 provedores ou modelos locais)
- [ ] Conjunto de tarefas público (ex.: subconjuntos de GSM8K, HumanEval, MMLU) com avaliadores
- [ ] Decomposição de tarefas compostas em subtarefas
- [ ] Timeout por especialista e execução em processo isolado

## Fase 3 — Memória e adaptação
- [x] Memória episódica persistente (SQLite)
- [x] Snapshots versionados e rollback
- [ ] Validação automática antes de promover uma política (teste em *holdout*; promover só se não houver degradação significativa)
- [ ] Experimento H9: roteador frio vs. reaquecido
- [ ] Protocolo de medição de esquecimento catastrófico (aplicável quando houver componentes com pesos treináveis)
- [ ] Memória semântica (fatos) separada da episódica

## Fase 4 — Inteligência contextual
- [ ] Grafo de conhecimento mínimo com proveniência (fato observado / hipótese / inferência / desconhecido)
- [ ] Representação de grafos causais (DAG) e testes contrafactuais em dados sintéticos com causalidade conhecida
- [ ] Validação de hipóteses

## Fase 5 — Otimização
- [ ] Execução assíncrona e paralela (`asyncio`)
- [ ] Roteamento para múltiplos especialistas e agregação (votação / verificação cruzada)
- [ ] Perfil de latência e memória do núcleo em escala (100+ especialistas)

## Fase 6 — Validação pública
- [ ] Comparação com RouteLLM e cascata estilo FrugalGPT
- [ ] Demonstração interativa que executa o código real (sem animações simuladas)
- [ ] Publicação de metodologia e dados
- [ ] Definição da licença (pré-requisito para contribuições externas)
