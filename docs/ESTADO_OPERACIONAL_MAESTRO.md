# Estado operacional do MAESTRO

Documento permanente para qualquer sessão (Claude, ChatGPT, pessoa) entender o projeto sem reconstruir contexto.
**Sem segredos.** Atualize a cada mudança de estado relevante (data no topo de cada seção alterada).

## 1. O que é

Plataforma de orquestração multimodelo (OpenAI, Anthropic, Gemini, DeepSeek, xAI, Microsoft Azure OpenAI e Azure AI Foundry) com chaves do próprio usuário (BYOK).
Python ≥ 3.10, servidor HTTP da biblioteca padrão + SQLite (WAL) + cofre Fernet. Versão: 0.9.0 (mudanças posteriores em
CHANGELOG "Não lançado"). Arquitetura: [comercial/ARQUITETURA_PRODUTO.md](comercial/ARQUITETURA_PRODUTO.md) ·
API: [PLATAFORMA.md](PLATAFORMA.md).

## 2. Onde roda (proprietário sem computador)

| Função | Serviço | Endereço | Estado |
|---|---|---|---|
| Código e rastreabilidade | GitHub (repositório público) | https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA- | ativo |
| Interface do MAESTRO | GitHub Codespaces (porta 8100 privada) | criado pelo proprietário em https://codespaces.new/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-?quickstart=1 ; endereço final `https://<codespace>-8100.app.github.dev/` | **aguardando o proprietário criar** (exige a conta dele) |
| Testes/demonstração na nuvem | GitHub Actions — `nuvem-testes.yml` | https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-/actions/workflows/nuvem-testes.yml | ver §5 |
| Provedores reais na nuvem | GitHub Actions — `nuvem-provedores.yml` + Secrets | https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-/actions/workflows/nuvem-provedores.yml | **sem chaves cadastradas** |
| CI | GitHub Actions — `ci.yml`, `codeql.yml` | https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-/actions | verde na main |
| Desenvolvimento | Claude Code na nuvem (claude.ai/code) | — | em uso |

Dados do Codespace: `/workspaces/.maestro-platform` (`platform.sqlite3`, `master.key`, `servidor.log`).
Não há banco gerenciado nem servidor público: decisão consciente (custo zero/baixo, sem exposição pública, sem SaaS).

## 3. Configurações não secretas

