# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/);
versionamento [SemVer](https://semver.org/lang/pt-BR/).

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
