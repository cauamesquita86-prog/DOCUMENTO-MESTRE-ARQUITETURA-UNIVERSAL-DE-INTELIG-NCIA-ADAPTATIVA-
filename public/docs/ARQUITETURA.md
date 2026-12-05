# Arquitetura

## Visão geral

```
                 ┌──────────────────────────── Coordinator ────────────────────────────┐
  Task ────────► │ 1. candidatos = especialistas cujo domínio cobre task.category      │
                 │ 2. Router.select(task, candidatos) ──► (escolhido, scores)          │
                 │ 3. Specialist.solve(task)   [isolado: exceção ≠ queda do núcleo]   │
                 │ 4. Evaluator.evaluate(task, valor) ──► qualidade ∈ [0,1]            │
                 │ 5. Router.update(categoria, especialista, qualidade, custo, lat.)  │
                 │ 6. ExperienceStore.record(...)  +  audit_log (JSONL)               │
                 │ 7. falhou com exceção e há tentativas/orçamento? volta ao passo 2   │
                 └──────────────────────────────────────────────────────────────┬──────┘
                                                                                 ▼
                                                                              Outcome
```

Código: `src/maestro/`.

| Módulo | Responsabilidade |
|---|---|
| `types.py` | `Task`, `SpecialistOutput`, `Evaluation`, `Decision`, `Outcome` — tipos serializáveis |
| `specialists.py` | Interface `Specialist`; especialistas simulados e adaptador de funções |
| `routing.py` | `FixedRouter` (A), `RuleBasedRouter` (B), `AdaptiveRouter` (C) |
| `evaluation.py` | Comparadores, `Evaluator`, agregação de métricas, IC 95% |
| `memory.py` | `ExperienceStore`: episódios e snapshots de política em SQLite |
| `coordinator.py` | Núcleo: seleção, execução isolada, avaliação, aprendizado, tentativas, orçamento |
| `tasks.py` | Gerador de tarefas com verdade de referência independente |
| `benchmark.py` | *The Intelligence Routing Challenge* |

## Contratos

**Categoria.** Cadeia hierárquica `"dominio.operacao"`. Um especialista declara
domínios (`"math"`, `"text.upper"` ou `"*"`). `can_handle` casa por igualdade
ou prefixo `dominio.`. O domínio também é o nível de compartilhamento
estatístico do roteador adaptativo.

**Especialista.** `solve(task, attempt) -> SpecialistOutput(value, cost, latency)`
ou exceção. Declara `nominal_cost` e `nominal_latency` (usados como estimativa
inicial e para orçamento). Qualquer componente que cumpra esse contrato —
uma função Python, um modelo local, uma API — pode ser plugado.

**Roteador.** `select(task, candidatos) -> (nome | None, scores)`;
`update(categoria, especialista, qualidade, custo, latência)`;
`state_dict()/load_state_dict()` para persistência e rollback.
Os `scores` de todos os candidatos são registrados (auditabilidade).

**Avaliador.** `evaluate(task, valor) -> Evaluation | None`. Retorna `None`
quando a tarefa não tem referência — a tarefa é executada, mas **nada é
aprendido** dela (`Outcome.evaluated = False`).

## Integração núcleo ↔ plataforma (2026-12-05)

Até esta revisão, o núcleo adaptativo (`coordinator`, `routing`, `memory`) e a plataforma de produto
(`platform/`, `bridge/`, `discovery/`) não se importavam: o roteador adaptativo só operava sobre especialistas
simulados. O grafo de dependências agora inclui estas ligações (todas cobertas por testes e mutantes):

```
Maestro.run(mode=auto, strategy=adaptive, category=c)
  │ _macs_guard (kill switch / MACS)                          ← inalterado: nenhum caminho novo contorna o MACS
  │ router.rank(strategy=balanced)  → elegíveis + exclusões + teto de custo por chamada (orçamento)
  │ platform/adaptive.rerank        → AdaptiveRouter (núcleo) reordena SÓ os elegíveis
  │     estado = replay determinístico das notas do usuário (ratings) em respostas independentes da categoria c
  │     falha técnica → circuito (vai para o fim); nunca vira nota
  │ Platform.run → provedores (BYOK)  → calls (custo, latência, status) + run_categories(run_id → c)
  └ Maestro.rate(call, nota) → próxima decisão (sem estado escondido; rollback = `until`)

MACS.execute(ferramenta) ── barreira de tempo (platform/fence.py) ── orquestrador / memória / MAVE / descoberta
descoberta.processar|consultar (ferramentas MACS, negadas por padrão) ── Maestro.discovery_* ── discovery/ (SQLite por usuário)
adapters.py · platform/providers.py · bridge/ ── maestro/openai_contract.py (forma única do corpo /chat/completions)
```

