# Provedores de IA

O MAESTRO usa **somente as APIs oficiais**, com **a sua chave de API** (BYOK). Assinaturas de chat (ChatGPT Plus,
Claude Pro, Gemini Advanced…) **não** dão acesso à API: crie uma chave de API no console do provedor.

| Provedor | Onde criar a chave | Protocolo usado | Descoberta de modelos |
|---|---|---|---|
| OpenAI | platform.openai.com → API keys | `POST /v1/chat/completions` | `GET /v1/models` |
| Anthropic | console.anthropic.com → API keys | `POST /v1/messages` (`x-api-key`, `anthropic-version`) | `GET /v1/models` (paginado) |
| Google Gemini | aistudio.google.com → Get API key | `POST /v1beta/models/{m}:generateContent` (`x-goog-api-key`) | `GET /v1beta/models` (só os que suportam `generateContent`) |
| DeepSeek | platform.deepseek.com | compatível com OpenAI em `api.deepseek.com` | `GET /models` |
| xAI | console.x.ai | compatível com OpenAI em `api.x.ai/v1` | `GET /v1/models` |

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

## Não implementado

* **Streaming** (respostas chegam inteiras) e **cancelamento** de chamada em andamento.
* Imagens, áudio, ferramentas/funções dos provedores: só texto.

## Estado da validação com provedores reais

| Provedor | Simulador local (protocolo) | Chamada real |
|---|---|---|
| OpenAI | aprovado | **tentada em 2026-11-28: a credencial cadastrada foi recusada (HTTP 401)** |
| Anthropic | aprovado | não executada (o ambiente de desenvolvimento não permite guardar chave para esse host) |
| Gemini, DeepSeek, xAI | aprovado | não executada (sem chave) |

Para validar você mesmo: `MAESTRO_LIVE_OPENAI_KEY=... MAESTRO_LIVE_GEMINI_KEY=... pytest tests/test_platform.py -k live`
ou pela interface, conectando as chaves e executando no modo **Paralelo**. Cada chamada é cobrada pelo provedor na sua conta.
