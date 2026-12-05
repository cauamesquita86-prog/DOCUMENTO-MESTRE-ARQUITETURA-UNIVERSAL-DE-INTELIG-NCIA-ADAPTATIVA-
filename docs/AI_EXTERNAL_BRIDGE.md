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
python -m maestro ai-bridge roundtrip-test --max-usd 0.01 --price-in <USD/1M> --price-out <USD/1M> --confirm-paid
#   ↑ REAL e PAGO — exige autorização; os preços vêm da página oficial, conferidos por você
python -m maestro ai-bridge report                       # resume evidências (sem rede)
python -m maestro ai-bridge reconnect                    # restabelece a conexão (GET /models, gratuito, até 5 tentativas)
python -m maestro ai-bridge diagnostics [--network]      # diagnóstico completo; nunca mostra a chave
python -m maestro ai-bridge connect-test --battery --simulate        # bateria A–E contra o simulador (SIMULADO)
python -m maestro ai-bridge connect-test --battery --max-usd 0.01 --price-in <USD/1M> --price-out <USD/1M> --confirm-paid
#   ↑ bateria A–E REAL e PAGA (7 chamadas com --stability 3) — exige autorização
```

Todos os comandos aceitam `--json`. Os atalhos em `.claude/commands/ai-bridge-*.md` apenas chamam esses comandos e
não repetem a lógica.

## Bateria A–E (um único comando)

`connect-test --battery` executa, em sequência e sem intervenção, a bateria abaixo. Ela grava a evidência em
`~/.maestro/bridge/batteries/` e termina com **OPERACIONAL** só se os cinco testes passarem.

| Teste | O que prova | Chamadas |
|---|---|---|
| A — Conectividade | `GET /models` 3 vezes: alcance, latência, interrupções. Se falhar, B–E ficam "não executado". | 0 tokens |
| B — Comunicação | uma pergunta com desafio novo; resposta autêntica e íntegra | 1 |
| C — Execução | a mesma resposta precisa trazer a soma correta (a IA processou, não ecoou) | (a mesma) |
| D — Estabilidade | `--stability` interações seguidas; na metade a sessão é descartada e reaberta (reconexão) | 1–10 |
| E — Integração | a resposta da IA externa vira entrada do desafio seguinte (transferência de contexto) | 2 |

Uma etapa só passa com resposta autêntica (mesmos critérios de RESPOSTA AUTÊNTICA) que resolve o desafio daquela
etapa. Enviar sem receber resposta válida nunca conta. A confiabilidade é a fração de etapas B–E aprovadas.

No modo real o custo máximo da bateria inteira (todas as chamadas, com tentativas e folga) é calculado antes de
qualquer envio. Ele precisa caber em `--max-usd`, e `--confirm-paid` é obrigatório. Uma única trava e um cooldown de
60 s cobrem a bateria toda. A autocorreção se limita a repetir falhas transitórias (429, timeout, 5xx) e reabrir a
sessão; nenhuma configuração é alterada.

## Celular: por que a ponte usa a API e não o aplicativo

Situação do aplicativo ChatGPT no Android segundo a documentação pública da OpenAI. Não foi possível inspecionar o aparelho daqui: nenhum celular está conectado a esta sessão.

| Mecanismo | Situação |
|---|---|
| API oficial (`api.openai.com`) | **disponível** — é o canal da ponte |
| SDK | desnecessário; o cliente HTTP existente fala a API |
| API local / intents de conversa do app | **inexistentes** |
| Deep links | só abrem o app; não enviam pergunta nem devolvem resposta |
| ADB / serviço de acessibilidade | tecnicamente possível com depuração USB autorizada, mas automatizar a tela é frágil e contrário aos termos de uso do serviço. **Não implementado.** |

A sessão do Claude roda na nuvem e não tem acesso ao celular. A alternativa viável e automatizável é a mesma IA
pela API oficial: depois de configurar a chave uma vez, um único comando faz tudo. O histórico do app no celular e a
API são contas separadas.

## Segurança financeira

O teto monetário é obrigatório num teste real. Sem `--max-usd`, ou com um valor acima de US$ 1,00, o comando recusa
antes de enviar qualquer coisa. Antes de enviar, ele calcula o **custo máximo** com folga: entrada superestimada,
saída no teto de `max_tokens` e todas as tentativas somadas. Se esse custo passar do teto, o comando recusa.

Há também uma confirmação explícita: sem `--confirm-paid`, nada sai.

A ordem das recusas é esta, e todas acontecem antes de qualquer envio: configuração → `--max-usd` → preços →
custo máximo acima do teto → `--confirm-paid`.

Limites rígidos:

- `max_tokens` ≤ 64;
- timeout ≤ 30 s;
- no máximo 2 novas tentativas, e só em erro transitório (429, timeout, 5xx), com espera exponencial;
- 401/403 e 4xx não são repetidos.

Proteção contra duplicidade:

- uma trava (`O_EXCL`) impede duas execuções simultâneas;
- um intervalo mínimo de 60 s separa dois roundtrips pagos.

O intervalo é registrado **antes** do envio: qualquer saída, seja erro, exceção ou interrupção, conta para ele,
porque a requisição pode ter sido cobrada.

Se um processo morrer com a trava, ela é recuperada sozinha depois de 15 minutos. Uma execução dura no máximo
cerca de 95 s, então uma trava mais recente bloqueia, e quem quiser liberá-la antes apaga o arquivo
`roundtrip.lock` à mão.

### Preços oficiais (consultados em 2026-12-04)

Fontes: `https://developers.openai.com/api/docs/pricing.md` (tabela Standard, USD por 1M tokens, contexto curto) e
as páginas `https://developers.openai.com/api/docs/models/<modelo>.md`.

