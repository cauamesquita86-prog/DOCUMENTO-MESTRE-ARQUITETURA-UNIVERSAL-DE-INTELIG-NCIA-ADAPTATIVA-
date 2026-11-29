# Validar com provedores reais (suas chaves)

Até aqui o MAESTRO foi testado com um **simulador** de provedores. Este roteiro faz a primeira validação real na sua
máquina. **A chave nunca vai para o chat, para o código, para o Git ou para logs:** você a cola só na interface local.
Cada chamada é cobrada pelo provedor na sua conta (o roteiro usa respostas curtas: frações de centavo).

## 0. Iniciar

```bash
sh scripts/start/maestro.sh            # Windows: scripts\start\maestro.bat
```
Abra `http://127.0.0.1:8100/`, crie sua conta local. **Não** use `--simulator` nesta validação.

## 1. Onde inserir a chave

**Conexões** → escolha o provedor → **Nome** (ex.: "pessoal") → cole a **chave de API** → **Conectar e testar**.
A chave de API é criada no console do provedor (ex.: platform.openai.com → API keys). Assinatura de chat (ChatGPT Plus,
Gemini Advanced…) **não** é chave de API.

## 2. Verificar que foi armazenada corretamente

Na tabela de Conexões a linha deve mostrar:
* **chave:** só `…` + 4 últimos caracteres (a chave inteira nunca volta à tela);
* **estado:** `conectada` e **detalhe** "N modelos acessíveis" — isso prova que o provedor aceitou a chave.

No terminal (opcional): `python -m maestro platform-admin check` → "credenciais que não decifram: 0".

## 3. Testar um provedor sozinho

**Orquestrador** → modo **Individual** → marque um modelo dessa conexão → tarefa "Responda só com o número: 2+3" →
**Máx. tokens** 32 → marque "aceito modelos sem preço" (ou cadastre o preço antes, item 6) → **Executar**.
O texto aparece ao vivo; o resultado mostra estado `ok`, latência e tokens informados pelo provedor.

## 4. Testar dois provedores em paralelo (critério da v1.0)

Conecte um segundo provedor (passo 1). No Orquestrador: modo **Paralelo** → marque um modelo de cada provedor →
mesma tarefa → **Executar**. Confira: duas respostas reais, a **Comparação automática** e, se quiser, repita no modo
**Consolidação**. O **Histórico** guarda a execução (botão Abrir).

Pelo terminal, o teste automatizado equivalente (as chaves ficam só nas variáveis da sua sessão):
```bash
MAESTRO_LIVE_OPENAI_KEY=... MAESTRO_LIVE_GEMINI_KEY=... python -m pytest tests/test_platform.py -k live -v
```

## 5. Identificar falha de autenticação

| O que aparece | Significado | O que fazer |
|---|---|---|
| estado `credencial recusada` (HTTP 401/403; no Gemini, HTTP 400 `API_KEY_INVALID`) | chave errada, revogada ou sem acesso à API | gere outra chave e use **Trocar chave** |
| estado `falha de conexão` | rede, firewall, endereço | confira a internet; tente **Testar** de novo |
| execução com estado `rate_limited` | limite do seu plano no provedor | aguarde ou aumente a cota no provedor |

As mensagens nunca mostram a chave (o MAESTRO apaga até a chave que o provedor repete no erro).

## 6. Ver consumo e custos

**Modelos** → cadastre o preço do seu contrato (US$ por 1 milhão de tokens de entrada e saída) → **Consumo** mostra
chamadas, tokens e US$ calculado por modelo, nas últimas 24 h e 30 dias. Sem preço cadastrado, o custo aparece como
**desconhecido** (nunca zero). O valor do MAESTRO é uma estimativa: a fatura oficial está no console do provedor.
Defina limites por execução, dia e mês em **Consumo** antes de usar automações.

## 7. Revogar a chave

1. No MAESTRO: **Conexões → Remover** (apaga a chave cifrada do seu computador).
2. **No provedor:** revogue a chave no console dele — só isso a invalida de fato.
