# Glossary / Glossário — MAESTRO

Terminology used consistently in the English and Portuguese documentation and interface. Identifiers, commands, API
fields and stored status values are **never translated** (they appear in `code` style). The interface translates
displayed statuses; the stored value is the Portuguese original shown in the third column.

Terminologia usada de forma consistente na documentação e na interface em inglês e em português. Identificadores,
comandos, campos da API e valores de estado guardados **nunca são traduzidos** (aparecem em `código`). A interface
traduz os estados exibidos; o valor guardado é o original em português da terceira coluna.

## Core concepts / Conceitos do núcleo

| English | Português | Notes / Observações |
|---|---|---|
| specialist | especialista | a model, tool or service that solves a kind of task / modelo, ferramenta ou serviço |
| coordinator (core) | coordenador (núcleo) | `Coordinator` |
| router / routing | roteador / roteamento | `AdaptiveRouter`, `RuleBasedRouter`, `CascadeRouter` |
| discounted Thompson sampling | Thompson sampling descontado | not translated as a method name / nome do método não traduzido |
| change detection (Page-Hinkley) | detecção de mudança (Page-Hinkley) | `PageHinkley` |
| circuit breaker (closed, open, half-open) | circuit breaker (fechado, aberto, meio-aberto) | `CircuitBreaker` |
| process isolation | isolamento por processo | `IsolatedSpecialist` |
| answer key | gabarito | benchmark only / só no benchmark |
| verifier | verificador | production decision / decisão em produção |
| hash chain (tamper-evident) | cadeia de hash (detecta adulteração) | `ExperienceStore` |
| policy gate | portão de validação de políticas | `PolicyGate` |
| budget | orçamento | per run/day/month / por execução/dia/mês |
| showcase | vitrine | `python -m maestro serve` |
| simulated / simulator | simulado / simulador | never counts as real / nunca conta como real |
| BYOK (bring your own key) | BYOK (sua própria chave) | |
| orchestration mode: single, parallel, sequential, cross-review, consolidation, team, automatic | modo: individual, paralelo, sequencial, revisão cruzada, consolidação, equipe, automático | `single`, `parallel`, `sequential`, `review`, `consolidate`, `team`, `auto` |

## MAVE

| English | Português | Stored value / Valor guardado |
|---|---|---|
| Autonomous Validation (MAVE) | Validação Autônoma (MAVE) | — |
| check | verificação | `Check` |
| level of proof: static analysis, local test, simulated test, real integration test, operational validation | nível de prova: análise estática, teste local, teste simulado, teste de integração real, validação operacional | `static`, `local`, `sim`, `real`, `ops` |
| PASSED WITH REAL EVIDENCE | APROVADO COM EVIDÊNCIA REAL | `APROVADO COM EVIDÊNCIA REAL` |
| PASSED IN SIMULATION | APROVADO EM SIMULAÇÃO | `APROVADO EM SIMULAÇÃO` |
| PASSED IN LOCAL TEST | APROVADO EM TESTE LOCAL | `APROVADO EM TESTE LOCAL` |
| FAILED | REPROVADO | `REPROVADO` |
| INCOMPLETE | INCOMPLETO | `INCOMPLETO` |
| AWAITING CREDENTIAL | AGUARDANDO CREDENCIAL | `AGUARDANDO CREDENCIAL` |
| AWAITING AUTHORIZATION | AGUARDANDO AUTORIZAÇÃO | `AGUARDANDO AUTORIZAÇÃO` |
| BLOCKED BY EXTERNAL DEPENDENCY | BLOQUEADO POR DEPENDÊNCIA EXTERNA | `BLOQUEADO POR DEPENDÊNCIA EXTERNA` |
| NOT TESTED | NÃO TESTADO | `NÃO TESTADO` |
| fix states: APPROVED, PARTIALLY VALIDATED, REJECTED, ROLLED BACK, INCONCLUSIVE, NOT EXECUTED, UNDER VERIFICATION | estados de correção: APROVADA, PARCIALMENTE VALIDADA, REPROVADA, REVERTIDA, INCONCLUSIVA, NÃO EXECUTADA, EM VERIFICAÇÃO | same as Portuguese / iguais ao português |
| HYPOTHESIS / INCONCLUSIVE (diagnosis) | HIPÓTESE / INCONCLUSIVO (diagnóstico) | `HIPÓTESE`, `INCONCLUSIVO` |
| finding (lint) | apontamento | — |
| fix proposal | proposta de correção | `proposal_files` |
| approve / reject (a proposal) | aprovar / rejeitar | API values `aprovar`, `rejeitar` |
| approved scope | escopo aprovado | `approved_scope` |
| regression (tests) | regressão | — |
| selective rollback | reversão seletiva | `rollback` |
| independent verification | verificação independente | `Verifier`, `verify_fix`, `verify_report` |
| technical memory | memória técnica | `mave_knowledge` |
| recurring pattern (not confirmed) | padrão recorrente (não confirmado) | `padrão recorrente (não confirmado)` |
| rejected strategy — human decision | estratégia rejeitada — decisão humana | `estratégia rejeitada`, `decisão humana` |
| deferred (lazy) import | import tardio | — |
| load-time cycle | ciclo na carga | — |
| textual reading (not AST) | leitura textual (não AST) | `basis: "textual"` |
| unresolved (computed-path) import | importação não resolvida (caminho calculado) | `unresolved` |
| dependency ecosystem / lockfile | ecossistema de dependências / trava (lockfile) | — |
| not verified | não verificado | `not_verified` |
| dashboard | painel | `/api/mave/overview` |
| run (n.) | execução | — |
| queued, running, completed, completed with discrepancies, failed, cancelled | na fila, executando, concluída, concluída com divergências, falhou, cancelada | stored as Portuguese / guardados em português |

## Interface and security / Interface e segurança

| English | Português |
|---|---|
| connection | conexão |
| deployment (Azure) | implantação (Azure) |
| endpoint | ponto de extremidade |
| master key | chave mestra |
| two-factor authentication (2FA) | verificação em dois fatores (2FA) |
| audit log | registro de auditoria |
| sign in / sign out | entrar / sair |
| skip to content | pular para o conteúdo |
