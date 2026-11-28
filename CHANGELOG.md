# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/);
versionamento [SemVer](https://semver.org/lang/pt-BR/).

## [0.2.0] — 2026-11-28

### Corrigido (auditoria: docs/AUDITORIA.md)
- `RecursionError` com expressões longas: os solucionadores agora limitam o tamanho da entrada.
- Injeção de atributos via snapshot: `load_state_dict` usa lista branca de parâmetros.
- A acurácia contava tarefas sem gabarito como acerto.
- O orçamento podia ser excedido: a estimativa agora usa o custo observado.
- `ExperienceStore` falhava quando usada em outra thread.
- Atualização do roteador com custo O(total de braços).

### Adicionado
- Timeout, circuit breaker, requisitos por tarefa (`max_cost`, `max_latency`), classificação de erros e catálogo de especialistas.
- Verificador de produção separado do gabarito (`retry_on="verifier"`, `learn_from="verifier"`).
- Detecção de mudança de regime (Page-Hinkley) e `explain()`/`uncertainty()` no roteador adaptativo.
- `CascadeRouter`, `ToolSpecialist` e adaptadores `OpenAICompatibleBackend`/`AnthropicBackend` via `LLMSpecialist`.
- Memória v2 com migração, cadeia SHA-256, namespaces, backup, expiração, eventos e auditoria de políticas.
- `PolicyGate`, para validar uma política antes de promovê-la, com rollback.
- `KnowledgeBase` com estados epistêmicos e sondagem intervencional.
- Benchmark v2 com 11 cenários e 6 estratégias, permutação + Holm, experimentos H9 e de diagnóstico.
- Site com laboratório executando o código real no navegador (Pyodide) e testes de navegador.
- 98 testes de unidade, integração, sistema, regressão, carga e segurança; CI com verificação do build e auditoria de dependências.

### Alterado
- As regras do baseline B passam a ser derivadas automaticamente do elenco.

## [0.1.0] — 2026-11-28

### Adicionado
- Núcleo `Coordinator`: seleção de candidatos por domínio, execução com
  isolamento de falhas, avaliação, aprendizado online, novas tentativas
  (`retry_on="error"|"failure"`), orçamento de custo, log de auditoria JSONL.
- Interface `Specialist`; `SimulatedSpecialist` (ruído determinístico por
  tarefa) e `FunctionSpecialist`.
- Roteadores `FixedRouter`, `RuleBasedRouter`, `AdaptiveRouter` (Thompson
  sampling descontado, compartilhamento hierárquico, penalização de custo e
  latência, `state_dict`).
- `ExperienceStore`: episódios e snapshots de política em SQLite, rollback,
  reaquecimento (`replay_into`).
- Benchmark *The Intelligence Routing Challenge*: cenários `stationary`,
  `drift`, `novel`, `faults`; oráculo; IC 95%; diferenças pareadas;
  sensibilidade ao fator de desconto.
- Documentação: arquitetura, modelos matemáticos, metodologia, hipóteses,
  trabalhos relacionados, licença, roadmap, segurança, contribuição.
- 45 testes automatizados; CI no GitHub Actions.
