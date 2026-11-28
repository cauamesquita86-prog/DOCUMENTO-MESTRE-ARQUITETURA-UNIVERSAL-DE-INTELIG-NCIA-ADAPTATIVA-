# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/);
versionamento [SemVer](https://semver.org/lang/pt-BR/).

## [Não lançado]

### Corrigido (auditoria de engenharia 2026-11-28 — docs/AUDITORIA_ENGENHARIA.md)
- F1 (P1): exceção no verificador derrubava o núcleo; agora isolada como evento `verifier_error`.
- F2: exceção em comparador de avaliação isolada (`evaluator_error`).
- F3: `policy_utilities()` não altera mais o modo guloso do roteador do chamador.
- F4: orçamento considera `verifier_cost` antes de cada chamada.
- F5: snapshot do `AdaptiveRouter` inclui o estado do RNG (campo opcional; snapshots v0.2.0 continuam válidos).
- F6: timeout de rede nos adaptadores → `BackendTimeout`, classificado como `timeout`.
- F7: `ExperienceStore.failures()` filtra no SQL.

### Adicionado
- F8: eventos do núcleo emitidos via `logging.getLogger("maestro")`.
- README: escopo do `PolicyGate`, da memória e do timeout descrito sem exagero.

### Corrigido (anteriormente)
- CI: `pip-audit` falhava em 3 execuções seguidas por CVEs em `filelock`/`setuptools` do ambiente do runner. Agora roda em venv isolado só com o Maestro.
- Teste de vazão da memória reprovava no Windows (284 episódios/s medidos; limite reduzido para 100/s, documentado).
- Closures de timeout/relógio capturavam variáveis de laço (ruff B023).
- `maestro-bench` falhava no Windows (UnicodeEncodeError no console cp1252); arquivos de saída e leitura agora usam UTF-8 explícito. Teste de regressão adicionado.
- `ExperienceStore` passa a fechar conexões esquecidas na coleta de lixo.
- `public/` desatualizado em relação ao código; detectado pela própria verificação da CI.

### Adicionado
- README reescrito para visitantes externos; `docs/INSTALACAO.md`, `CONFIGURACAO.md`, `EXECUCAO.md`, `TESTES.md`, `SOLUCAO_DE_PROBLEMAS.md` e `FAQ.md`.
- `examples/quickstart.py` (componentes reais, sem rede) com teste.
- Marcadores pytest por categoria; ruff; cobertura; CI em Linux/Windows/macOS com permissões mínimas.
- `CODE_OF_CONDUCT.md`, modelos de issue e de PR, contato privado de vulnerabilidades.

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
