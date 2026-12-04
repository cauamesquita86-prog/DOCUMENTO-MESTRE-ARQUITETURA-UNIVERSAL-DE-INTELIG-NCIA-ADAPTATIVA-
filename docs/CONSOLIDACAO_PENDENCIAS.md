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
| P-03 | P2 | CI | 9715f75: 2 jobs macos-15-intel aprovados; 8 macos-latest cancelados | execução real de macos-latest | 8 jobs `success` | Infraestrutura GitHub (em fila/execução em 2ca61d5) |
| P-04 | P2 | CI | 2ca61d5: 40 aprovados, 7 em fila/execução | término | todos concluídos | Aguardando |
| P-05 | P1 | Multi-AI | Só OpenAI tem segredo; Anthropic/Gemini/xAI/DeepSeek sem chave | chaves + autorização de gasto | evidência real por IA | **Proprietário** |
| P-06 | P1 | Descoberta | Plano de 6 passos apresentado | aprovação + fonte de dados | decisão registrada | **Proprietário** |
| P-07 | P3 | Licença | Nenhuma escolhida (regra: não escolher) | escolha | arquivo LICENSE | **Proprietário** |
| P-08 | P3 | Deploy | Proibido por regra | — | — | **Proprietário** |
| P-09 | P2 | Qualidade | Ver §3 | — | — | **Resolvida (reconfirmada)** |

Totais: 9 pendências; 2 resolvidas; 2 aguardando infraestrutura; 5 bloqueadas por decisão do proprietário.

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
