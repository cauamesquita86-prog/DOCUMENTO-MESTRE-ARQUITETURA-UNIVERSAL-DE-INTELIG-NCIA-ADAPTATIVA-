# Consolidação de pendências — PR #26 (`claude/ai-external-bridge`)

Data: 2026-12-04. HEAD verificado: `2ca61d5` (o "9715f75" citado no pedido é anterior; há 5 commits depois dele).

Limitação: os prompts anteriores a esta sessão só estão disponíveis na forma do resumo da conversa e dos commits;
nada aqui afirma exame de material que não esteja no repositório ou no histórico de commits.

## 1. Projetos

| Projeto | Commits | Classificação |
|---|---|---|
| MAESTRO núcleo + plataforma (PRs anteriores) | até `fd76889` | B |
| AI_EXTERNAL_BRIDGE (OpenAI) | `0c604e8`…`9715f75`, `9b9b126`, `fe5edc1` | B — falta só a chamada real autorizada |
| MACS (controle de autonomia) | `b25e035` | B — validado localmente; sem uso em produção |
| MULTI_AI_BRIDGE | `62d395e` | D para as IAs reais (sem chaves); B para o código com simulador |
| Demonstração gratuita (trials) | `2ca61d5` | B — CI desse commit ainda em execução |
| Motor de descoberta / USIASE / inteligência organizacional | — | C — só planejado; aguarda decisão do proprietário |
| Integração direta com o celular | — | inviável aqui (sem aparelho/adb; apps sem API local); substituída pelas APIs oficiais |

Nenhum projeto recebe A: nenhum tem validação real em produção.

## 2. Matriz de pendências

| ID | Prior. | Projeto | Estado comprovado | Falta | Critério de encerramento | Dono |
|---|---|---|---|---|---|---|
| P-01 | P1 | Bridge | Simulador A–E aprovado; mutação 18/18 | 1 chamada real | evidência com `chatcmpl-…` de api.openai.com | **Proprietário: autorização** |
| P-02 | P2 | Bridge | Preços reconferidos hoje na fonte oficial (gpt-4o-mini 0,15/0,60; gpt-4.1-mini 0,40/1,60 USD por 1M, Standard) | — | tabela = fonte | **Resolvida** |
| P-03 | P2 | CI | ver §7: em 2ca61d5 macOS arm64 passou em Testes 3.10, Scripts de partida e Instalação limpa; Testes 3.13 nunca obteve runner | execução de Testes (macos-latest, 3.13) | job `success` | Infraestrutura GitHub (capacidade arm64) |
| P-04 | P2 | CI | 2ca61d5: todos os workflows concluídos; nenhuma falha de código | — | — | **Resolvida** |
| P-10 | P2 | Bridge | gpt-4o-mini e gpt-4.1-mini "Deprecated"; substituto gpt-5-mini também "Deprecated"; a documentação recomenda GPT-6.1 Terra | migração após conferir parâmetros da API e uma chamada real | evidência real com o novo modelo | **Proprietário** (ver §8) |
| P-11 | P3 | CI | `CI` roda duas vezes por commit (push em `claude/**` + pull_request), dobrando a demanda de runners arm64 | decidir se o push em `claude/**` sai | decisão registrada | **Proprietário** |
| P-05 | P1 | Multi-AI | Só OpenAI tem segredo; Anthropic/Gemini/xAI/DeepSeek sem chave | chaves + autorização de gasto | evidência real por IA | **Proprietário** |
| P-06 | P1 | Descoberta | Plano de 6 passos apresentado | aprovação + fonte de dados | decisão registrada | **Proprietário** |
| P-07 | P3 | Licença | Nenhuma escolhida (regra: não escolher) | escolha | arquivo LICENSE | **Proprietário** |
| P-08 | P3 | Deploy | Proibido por regra | — | — | **Proprietário** |
| P-09 | P2 | Qualidade | Ver §3 | — | — | **Resolvida (reconfirmada)** |

Totais: 11 pendências; 3 resolvidas; 1 aguardando infraestrutura; 7 dependentes de decisão do proprietário.

## 3. Verificações reexecutadas nesta operação (2026-12-04, local, Linux, Python 3.13)