* Porta 8100; host permitido calculado de `CODESPACE_NAME`; `--secure-cookie` no Codespaces.
* `cloud/precos.json`: preços por 1M tokens (vazio até o proprietário preencher com valores dos provedores).
* Secrets esperados (nomes): `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `DEEPSEEK_API_KEY`, `XAI_API_KEY`,
  `AZURE_OPENAI_API_KEY`, `AZURE_FOUNDRY_API_KEY`. Variables (não secretas): `AZURE_OPENAI_ENDPOINT`, `AZURE_FOUNDRY_ENDPOINT`,
  `AZURE_CLIENT_ID`, `AZURE_TENANT_ID` (OIDC). Codespaces secret: `MAESTRO_AZURE_CLIENT_ID` (login Microsoft na interface).
* Teto de gasto nos workflows: até US$ 2 por disparo; benchmark exige simulação prévia e `confirmar=SIM`.

## 4. Integrações

| Integração | Estado | Evidência |
|---|---|---|
| Claude Code ↔ GitHub (branch, commit, testes, PR, merge, disparar workflows) | **comprovada** | PRs #12, #13 e o PR desta mudança; disparos registrados em §5 |
| Actions ↔ issue (comentário automático do resultado) | **comprovada** | issue #15, §5 |
| Actions ↔ provedores reais | **preparada, não comprovada** | falta secret de chave de API |
| MAESTRO ↔ Microsoft Azure (OpenAI/Foundry; login Entra ID, descoberta ARM, OIDC no Actions) | **implementada, aguardando credencial** | testes simulados em `tests/test_azure.py`; guia [AZURE_INTEGRATION.md](AZURE_INTEGRATION.md) |
| ChatGPT ↔ repositório | **não comprovada daqui** | depende do conector GitHub na conta ChatGPT do proprietário; alternativa: colar links/texto |
| ChatGPT ↔ API OpenAI dentro do MAESTRO | exige chave de API paga à parte (assinatura do ChatGPT não serve) | — |

## 5. Evidências de execução na nuvem

2026-11-29, commit `e637e9c` (main após PR #14), disparos feitos pelo Claude Code, resultado comentado automaticamente
na issue [#15](https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-/issues/15):

| Workflow | Entrada | Resultado | Execução |
|---|---|---|---|
| Nuvem — testes e demonstração | `rapido` | APROVADO — 71 passed, 5 skipped | https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-/actions/runs/46224002495 |
| Nuvem — testes e demonstração | `demonstracao` | APROVADO — 10 atos (SIMULADO) | https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-/actions/runs/46224007120 |
| Nuvem — provedores reais | `verificar-chaves` | APROVADO — 5 provedores "sem chave" (nenhum secret cadastrado) | https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-/actions/runs/46224005114 |

Comprovado: disparo remoto, execução na nuvem, relatório no Summary, comentário automático na issue.
**Não** comprovado: chamada real a provedor (sem secrets) e Codespaces (exige a conta do proprietário).

## 5b. MAVE — validação autônoma (2026-11-29)

| Projeto | Versão | Resultado | Evidência |
|---|---|---|---|
| MAESTRO (autovalidação, MAVE 1) | `31f2793` + alterações não commitadas (não indicadas na época) | 11 aprovados (estático/local/simulado), provedores reais AGUARDANDO AUTORIZAÇÃO, conferência ok | `benchmarks/results/MAVE_MAESTRO.md` |
| TRADW (Tradw-System/tradw, privado, leitura) | `764ccb1` | **MAVE 2.0:** estrutura, 2118 JSON, **0 erros reais de código** (regras conservadoras; o projeto não configura lint), segredos, .env, pip-audit, dependências do ambiente, **122 testes** e desempenho APROVADOS EM TESTE LOCAL; nenhuma correção aplicada; serviço web e integrações reais NÃO TESTADOS (não declarados); arquitetura: 613 módulos, 2375 dependências, 0 ciclos na carga, 511 módulos sem teste. *Correção do relatório anterior:* "95 apontamentos" estava errado (contagem truncada; real: 1369 de estilo pelos padrões do ruff) e a correção de 311 arquivos foi desproporcional — ver docs/MAVE.md | execução local; nada enviado ao TRADW |

## 6. Testes (última medição local, Linux)

`python -m pytest -q` → 907 aprovados, 6 ignorados, 0 falhas · `ruff check .` limpo · mutação 27/27 (rodada anterior).

## 7. Pendências e decisões

| Item | Tipo | Como fazer pelo celular |
|---|---|---|
| Criar o Codespace | proprietário | [OPERACAO_CELULAR.md](OPERACAO_CELULAR.md) §1 |
| Cadastrar ≥ 2 chaves de API em Secrets + preços em `cloud/precos.json` | credencial | §3 do mesmo guia |
| Rodar `verificar-chaves` → `validar` → `benchmark-simulacao` → `benchmark` | autorização de gasto | §3 |
| Azure: registrar aplicativo no Entra ID **ou** usar chave do recurso | credencial | [AZURE_INTEGRATION.md](AZURE_INTEGRATION.md) |
| MAVE com projetos privados pela interface: cadastrar `GIT_TOKEN` (leitura) por projeto | credencial | Validação → Credencial |
| MAVE provedores reais: orçamento do projeto ≥ US$ 0,01 + conexões reais | autorização | Validação → Novo projeto |
| Licença | decisão | [LICENCA.md](LICENCA.md) (recomendação: PolyForm Noncommercial + licença comercial) |
| Validação física Windows/macOS | terceiros | [VALIDACAO_WINDOWS_MACOS.md](VALIDACAO_WINDOWS_MACOS.md) |
| Avaliadores | terceiros | [PROGRAMA_AVALIADORES.md](PROGRAMA_AVALIADORES.md) |
| Roteamento com estatísticas por tipo de tarefa | técnico (pendente) | [BENCHMARK_MODOS.md](BENCHMARK_MODOS.md) |

## 8. Próxima ação recomendada

Proprietário: cadastrar 2 chaves em Secrets → disparar `verificar-chaves` → preencher preços → `validar`.
