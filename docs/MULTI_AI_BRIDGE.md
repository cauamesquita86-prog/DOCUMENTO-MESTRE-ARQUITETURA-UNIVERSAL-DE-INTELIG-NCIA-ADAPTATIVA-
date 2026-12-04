# MULTI_AI_BRIDGE — central de integração e testes entre IAs

> **Estado:** implementado e testado **só com o simulador local**. Nenhuma IA real foi chamada: não há chaves de
> Anthropic, Google, xAI ou DeepSeek neste ambiente, e a chamada paga à OpenAI aguarda autorização.

Código: `src/maestro/bridge/multi.py` e `multi_cli.py`. Reaproveita o cliente existente
(`platform/providers.py`) e as regras do [AI_EXTERNAL_BRIDGE](AI_EXTERNAL_BRIDGE.md).

## Diagnóstico do ambiente (2026-12-04)

| Item | Situação |
|---|---|
| Onde o Claude roda | sessão do Claude Code num contêiner na nuvem, com o repositório clonado |
| Acesso ao celular Android | **nenhum**: nenhum computador ou aparelho está ligado à sessão; não há `adb` |
| Rede | saída HTTPS por proxy com lista de hosts; credenciais podem ser injetadas pelo proxy |
| Credenciais presentes | apenas um segredo de rede para `api.openai.com` (uso não autorizado ainda) |
| Coordenador | o MAESTRO (este código), acionado pelo Claude Code. O Claude também participa pela API da Anthropic. |

| IA | API oficial | Cliente no projeto | Aplicativo Android |
|---|---|---|---|
| Claude (Anthropic) | `api.anthropic.com` | sim (família anthropic) | sem API local |
| ChatGPT (OpenAI) | `api.openai.com/v1` | sim | sem API local |
| Gemini (Google) | `generativelanguage.googleapis.com` | sim (família gemini) | sem API local |
| Grok (xAI) | `api.x.ai/v1` (compatível com OpenAI) | sim | sem API local |
| DeepSeek | `api.deepseek.com` (compatível com OpenAI) | sim | sem API local |

Ter o aplicativo instalado não dá acesso programático: nenhum deles oferece API local, intents de conversa ou
automação oficial, e deep links só abrem o app. Automatizar a tela (ADB, acessibilidade) seria frágil e contrário aos
termos de uso, por isso não foi feito. O canal confiável e automatizável é a **API oficial de cada IA**. As conversas
pela API não aparecem nos aplicativos, e cada API é cobrada à parte das assinaturas.

## Arquitetura

```text
Claude Code ─▶ MAESTRO (coordenador) ─▶ MULTI_AI_BRIDGE (registro + testes + evidência)
                                              │  cliente único: platform/providers.py
                    ┌──────────┬──────────┬───┴──────┬──────────┐
                 Claude     ChatGPT     Gemini      Grok     DeepSeek / novas
```

**Nova IA:** `multi.register(AI(...))`. Se a API for compatível com a da OpenAI, basta um `ProviderSpec` com família
`openai`; nada mais muda (há um teste que prova isso).

## Testes (`multi-ai test`)

| Teste | O que prova |
|---|---|
| A — Conectividade | listagem de modelos (sem tokens), com latência |
| B/C — Comunicação e execução | desafio novo: a IA precisa calcular a resposta; exige resposta autêntica |
| D — Estabilidade | `--stability` interações seguidas por IA |
| E — Cadeia entre IAs | o resultado de uma IA é a entrada da próxima (transferência de contexto entre IAs) |

"Autêntica" significa, por provedor:
- **Anthropic**: `msg_…` mais o cabeçalho `request-id`;
- **OpenAI**: `chatcmpl-…` mais `x-request-id`;
- **Gemini, xAI e DeepSeek**: id de resposta presente;
- **todos**: modelo servido compatível com o pedido e host oficial.

A saída compara as IAs por: conectada, roundtrip, confiabilidade e latência mediana.

## Comandos

```bash
python -m maestro multi-ai discover                      # sem rede: o que existe e o que falta
python -m maestro multi-ai test --simulate               # todas as IAs no simulador (SIMULADO)
python -m maestro multi-ai test --ai claude --ai grok --max-usd 0.02 \
    --price claude=<in>/<out> --price grok=<in>/<out> --confirm-paid   # REAL e PAGO — exige autorização
python -m maestro multi-ai report                        # execuções gravadas (~/.maestro/bridge/multi)
```

Chaves só no ambiente: `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` (ou `MAESTRO_BRIDGE_OPENAI_KEY`), `GEMINI_API_KEY`
(ou `GOOGLE_API_KEY`), `XAI_API_KEY`, `DEEPSEEK_API_KEY`. Modelos: `MAESTRO_MULTI_<IA>_MODEL`. Os padrões
(`claude-haiku-4-5`, `gpt-6.1-terra`, `gemini-2.5-flash`, `grok-3-mini`, `deepseek-chat`) são sugestões: confira o
catálogo atual de cada provedor. Os preços não vêm embutidos: você informa o valor oficial com `--price`.

## Segurança

- **Antes de enviar:**
  - o teto da execução inteira (todas as IAs, tentativas e folga) precisa caber em `--max-usd` (máx. US$ 1);
  - `--confirm-paid` é obrigatório;
  - endpoint não oficial nunca fica pronto;
  - simulado e real não se misturam na mesma execução.
- **Chaves:** nunca aparecem em saída nem em evidência; erros passam por máscara.

## Pendente para validação real
1. Chaves de cada IA no ambiente (configurações do ambiente; nunca no chat).
2. Preços oficiais conferidos e autorização para a execução paga.