- `pytest`: 1110 aprovados, 9 pulados, 0 falhas.
- `ruff check .`: sem achados.
- `scripts/build_site.py --check`: `public/` sincronizado.
- `scripts/bridge_mutation_check.py`: 18/18 mutações mortas.
- `scripts/mutation_check.py`: 34/34 mutações mortas.
- Dependências de execução: nenhuma (`dependencies = []`, só biblioteca padrão) — superfície de cadeia de suprimentos nula.
- Cobertura de linhas: não medida nesta operação (ferramenta não incluída no projeto); não declarada.

## 4. Reconciliação

- "Último commit 9715f75" foi substituído pelo HEAD real `2ca61d5`.
- Autorização de chamada paga: nenhuma concedida de forma explícita até agora; a menção a "uma chamada, teto US$ 0,01"
  **não** é tratada como autorização. Silêncio não é aprovação.
- Prompts de "implementação" do motor de descoberta pediam auditoria + plano antes; o plano foi entregue e a execução
  depende de aprovação — não há contradição, só bloqueio.

## 5. Decisões que dependem do proprietário

1. Autorizar a chamada real única (P-01): `python -m maestro ai-bridge roundtrip-test --max-usd 0.01 --price-in 0.15 --price-out 0.60 --confirm-paid` (gpt-4o-mini; custo estimado ≈ US$ 0,00004; teto rígido US$ 0,01).
2. Fornecer chaves para outras IAs pelo formulário seguro do ambiente (nunca pelo chat) e autorizar gasto (P-05).
3. Aprovar os passos 1–6 do motor de descoberta e indicar a fonte de dados (P-06).
4. Licença e deploy (P-07, P-08).

## 6. Riscos residuais

- macOS arm64 (`macos-latest`) sem execução concluída: compatibilidade não comprovada.
- Nenhuma IA real validada ponta a ponta: "RESPOSTA AUTÊNTICA" e "ROUNDTRIP VALIDADO" seguem não atingidos.
- Modelos gpt-4o-mini e gpt-4.1-mini estão "Deprecated" na documentação oficial (sem data de desligamento publicada).

## 7. CI macOS em 2ca61d5 (resultado individual)

Workflows `CI` (push, run 47428621767), `CI` (pull_request, run 47428633708), `macOS Intel` (run 47428633698).

| Job | push | pull_request |
|---|---|---|
| Testes (macos-latest, Python 3.10) | aprovado | cancelado (sem runner) |
| Testes (macos-latest, Python 3.13) | cancelado (sem runner) | cancelado (sem runner) |
| Scripts de partida (macos-latest) | aprovado | cancelado (sem runner) |
| Instalação limpa (macos-latest) | cancelado (sem runner) | aprovado |
| Testes (macos-15-intel, Python 3.10) | — | aprovado |
| Testes (macos-15-intel, Python 3.13) | — | aprovado |

Motivo dos cancelamentos, nas anotações do GitHub: "The job was not acquired by Runner of type hosted even after
multiple attempts" / "Due to capacity constraints, jobs targeting macOS arm64 runners may experience longer queue times".
Nenhum job falhou por código. Compatibilidade arm64 comprovada para Python 3.10, scripts e instalação; **Python 3.13 em
arm64 segue sem comprovação**.

## 8. Plano de migração de modelo (não executado)

Fonte oficial consultada em 2026-12-04: gpt-5-mini US$ 0,25 / 2,00 por 1M (Standard), "Deprecated", suporta
`/v1/chat/completions`, é modelo de raciocínio; a página não informa `max_tokens`/`temperature`. gpt-4.1-nano: "Shut down"
(já recusado pelo código). Passos propostos, sem interromper o padrão atual:
1. Conferir na referência da API os parâmetros aceitos pelo modelo escolhido (o código envia `max_tokens`).
2. Acrescentar o modelo a `PRICES`/`MODEL_STATUS` com teste de associação modelo/preço.
3. Validar no simulador; depois uma chamada real autorizada.
4. Só então trocar o padrão `gpt-4o-mini`. Enquanto isso, o bloqueio financeiro e o piso de preço continuam valendo.
