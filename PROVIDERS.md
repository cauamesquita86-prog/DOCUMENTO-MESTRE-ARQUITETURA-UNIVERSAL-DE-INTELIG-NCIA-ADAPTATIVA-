# Provedores de IA

**Idioma:** [English](docs/en/PROVIDERS.md) · Português (Brasil)

O MAESTRO usa **somente as APIs oficiais**, com **a sua chave de API** (BYOK). Assinaturas de chat (ChatGPT Plus,
Claude Pro, Gemini Advanced…) **não** dão acesso à API: crie uma chave de API no console do provedor.

| Provedor | Onde criar a chave | Protocolo usado | Descoberta de modelos |
|---|---|---|---|
| OpenAI | platform.openai.com → API keys | `POST /v1/chat/completions` | `GET /v1/models` |
| Anthropic | console.anthropic.com → API keys | `POST /v1/messages` (`x-api-key`, `anthropic-version`) | `GET /v1/models` (paginado) |
| Google Gemini | aistudio.google.com → Get API key | `POST /v1beta/models/{m}:generateContent` (`x-goog-api-key`) | `GET /v1beta/models` (só os que suportam `generateContent`) |
| DeepSeek | platform.deepseek.com | compatível com OpenAI em `api.deepseek.com` | `GET /models` |
| xAI | console.x.ai | compatível com OpenAI em `api.x.ai/v1` | `GET /v1/models` |
| Microsoft Azure OpenAI | Portal Azure → recurso → Chaves e Ponto de Extremidade, **ou** "Entrar com a Microsoft" | `POST {recurso}/openai/deployments/{implantação}/chat/completions` (`api-key` ou Entra ID) | implantações do recurso; descoberta completa via Azure Resource Manager |
| Microsoft Azure AI Foundry | idem | Azure AI Model Inference API `POST {recurso}/models/chat/completions` | via Azure Resource Manager ou nomes informados |

Azure: detalhes, permissões, OIDC e limitações em [docs/AZURE_INTEGRATION.md](docs/AZURE_INTEGRATION.md).

## Comportamento comum

* **Validação ao conectar:** a chave é testada listando modelos; o estado (`conectada`, `credencial recusada`,
  `falha de conexão`) e o detalhe aparecem na tela. **Trocar chave** só substitui a antiga se a nova funcionar.
* **Erros:** 401/403 → credencial recusada (sem retentativa); 429, 5xx e tempo esgotado → até 2 retentativas com espera
  de 1 s e 2 s, registradas em `attempts`. Falhas não geram custo calculado.
* **Tempo limite:** 90 s por chamada. **Resposta máxima:** 4 MB.
* **Segurança:** a chave só vai no cabeçalho da requisição; mensagens de erro passam por redação (inclusive quando o
  provedor repete a chave recebida — defeito encontrado e corrigido na validação real).
* **Endereço personalizado** (servidor local compatível, ex.: Ollama/vLLM): só com `--allow-custom-base-url`
  (desligado por padrão para evitar SSRF em instalações expostas na rede).

## Streaming e cancelamento

* Execuções iniciadas pela interface (ou por `POST /api/jobs`) usam **streaming SSE**: OpenAI/DeepSeek/xAI
  (`stream: true` + `stream_options.include_usage`), Anthropic (`stream: true`, eventos `content_block_delta`) e Gemini
  (`:streamGenerateContent?alt=sse`). O texto aparece à medida que chega.
* **Cancelar** fecha a conexão com o provedor e não envia as chamadas que ainda não começaram. Não há garantia de que o
  provedor parou de processar: a chamada interrompida fica com custo **desconhecido** (nunca zero).
* `POST /api/run` continua síncrono, sem streaming (compatibilidade da API).

## Não implementado

* Imagens, áudio, ferramentas/funções dos provedores: só texto.

## Estado da validação com provedores reais

| Provedor | Simulador local (protocolo) | Chamada real |
|---|---|---|
| OpenAI | aprovado (inclui streaming) | **tentada em 2026-11-28 (2×): a credencial cadastrada foi recusada (HTTP 401)** |
| Anthropic | aprovado (inclui streaming) | não executada (o ambiente de desenvolvimento não permite guardar chave para esse host) |
| Gemini | aprovado (inclui streaming) | **API real alcançada sem chave**: confirmou o formato de erro de chave inválida (HTTP 400 `API_KEY_INVALID`), o que corrigiu um defeito; nenhuma geração real |
| DeepSeek, xAI | aprovado (inclui streaming) | não executada (sem chave; hosts não liberados no ambiente) |

**2026-11-29:** a ação gratuita `verificar-chaves` do workflow "Nuvem — provedores reais" (GitHub Actions) informou que
**nenhuma credencial de provedor está cadastrada** no repositório (OpenAI, Anthropic, Gemini, DeepSeek, xAI, Azure OpenAI,
Azure AI Foundry). Nenhuma chamada paga foi feita.

Para validar você mesmo: `MAESTRO_LIVE_OPENAI_KEY=... MAESTRO_LIVE_GEMINI_KEY=... pytest tests/test_platform.py -k live`
ou pela interface, conectando as chaves e executando no modo **Paralelo**. Cada chamada é cobrada pelo provedor na sua conta.
