# Provedores reais — validação com orçamento ZERO (2026-12-05)

## Regra aplicada

Nenhuma chamada que gere tokens (chat/completions) foi feita: exige credencial do provedor, e **nenhuma credencial de
provedor do projeto existe neste ambiente** (verificado só pela PRESENÇA de nomes de variáveis, sem ler valores; as
variáveis existentes pertencem à infraestrutura desta sessão e não foram usadas). Também não foi possível confirmar
gratuidade nas fontes oficiais: as páginas de preço/limites de Google, Anthropic, DeepSeek, xAI e Azure não
resolveram (DNS bloqueado neste ambiente); a página lida da OpenAI era a de planos do ChatGPT, não da API.
Sem gratuidade confirmada e sem credencial → **nenhuma chamada funcional** (regra 7.2).

O que FOI executado, sem custo possível: chamada **não autenticada / com chave sabidamente inválida** a
`GET /models` (listar modelos), que não usa conta, não gera tokens e não pode ser faturada. Valida o caminho de rede
real e o **contrato de erro de autenticação** contra o que o adapter espera.

## Resultados (2026-12-05, deste ambiente)

| provedor | sem chave (curl) | via adapter com chave inválida | interpretação |
|---|---|---|---|
| Anthropic | 401 `authentication_error`, 0,07 s | `AuthError` (HTTP 401), 0,05 s | contrato de erro de autenticação conferido na API real |
| Google Gemini | 403 `PERMISSION_DENIED` | `AuthError` (HTTP 400 `API_KEY_INVALID`), 0,17 s | idem; o adapter trata 400 de chave inválida como autenticação (correto) |
| OpenAI | 401 (o proxy deste ambiente altera o cabeçalho de autenticação deste host: não é um teste limpo) | `AuthError` (HTTP 401), 0,23 s; **chave ecoada pelo provedor foi redigida como `***`** | redação de segredo validada contra resposta real |
| DeepSeek | bloqueado pela política de rede do ambiente | `ProviderError: falha de rede … 403` (proxy) | não alcançável aqui; falha de rede tratada corretamente |
| xAI | idem | idem | idem |
| Azure OpenAI / Foundry | não testado (endpoint é por recurso do cliente) | – | – |

## Tabela pedida

| Provedor | Adapter | Acesso gratuito confirmado | Teste real executado | Resultado | Limitação |
|---|---|---|---|---|---|
| Anthropic | anthropic (messages) | não verificado (página inacessível) | conexão + erro de autenticação | contrato de erro OK | sem credencial: teste funcional bloqueado |
| Gemini | gemini (generateContent) | não verificado | conexão + erro de autenticação | contrato de erro OK | idem; camada gratuita depende da conta (não verificável) |
| OpenAI | openai (chat completions) | não verificado | conexão + erro de autenticação | contrato de erro OK; redação OK | idem; proxy altera cabeçalho |
| DeepSeek | openai | não verificado | não (rede bloqueada) | – | rede do ambiente |
| xAI | openai | não verificado | não (rede bloqueada) | – | rede do ambiente |
| Azure | azure_openai / azure_foundry | não | não | – | endpoint e credencial do cliente |

Separação: **contrato por documentação** — matriz de contratos; **adapter por simulação** — todos (servidor
simulado local, `test_openai_wire_contract.py`, `test_platform*`, `test_azure.py`); **conexão real** — Anthropic,
Gemini, OpenAI (erro de autenticação); **teste funcional real** — nenhum; **carga** — não executada (proibido);
**bloqueado por credencial** — todos; **bloqueado por custo** — nenhum testado (gratuidade não comprovada).

## Como configurar localmente com segurança (sem colar segredo em chat)

* Plataforma: o operador cadastra a chave pela interface/CLI da plataforma; ela é cifrada no cofre
  (`platform/vault.py`) e nunca volta em respostas.
* AI bridge: variáveis de ambiente (`/ai-bridge-status` mostra só se estão definidas). Chamada real exige teto
  (`--max-usd`), preços conferidos e `--confirm-paid`.
* Para um teste gratuito real: usar uma conta SEM faturamento habilitado (ex.: camada gratuita sem cartão, se o
  provedor oferecer na data) e `retries=0`; registrar a data e a página oficial consultada.

## Controles de custo validados nesta fase (sem rede)

repetição automática só para 429 e 503; **timeout, 502 e 504 nunca são repetidos** (plataforma e bridge) — o
provedor pode ter processado; estado do custo por chamada (`confirmed | estimated | possibly_billed |
not_executed`); custo talvez cobrado registra a estimativa, nunca zero.