| Modelo | Entrada | Entrada em cache | Saída | Situação oficial | Na ponte |
|---|---|---|---|---|---|
| `gpt-6.1-terra` (padrão) | US$ 1,00 | US$ 0,05 | US$ 5,00 | Latest; aceita `v1/chat/completions`; modelo de raciocínio | aceito |
| `gpt-4o-mini` | US$ 0,15 | US$ 0,075 | US$ 0,60 | Deprecated (ainda aceita `v1/chat/completions`) | aceito |
| `gpt-4.1-mini` | US$ 0,40 | US$ 0,10 | US$ 1,60 | Deprecated | aceito |
| `gpt-4.1-nano` | — | — | — | **Shut down** | recusado em modo real |

Como os preços são usados:

- **Um teste real continua exigindo `--price-in` e `--price-out`**, conferidos por quem autoriza no dia da execução.
  Preços mudam, e a data acima não vale como garantia futura.
- A tabela é um **piso**: um preço informado abaixo do oficial do modelo escolhido é recusado antes do envio, porque
  subestimaria o teto. Isso também impede usar o preço de um modelo mais barato para um mais caro.
- Um modelo fora da tabela não tem piso; o teto depende só dos preços informados.
- O teto soma todas as tentativas (`1 + retries`), com entrada superestimada e saída no limite de saída. Com o padrão
  (`gpt-6.1-terra`, limite 32, sem novas tentativas), o teto de um roundtrip é cerca de US$ 0,0003; com
  `--retries 2`, cerca de US$ 0,0009. Em `gpt-4o-mini`, cerca de US$ 0,00004.

### Parâmetros enviados (modernização de 2026-12-04)

Fonte: referência oficial de `POST /v1/chat/completions` e página do modelo `gpt-6.1-terra`.

- Para a OpenAI, o limite de saída vai em **`max_completion_tokens`**: a referência declara `max_tokens` obsoleto
  e incompatível com modelos de raciocínio. DeepSeek, xAI e Azure continuam recebendo `max_tokens`.
- Em `gpt-6.1-terra` (modelo de raciocínio) a ponte envia `reasoning_effort: "none"`, valor que a página do modelo
  lista como aceito, para que os tokens de raciocínio — que contam dentro de `max_completion_tokens` — não consumam
  o limite de 32 e deixem a resposta vazia. Não envia `temperature` nesse modelo, porque a documentação não diz se
  ele a aceita; nos demais segue `temperature: 0`.
- O contrato é verificado em `tests/test_openai_wire_contract.py` contra o simulador, que registra cada corpo
  recebido e recusa `max_tokens` junto com `max_completion_tokens`, como a API.
- **Ainda não comprovado contra a API real**: aceitar `reasoning_effort` em `/chat/completions` para esse modelo e
  devolver texto visível com o limite de 32. A primeira chamada real autorizada é o que comprova; até lá, o estado
  "ROUNDTRIP VALIDADO" fica não atingido. Se a resposta vier vazia, o desafio falha e nada é dado como validado.