O que **não** existe (para evitar leituras exageradas):

- **Aprendizado contínuo / esquecimento catastrófico.** O aprendizado é estatística por (categoria, modelo) com
  desconto exponencial (γ = 0,98): esquecer o passado distante é proposital, para acompanhar mudanças. Não há
  rede neural nem retreino, logo o problema de esquecimento catastrófico (perda de habilidades de um modelo
  treinado) não se aplica; o que se mede é a readaptação após mudança (cenários `drift`, `recovery` do benchmark).
- **Raciocínio causal.** `knowledge.py` impede apresentar hipótese como fato sem teste controlado; não faz
  inferência causal. O "diagnóstico" do MAVE agrupa falhas por assinatura (causa comum provável), não é inferência
  causal.
- **Classificação automática de categoria.** A categoria do roteamento adaptativo é declarada no pedido.

## Mapeamento para os cinco pilares

> A tabela abaixo é o retrato da v0.1, mantido como histórico. Estado atual: seção anterior e
> `docs/CONSOLIDACAO_PENDENCIAS.md`.

| Pilar (documento-mestre) | Situação na v0.1 |
|---|---|
| 2.1 Núcleo coordenador adaptativo | Seleção adaptativa por critério matemático explícito, monitoramento, avaliação e reexecução. **Falta**: interpretação de objetivos e decomposição de problemas. |
| 2.2 Especialistas reconfiguráveis | Interface padronizada; adicionar/remover/substituir em tempo de execução; métricas por especialista. **Falta**: memória operacional por especialista, colaboração entre especialistas, reconfiguração dinâmica de conexões. |
| 2.3 Memória evolutiva | Memória episódica persistente; histórico de decisões e erros; aprendizado incremental sem retreino; snapshots versionados com rollback. **Falta**: memória semântica, validação automática antes de promover uma política, medição de esquecimento. |
| 2.4 Raciocínio contextual e causal | **Não iniciado.** Nenhuma afirmação causal é feita pelo sistema. |
| 2.5 Orquestração com avaliação contínua | Toda execução é avaliada quando há referência; métricas de precisão, custo, latência, falhas, recuperação; estratégia alternativa em falha, dentro de limites de tentativas e orçamento. |

## Decisões de projeto

1. **Sem dependências.** Biblioteca padrão apenas, para maximizar reprodutibilidade.
2. **Ruído determinístico por tarefa.** O acerto de um especialista simulado é
   função de `(semente, especialista, tarefa, tentativa)`. Duas estratégias que
   enviam a mesma tarefa ao mesmo especialista observam o mesmo resultado —
   comparações pareadas com menor variância.
3. **Nova tentativa só em erro detectável.** `retry_on="error"` (padrão) não
   reexecuta respostas erradas, porque em produção isso exigiria um verificador
   que normalmente não existe. `retry_on="failure"` existe para quando houver.
4. **Armazenar ≠ aprender.** O `ExperienceStore` só guarda. O aprendizado está
   no roteador; a memória permite reaquecer (`replay_into`), auditar e reverter.
5. **Nenhuma política é "validada" por padrão.** Snapshots nascem com
   `validated=False`; promover exige ação explícita (ver ROADMAP para a
   validação automática planejada).

## Segurança operacional (estado atual)

* Exceções de especialistas são capturadas e registradas; o núcleo continua.
* Orçamento de custo por coordenador (`budget`): a execução para antes de exceder.
* Limite de tentativas (`max_attempts`).
* Solucionadores simulados usam avaliação por AST com lista branca — nunca `eval`.
* **Não implementado:** timeout por especialista, isolamento de processo,
  permissões por especialista, interrupção externa. Ver [SECURITY.md](../SECURITY.md).
