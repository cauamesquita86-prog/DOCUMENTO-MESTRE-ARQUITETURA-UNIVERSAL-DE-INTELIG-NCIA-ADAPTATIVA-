# Roadmap técnico

**Idioma:** [English](docs/en/ROADMAP.md) · Português (Brasil)

Cada item só é concluído com especificação, implementação, testes e critério objetivo de aceitação. Achados de origem: [docs/AUDITORIA_ENGENHARIA.md](docs/AUDITORIA_ENGENHARIA.md).

## Concluído
- [x] v0.1: núcleo, três estratégias, memória, benchmark com 4 cenários
- [x] v0.2: auditoria e correções; resiliência; adaptadores; memória v2; portão de políticas; conhecimento epistêmico; benchmark com 11 cenários; CI em 3 sistemas operacionais
- [x] Auditoria de engenharia de 2026-11-28: F1–F8 corrigidos
- [x] v0.3: isolamento por processo com timeout efetivo; núcleo seguro para threads; detector escalado pela variância; recuperação de persistência; logs JSON; CLI `demo`/`doctor`

## Fase 1 — Estabilidade e confiabilidade
- [x] Reduzir alarmes falsos do Page-Hinkley para especialistas ruidosos (v0.3: pior caso 0,29/1000)
- [ ] Recuperar sensibilidade em cenários de recuperação e feedback ruidoso sem reintroduzir alarmes falsos (ex.: detector de melhora separado)
- [ ] Testes baseados em propriedades (*property-based*) para roteadores e para a cadeia de hash
- [ ] Testes de longa duração (10⁶ tarefas) para vazamento de memória e de threads
- [ ] Publicar a cobertura por módulo no README via CI

## Fase 2 — Evolução arquitetural
- [x] Executor de especialistas em subprocesso com interrupção real (v0.3, `IsolatedSpecialist`)
- [x] `Coordinator` seguro para concorrência (v0.3)
- [ ] Executor assíncrono (`asyncio`)
- [ ] Sandbox de sistema para especialistas isolados (usuário dedicado/contêiner)
- [ ] Decomposição de tarefas compostas em subtarefas
- [ ] Verificador integrado ao roteador adaptativo, combinando os pontos fortes da cascata (hipótese H11)

## Fase 3 — Integrações reais (exigem credenciais ou modelo local; autorização do proprietário)
- [ ] Validar os adaptadores OpenAI-compatível e Anthropic com provedores reais e com um modelo local
- [ ] Conjunto público de tarefas (subconjuntos de GSM8K/HumanEval) com avaliadores
- [ ] Comparação com RouteLLM e com uma cascata FrugalGPT nas mesmas tarefas

## Fase 4 — Desempenho e escalabilidade
- [ ] Gravação em lote na memória, preservando a cadeia de hash
- [ ] Benchmark com dezenas de especialistas e centenas de categorias
- [ ] Pool de processos isolados por especialista (hoje: 1 chamada por instância)

## Fase 5 — Maturidade de produção
- [ ] Métricas exportáveis (OpenTelemetry) e painel de operação
- [ ] Versionamento semântico com política de compatibilidade de snapshots e schema
- [ ] Publicação no PyPI (depende da licença)
- [ ] Reutilizar a arquitetura numa segunda aplicação distinta, como evidência de universalidade

## Decisões pendentes do proprietário
- [ ] Licença ([docs/LICENCA.md](docs/LICENCA.md))
- [ ] Descrição e tópicos do repositório no GitHub
- [ ] Privacidade do e-mail ([docs/PRIVACIDADE.md](docs/PRIVACIDADE.md))
