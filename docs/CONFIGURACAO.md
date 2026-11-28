# Configuração

O núcleo **não precisa de nenhuma configuração** para rodar os exemplos, os testes e o benchmark.

Variáveis de ambiente só são necessárias para usar adaptadores de modelos de linguagem ou para fixar o banco de memória:

| Variável | Uso | Obrigatória |
|---|---|---|
| `MAESTRO_ENV` | `development` (padrão), `staging` ou `production` | não |
| `MAESTRO_DB_PATH` | caminho do SQLite da memória | sim, fora de `development` |
| `OPENAI_API_KEY` | `OpenAICompatibleBackend` com a API da OpenAI | só se usar |
| `ANTHROPIC_API_KEY` | `AnthropicBackend` | só se usar |

## Passo a passo

1. `cp .env.example .env` (no Windows: `copy .env.example .env`).
2. Preencha **apenas localmente**. O `.env` é ignorado pelo Git, e há um teste que garante isso.
3. Carregue as variáveis no seu shell ou na aplicação. O Maestro **não** lê o `.env` sozinho, de propósito, para não depender de uma biblioteca externa. Exemplos:
   * Linux/macOS: `set -a; source .env; set +a`
   * PowerShell: `Get-Content .env | ForEach-Object { if ($_ -match '^(\w+)=(.*)$') { [Environment]::SetEnvironmentVariable($matches[1], $matches[2]) } }`
4. Valide antes de usar:
   ```python
   from maestro.config import load_config
   print(load_config().describe())   # mostra apenas SE cada segredo existe, nunca o valor
   ```

## Modelo local, sem chave

Servidores compatíveis com OpenAI (llama.cpp server, vLLM, Ollama em modo compatível, LM Studio) funcionam com `api_key_env=None`. Veja [API.md](API.md).

## Segurança

* Nunca escreva chaves no código, em issues ou em logs. O núcleo mascara padrões conhecidos de chave nas mensagens de erro ([redact.py](../src/maestro/redact.py)), mas isso é uma rede de segurança, não um substituto.
* Se uma chave for commitada por engano, **remover o arquivo não basta**: revogue a chave no provedor. Veja [SECURITY.md](../SECURITY.md).
