# AI_EXTERNAL_BRIDGE — ponte verificável com a API oficial da OpenAI

> **Estado:** implementado e testado só com o **simulador local**.
> **Comunicação real com a OpenAI: NÃO EXECUTADA / PENDENTE.** Nenhuma chamada paga foi feita, e nenhuma credencial
> real foi usada no desenvolvimento.

## O que é

Este módulo é um canal mínimo e auditável entre o MAESTRO e `https://api.openai.com/v1`. Ele prova, com evidência
gravada, que uma resposta veio de fato da OpenAI e respondeu a um desafio criado **nesta** execução.

Ele **não** se liga ao aplicativo ChatGPT do celular, que não oferece interface local. Usa a API oficial, que é
cobrada por uso na conta de API do responsável e é separada da assinatura do ChatGPT.

O módulo reaproveita o cliente existente em `src/maestro/platform/providers.py`; não existe um segundo cliente HTTP.
A única extensão retrocompatível desse cliente é que `Reply` ganhou dois campos opcionais:

- `response_id`, o `id` da resposta (ex.: `chatcmpl-...`);
- `request_id`, o cabeçalho `x-request-id`.

## Os quatro estados

| Estado | Critério | Custo |
|---|---|---|
| CONFIGURADO | Todas as condições abaixo:<br>• há chave no ambiente;<br>• o endpoint é exatamente `https://api.openai.com/v1` (TLS);<br>• os limites são válidos. | nenhum (sem rede) |
| CONECTADO | `GET /models` respondeu 200 (`connect-test --network`), ou houve uma resposta de chat | sem tokens |
| RESPOSTA AUTÊNTICA | Todas as condições abaixo:<br>• host oficial;<br>• `id` no formato `chatcmpl-…`;<br>• `x-request-id` presente;<br>• modelo servido compatível com o pedido. | 1 chamada |
| ROUNDTRIP VALIDADO | O texto contém `BRIDGE-<nonce>-<a+b>` (ver abaixo). | (mesma chamada) |

O desafio usa um nonce aleatório de 64 bits e dois números aleatórios `a` e `b`, novos a cada execução. O prompt
não traz a resposta pronta: o modelo precisa calcular a soma `a+b`. Não se aceita uma resposta antiga, de cache ou
de eco.

Execuções contra o simulador recebem `simulated: true` e o rótulo **"SIMULADO — não é comunicação real"**, e o
relatório nunca as conta como reais. Um endpoint não oficial, mesmo que use https, nunca chega a CONFIGURADO em modo
real.

## Comandos

```bash
python -m maestro ai-bridge status                       # sem rede
python -m maestro ai-bridge connect-test                 # sem rede (só configuração)
python -m maestro ai-bridge connect-test --network       # GET /models — gratuito, nenhum token
python -m maestro ai-bridge roundtrip-test --simulate    # simulador local, SIMULADO
python -m maestro ai-bridge roundtrip-test --max-usd 0.01 --confirm-paid   # REAL e PAGO — exige autorização
python -m maestro ai-bridge report                       # resume evidências (sem rede)
```

Todos os comandos aceitam `--json`. Os atalhos em `.claude/commands/ai-bridge-*.md` apenas chamam esses comandos e
não repetem a lógica.

## Segurança financeira

O teto monetário é obrigatório num teste real. Sem `--max-usd`, ou com um valor acima de US$ 1,00, o comando recusa
antes de enviar qualquer coisa. Antes de enviar, ele calcula o **custo máximo** com folga: entrada superestimada,
saída no teto de `max_tokens` e todas as tentativas somadas. Se esse custo passar do teto, o comando recusa.

Há também uma confirmação explícita: sem `--confirm-paid`, nada sai.

Limites rígidos:

- `max_tokens` ≤ 64;
- timeout ≤ 30 s;
- no máximo 2 novas tentativas, e só em erro transitório (429, timeout, 5xx), com espera exponencial;
- 401/403 e 4xx não são repetidos.

Proteção contra duplicidade:

- uma trava (`O_EXCL`) impede duas execuções simultâneas;
- um intervalo mínimo de 60 s separa dois roundtrips pagos.

A trava conta mesmo quando a chamada falha, porque a requisição pode ter sido cobrada.

Preços: o código traz uma tabela conservadora com `gpt-4o-mini`, `gpt-4.1-mini` e `gpt-4.1-nano`, em USD por 1M
tokens. Confira a página oficial de preços antes de um teste real. Para um modelo fora da tabela é obrigatório
informar `--price-in` e `--price-out`.

Redação: a chave nunca aparece em saídas, erros ou evidências, e cada evidência é gravada com permissão `0600`.

## Credencial e evidências

- A chave fica no ambiente, em `MAESTRO_BRIDGE_OPENAI_KEY` (ou em `OPENAI_API_KEY`). Nunca no chat, no código, no Git
  ou na linha de comando.
- As evidências ficam em `~/.maestro/bridge/runs/*.json`, **fora do repositório** (pode-se mudar o local com
  `MAESTRO_BRIDGE_HOME`). Elas incluem:
  - nonce, `response_id` e `request_id`;
  - modelo servido e tokens;
  - custo estimado, latência e o trecho da resposta, redigido.

## Testes

Os testes estão em `tests/test_ai_bridge.py`:

1. **Unidade:** configuração, TLS e host oficial, desafio, custo, recusas, novas tentativas, trava, redação e
   compatibilidade de `Reply`. Uma fixture faz falhar qualquer tentativa de rede.
2. **Integração SIMULADA:** usa o simulador em 127.0.0.1, inclusive uma variante que erra a soma, para provar que o
   desafio reprova. Esta camada **não** prova comunicação real.
3. **Real (PENDENTE):** `test_live_roundtrip_official_openai` é pulado, a não ser que existam
   `MAESTRO_BRIDGE_LIVE=1`, `MAESTRO_BRIDGE_LIVE_KEY` e `MAESTRO_BRIDGE_LIVE_MAX_USD`. A CI não define essas variáveis.

## Pendente para a validação real

A validação real depende de quatro passos do responsável:

1. Autorizar explicitamente uma chamada paga e definir o teto (sugestão: US$ 0,01).
2. Fornecer a chave pelo armazenamento seguro de credenciais do ambiente, nunca pelo chat.
3. Rodar `connect-test --network` e depois `roundtrip-test --max-usd 0.01 --confirm-paid`.
4. Conferir no painel da OpenAI (Usage/Logs) se o `request_id` gravado na evidência coincide.
