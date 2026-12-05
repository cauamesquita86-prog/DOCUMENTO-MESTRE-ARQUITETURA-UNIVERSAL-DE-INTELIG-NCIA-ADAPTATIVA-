# Matriz de contratos dos provedores — atualizada na fase de maturidade (2026-12-05)

Fonte desta matriz: o CÓDIGO (`src/maestro/platform/providers.py`, `orchestrator.py`) e os testes com servidores
simulados. Nenhuma chamada real ou paga foi feita nesta auditoria. "Fonte oficial" é o link registrado no próprio
`ProviderSpec`; **não foi reconferido na web nesta data** (verificação = "não reverificado em 2026-12-05").

Estados: **SIM** = testado com simulador/stub local; **REAL** = executado contra a API real (com data); **DOC** = só
documentação; **DESC** = desconhecido.

| provedor | família (interface) | operações | entrada | saída usada | autenticação | fonte oficial (ProviderSpec) | estado |
|---|---|---|---|---|---|---|---|
| OpenAI | openai (chat completions) | listar modelos, chat, chat em fluxo (SSE) | `messages`, `max_tokens`/`max_completion_tokens` | `choices[0].message.content`, `usage.prompt_tokens/completion_tokens`, `id`, `x-request-id` | Bearer | platform.openai.com/docs/api-reference | SIM (`test_openai_wire_contract.py`, simulador) |
| Anthropic | anthropic (messages) | listar, chat, fluxo | `system`, `messages`, `max_tokens` | `content[].text`, `usage.input_tokens/output_tokens` | `x-api-key` + `anthropic-version` | docs.anthropic.com/en/api | SIM |
| Google Gemini | gemini (generateContent) | listar, chat, fluxo | `contents`, `generationConfig` | `candidates[].content.parts[].text`, `usageMetadata` | cabeçalho `x-goog-api-key` | ai.google.dev/api | SIM; o código registra "HTTP 400 API_KEY_INVALID verificado na API real em 2026-11-28" (afirmação de commit anterior, não reverificada aqui) |
| DeepSeek | openai | idem OpenAI | idem | idem | Bearer | api-docs.deepseek.com | SIM (mesmo contrato OpenAI) |
| xAI | openai | idem OpenAI | idem | idem | Bearer | docs.x.ai | SIM (mesmo contrato OpenAI) |
| Azure OpenAI | azure_openai | listar implantações, chat, fluxo | idem OpenAI + `api-version`; repete 1x com `max_completion_tokens` se o 400 pedir | idem OpenAI | `api-key` ou `Bearer` (Entra ID, prefixo `entra:`) | learn.microsoft.com/azure/ai-services/openai/reference | SIM (`test_azure.py`, servidor stub) |
| Azure AI Foundry | azure_foundry | listar, chat, fluxo | idem | idem | `api-key` | (ProviderSpec) | SIM |

## Comportamento transversal (igual para todos — verificado no código e em testes)

| aspecto | comportamento | teste |
|---|---|---|
| timeout por tentativa | `CALL_TIMEOUT` = 90 s (fluxo: parada > timeout = `ProviderTimeout`) | `test_platform.py` (retry após timeout) |
| retries | **alterado**: até `RETRIES` = 2 extras só para 429 e HTTP 503 (recusa explícita). Timeout, 502 e 504 NÃO são repetidos (podem ter sido processados e cobrados); opt-in `MAESTRO_RETRY_AFTER_TIMEOUT=1`. Bridge: idem, sem opt-in | `test_timeout_is_not_retried_by_default_and_cost_is_never_zero`, `test_gateway_timeout_502_504_not_retried_503_and_429_are`, `test_retry_only_on_transient` |
| 401/403 (e 400 API_KEY_INVALID) | `AuthError`, sem retry | testes de plataforma |
| 3xx | NUNCA seguido (`netsafe.NoRedirect`: evita reenviar credencial a outro host) | testes de rede |
| resposta malformada (sem `choices`, JSON inválido) | exceção não prevista → chamada registrada como "erro interno", custo DESCONHECIDO (N-22) | `test_platform*` |
| **usage inválido** (negativo, NaN, inf, texto, bool, > 10^8) | **corrigido nesta auditoria**: tokens viram `None`, custo registrado = estimativa conservadora, `cost_known=0` | `tests/test_usage_integrity.py` |
| **usage ausente** | **corrigido nesta auditoria**: antes custo 0; agora estimativa, `cost_known=0` | idem |
| estado do custo | **novo** (schema 12): `calls.cost_state` ∈ confirmed / estimated / possibly_billed / not_executed; talvez cobrado grava a estimativa (antes: 0) | idem |
| idempotência | **não há** chave de idempotência nas APIs de chat; uma tentativa que expirou PODE ter sido cobrada: o retry é marcado "custo parcial/desconhecido", nunca "zero" | `test_successful_retry_after_timeout_is_not_reported_as_fully_known_cost` |
| segredo em erro | corpo de erro é redigido (`redact` + `_ECHOED_KEY`) antes de virar mensagem | `test_redact.py` |

## Riscos residuais

* Retry após timeout pode DUPLICAR a cobrança no provedor (limitação das APIs de chat; mitigado só na contabilidade).
* Mudança de formato do provedor é detectada apenas como erro (sem versão de contrato negociada).
* Nenhum contrato foi reexecutado contra a API real nesta data (sem credenciais e sem autorização de gasto).

## Verificação real sem custo (2026-12-05)

Erro de autenticação conferido contra a API real (chave inválida, `GET /models`): Anthropic 401, Gemini 400
`API_KEY_INVALID`, OpenAI 401 — todos mapeados para `AuthError`; DeepSeek/xAI inalcançáveis neste ambiente.
Detalhes: `RELATORIO_PROVEDORES_REAIS.md`. Fontes oficiais de preço não puderam ser consultadas (DNS bloqueado).
