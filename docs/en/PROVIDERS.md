# AI providers

**Language:** English · [Português (Brasil)](../../PROVIDERS.md)

MAESTRO uses **only the official APIs**, with **your own API key** (BYOK). Chat subscriptions (ChatGPT Plus, Claude
Pro, Gemini Advanced…) do **not** grant API access: create an API key in the provider's console.

| Provider | Where to create the key | Protocol used | Model discovery |
|---|---|---|---|
| OpenAI | platform.openai.com → API keys | `POST /v1/chat/completions` | `GET /v1/models` |
| Anthropic | console.anthropic.com → API keys | `POST /v1/messages` (`x-api-key`, `anthropic-version`) | `GET /v1/models` (paginated) |
| Google Gemini | aistudio.google.com → Get API key | `POST /v1beta/models/{m}:generateContent` (`x-goog-api-key`) | `GET /v1beta/models` (only those supporting `generateContent`) |
| DeepSeek | platform.deepseek.com | OpenAI-compatible at `api.deepseek.com` | `GET /models` |
| xAI | console.x.ai | OpenAI-compatible at `api.x.ai/v1` | `GET /v1/models` |
| Microsoft Azure OpenAI | Azure Portal → resource → Keys and Endpoint, **or** "Sign in with Microsoft" | `POST {resource}/openai/deployments/{deployment}/chat/completions` (`api-key` or Entra ID) | the resource's deployments; full discovery through Azure Resource Manager |
| Microsoft Azure AI Foundry | same | Azure AI Model Inference API `POST {resource}/models/chat/completions` | through Azure Resource Manager or names you provide |

Azure: details, permissions, OIDC and limitations (Portuguese) in [docs/AZURE_INTEGRATION.md](../AZURE_INTEGRATION.md).

## Common behavior

* **Validation when connecting:** the key is tested by listing models; the status (`connected`, `credential
  rejected`, `connection failure`) and its detail are shown on screen. **Replace key** only replaces the old one if the
  new one works.
* **Errors:** 401/403 → credential rejected (no retry); 429, 5xx and timeout → up to 2 retries waiting 1 s and 2 s,
  recorded in `attempts`. Failures produce no calculated cost.
* **Timeout:** 90 s per call. **Maximum response:** 4 MB.
* **Security:** the key only travels in the request header; error messages are redacted (including when the provider
  echoes back the key it received — a defect found and fixed during real validation).
* **Custom endpoint** (a compatible local server, e.g. Ollama/vLLM): only with `--allow-custom-base-url` (off by
  default to prevent SSRF in installations exposed to the network).

## Streaming and cancellation

* Runs started from the interface (or through `POST /api/jobs`) use **SSE streaming**: OpenAI/DeepSeek/xAI
  (`stream: true` + `stream_options.include_usage`), Anthropic (`stream: true`, `content_block_delta` events) and
  Gemini (`:streamGenerateContent?alt=sse`). The text appears as it arrives.
* **Cancel** closes the connection to the provider and does not send the calls that have not started yet. There is no
  guarantee that the provider stopped processing: the interrupted call has an **unknown** cost (never zero).
* `POST /api/run` remains synchronous, without streaming (API compatibility).

## Not implemented

* Images, audio, provider tools/functions: text only.

## Status of validation with real providers

| Provider | Local simulator (protocol) | Real call |
|---|---|---|
| OpenAI | passed (includes streaming) | **attempted on 2026-11-28 (2×): the registered credential was rejected (HTTP 401)** |
| Anthropic | passed (includes streaming) | not executed (the development environment did not allow storing a key for that host) |
| Gemini | passed (includes streaming) | **real API reached without a key**: it confirmed the invalid-key error format (HTTP 400 `API_KEY_INVALID`), which fixed a defect; no real generation |
| DeepSeek, xAI | passed (includes streaming) | not executed (no key; hosts not allowed in the environment) |

**2026-11-29:** the free `verificar-chaves` (key check) action of the "Nuvem — provedores reais" GitHub Actions workflow
reported that **no provider credential is configured** in the repository (OpenAI, Anthropic, Gemini, DeepSeek, xAI,
Azure OpenAI, Azure AI Foundry). No paid call was made.

To validate it yourself: `MAESTRO_LIVE_OPENAI_KEY=... MAESTRO_LIVE_GEMINI_KEY=... pytest tests/test_platform.py -k live`
or from the interface, connecting the keys and running in **Parallel** mode. Each call is charged by the provider to your account.