## Segurança da comunicação

- O cliente HTTP compartilhado (`providers._open`) **não segue redirecionamentos**. O `urllib` repassaria o cabeçalho
  `Authorization` ao destino do redirecionamento, e isso foi demonstrado em teste. Por isso todo 3xx, para outro
  host, para o mesmo host ou sem `Location`, vira erro "HTTP 3xx". A regra vale para todos os provedores.
- O certificado é verificado pela configuração padrão do Python (`ssl.create_default_context`). O código não tem
  opção para desativar essa verificação.
- A resposta é limitada a 4 MB, e o `response_id` e o `x-request-id` só são aceitos se forem curtos e imprimíveis.
- Texto que vem de fora (a resposta, o nome do modelo, o detalhe de um erro) tem os caracteres de controle
  removidos antes de chegar ao terminal ou à evidência. Isso impede sequências de escape no terminal.
- A chave nunca aparece em saídas, erros ou evidências.

**Limite do método:** o desafio prova que o texto foi produzido **nesta** execução por quem respondeu no canal TLS
verificado de `api.openai.com`. Ele não substitui a confiança no certificado. Um ambiente com uma autoridade
certificadora maliciosa instalada fica fora do modelo de ameaça.

## Credencial e evidências

- A chave fica no ambiente, em `MAESTRO_BRIDGE_OPENAI_KEY` (ou em `OPENAI_API_KEY`). Nunca no chat, no código, no Git
  ou na linha de comando.
- As evidências ficam em `~/.maestro/bridge/runs/*.json`, **fora do repositório** (pode-se mudar o local com
  `MAESTRO_BRIDGE_HOME`). Elas incluem:
  - nonce, `response_id` e `request_id`;
  - modelo servido e tokens;
  - custo estimado, latência e o trecho da resposta, redigido;
  - `schema` e `maestro_version`, para saber com que versão do código a evidência foi produzida.

  Cada arquivo tem um nome único e é criado em modo exclusivo, então uma evidência nunca é sobrescrita. Em sistemas
  POSIX o arquivo recebe permissão `0600`; no Windows vale a permissão padrão da pasta do usuário.

## Testes

Os testes estão em `tests/test_ai_bridge.py`:

1. **Unidade:** configuração, TLS e host oficial, desafio, custo, recusas, novas tentativas, trava, redação e
   compatibilidade de `Reply`. Uma fixture faz falhar qualquer tentativa de rede.
2. **Integração SIMULADA:** usa o simulador em 127.0.0.1, inclusive uma variante que erra a soma, para provar que o
   desafio reprova. Esta camada **não** prova comunicação real.
3. **Real (PENDENTE):** `test_live_roundtrip_official_openai` é pulado, a não ser que existam
   todas estas variáveis: `MAESTRO_BRIDGE_LIVE=1`, `MAESTRO_BRIDGE_LIVE_KEY`, `MAESTRO_BRIDGE_LIVE_MAX_USD`,
   `MAESTRO_BRIDGE_LIVE_PRICE_IN` e `MAESTRO_BRIDGE_LIVE_PRICE_OUT`. A CI não define nenhuma delas.

Para conferir que os testes acusam a remoção de cada controle crítico, rode
`python scripts/bridge_mutation_check.py`. São 18 defeitos introduzidos um de cada vez, entre eles a confirmação de
pagamento, o teto, os preços, TLS, o host oficial, o desafio, o cooldown, o piso de preço oficial, a recusa de modelo desligado, a redação da chave e a recusa de
redirecionamento. Todos precisam ser detectados.

## Pendente para a validação real

A validação real depende de quatro passos do responsável:

1. Autorizar explicitamente uma chamada paga, definir o teto (sugestão: US$ 0,01) e conferir os preços do modelo
   na página oficial.
2. Fornecer a chave pelo armazenamento seguro de credenciais do ambiente, nunca pelo chat.
3. Rodar `connect-test --network` e depois
   `roundtrip-test --max-usd 0.01 --price-in <conferido> --price-out <conferido> --confirm-paid`.
4. Conferir no painel da OpenAI (Usage/Logs) se o `request_id` gravado na evidência coincide.
