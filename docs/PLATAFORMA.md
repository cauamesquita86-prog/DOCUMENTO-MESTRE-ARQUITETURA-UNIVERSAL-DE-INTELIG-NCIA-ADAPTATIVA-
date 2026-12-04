# MAESTRO Platform — orquestração multimodelo (v0.8)

**Idioma:** [English](en/PLATFORM.md) · Português (Brasil)

Estado: **MVP funcional com provedores SIMULADOS; integração com provedores reais implementada, mas NÃO validada**
(falta chave de API real neste ambiente). Ver §Validação.

## 1. Auditoria de partida (v0.5.0, `fca0fbd`)

| Existia | Não existia (lacuna para o produto) |
|---|---|
| Núcleo (`Coordinator`), roteadores adaptativos, circuit breaker, isolamento por processo, memória com cadeia de hash | Usuários, autenticação, sessões |
| Adaptadores OpenAI-compatível e Anthropic (chave por variável de ambiente; nunca validados com provedor real) | Cofre de credenciais por usuário (BYOK), Gemini, DeepSeek, xAI |
| Vitrine local com 7 cenários | Registro de modelos, execução multimodelo, comparação, consolidação, equipes, orçamento |

Decisão: **reaproveitar** o repositório. A plataforma é um subpacote (`maestro.platform`) que reutiliza a infraestrutura
de servidor seguro (`maestro.server`) e a redação de segredos (`maestro.redact`). O núcleo de roteamento adaptativo
(benchmark) continua intacto; ligá-lo à seleção automática de modelos reais é a próxima fase (§8).

## 2. Arquitetura

```mermaid
flowchart LR
  UI[Interface web<br/>platform.html] -->|HTTPS mesma origem, cookie HttpOnly| API[app.py<br/>auth · CSRF · rate limit]
  API --> ORQ[orchestrator.py<br/>modos · orçamento · comparação]
  ORQ --> V[vault.py<br/>Fernet; chave mestra fora do banco]
  ORQ --> ST[(store.py · SQLite<br/>users · sessions · credentials · runs · calls · teams · prices · budgets · audit)]
  ORQ --> PV[providers.py]
  PV -->|API oficial| OA[OpenAI] & AN[Anthropic] & GE[Gemini] & DS[DeepSeek] & XA[xAI]
  PV -.->|somente --simulator| SIM[simulator.py<br/>SIMULADOR LOCAL]
```

| Camada pedida | Implementação | Estado |
|---|---|---|
| Core (interpretar, coordenar, consolidar, custos, registro) | `orchestrator.Platform`, `services.Maestro` | implementado, com decomposição por planos |
| Provider Manager | `providers.py` (3 famílias de protocolo, 5 provedores) | implementado; real **não validado** |
| Model Registry | `Platform.models` | lista da API do provedor + preço informado pelo usuário + latência/falhas observadas; o resto = desconhecido |
| Intelligent Router | `router.py` + modo `auto` | implementado (ver docs/EQUIPES.md) |
| Orquestração | modos `single`, `parallel`, `sequential`, `review`, `consolidate`, `team` | implementado |
| Equipes | `save_team`/`team` (papéis, instruções, fluxo sequencial ou paralelo, consolidador) | implementado |
| Memória compartilhada | `memory.py`, projetos | implementado (busca lexical) |
| Avaliação | comparação determinística (difflib + números) e consolidação por modelo com seções obrigatórias | parcial: sem testes/regras por categoria |
| Custos | tokens informados pelo provedor × preço cadastrado; orçamento por execução/dia/mês; confirmação quando preço é desconhecido | implementado |
| Automação/workflows com condições | `workflows.py` | implementado (síncrono, sem agendamento) |
| Planos comerciais/cobrança | — | **não implementado** (de propósito; ver §7) |

## 3. Modelo de dados (SQLite)

`users(id, email, pw=scrypt, plan)` · `sessions(token_hash=sha256, user_id, expires)` ·
`credentials(user_id, provider, label, secret=Fernet, hint, base_url, status, models)` ·
`prices(user_id, provider, model, in_per_1m, out_per_1m, source)` · `budgets(user_id, per_run, daily, monthly, confirm_unknown_cost)` ·
`runs(user_id, mode, prompt, status, result, cost_est, cost_known, tokens)` · `calls(run_id, user_id, step, provider, model, status, error, latency, tokens, cost_est)` ·
`teams(user_id, name, spec)` · `audit(user_id, action, detail)`. Toda consulta de dados filtra por `user_id`.

**Identidade permanente (esquema v6):** toda tabela com `id INTEGER PRIMARY KEY` usa `AUTOINCREMENT` — um id
apagado nunca é reaproveitado. Referências salvas (passos e consolidador das equipes, alvos das etapas dos workflows)
guardam `credential_id` **e** `provider`; a execução recusa a referência se a conexão for de outro provedor.

## 4. Contratos HTTP

| Método e rota | Função |
|---|---|
| `POST /api/auth/register · login · logout` | conta e sessão (cookie `maestro_auth`, HttpOnly, SameSite=Strict) |
| `GET /api/meta` | versão, provedores suportados, se o simulador está ativo |
| `GET/POST /api/credentials`, `POST /api/credentials/{id}/test · delete` | conexões BYOK (a chave nunca é devolvida) |
| `GET /api/models`, `POST /api/prices` | catálogo e preços informados pelo usuário |
| `POST /api/run` | `{mode, prompt, targets:[{credential_id, model, role?, instructions?}], consolidator?, team_id?, max_tokens, confirm_unknown_cost}` |
| `GET /api/runs`, `GET /api/runs/{id}` | histórico |
| `GET/POST /api/teams`, `POST /api/teams/{id}/delete` | equipes |
| `GET /api/usage`, `POST /api/budget` | consumo e limites |

Todo POST exige `X-Maestro-Request: 1` + JSON; `Origin` de outro site → 403. Erros: `{ok:false, error, request_id}`.
O módulo `Platform` pode ser usado diretamente por outros produtos (ex.: engenharia narrativa) sem a camada HTTP.

## 5. Segurança

* **Chaves:** Fernet; chave mestra em `MAESTRO_MASTER_KEY` ou `master.key` (0600, recusada se permissiva); ciphertext
  amarrado ao dono; só os 4 últimos caracteres são exibidos; `redact` com o valor literal em todo erro.
* **Senhas:** scrypt (n=2¹⁴, r=8, p=1) com sal; comparação em tempo constante; mesma mensagem para usuário inexistente.
* **Isolamento:** toda rota filtra por `user_id`; recurso de outro usuário dá a mesma resposta que recurso inexistente.
* **SSRF:** endereço de API personalizado desligado por padrão (`--allow-custom-base-url` só para uso local).
* **Injeção de prompt:** respostas de modelos são repassadas entre marcadores `<<<DADO …>>>` (marcadores internos
  neutralizados) com instrução de não segui-las; a plataforma não executa ferramentas, então uma resposta não
  consegue disparar ações, revelar chaves (que nunca estão no prompt) ou alterar permissões.
* **Abuso:** 10 tentativas de login/min por cliente, 20 execuções/min, corpo ≤ 64 KiB, teto de conexões.
* **Fora do escopo do MVP:** recuperação de senha, 2FA, verificação de e-mail, backup automatizado, retenção configurável.

## 6. Validação

| Tipo | Onde | Resultado |
|---|---|---|
| SIMULADO: protocolos dos 5 provedores, erros 401/429/timeout, cofre, isolamento, CSRF, força bruta, SSRF, 6 modos, orçamento, injeção | `tests/test_platform.py` | aprovados |
| SIMULADO: interface ponta a ponta (cadastro → 2 conexões → execução paralela → equipe), desktop e celular | `tests/test_platform_ui.py` | aprovados |
| **REAL**: `test_live_<provedor>` | requer `MAESTRO_LIVE_<PROVEDOR>_KEY` | **não executado** (sem chaves) |

**Critério central do MVP ("dois provedores reais conectados e consultados") = BLOQUEADO por falta de chaves.**
Para validar: `MAESTRO_LIVE_OPENAI_KEY=... MAESTRO_LIVE_ANTHROPIC_KEY=... pytest tests/test_platform.py -k live`, ou
pela interface (`python -m maestro platform`), conectando as chaves e executando no modo paralelo.

## 7. Modelo comercial (proposta, não implementada)

Com BYOK, o custo de IA é do usuário; o custo da plataforma é hospedagem, banco e suporte. Planos possíveis:
Gratuito (2 conexões, modos individual/paralelo, histórico curto), Premium (equipes, consolidação, histórico longo),
Profissional (workflows, limites de custo avançados, API), Studio (organizações, papéis e permissões).
Nada de "ilimitado" antes de medir o custo de infraestrutura por usuário ativo. Cobrança real só depois de:
auditoria de segurança externa, medição de consumo confiável, termos de uso e política de privacidade.

## 8. Rotas acrescentadas na v0.7

`GET /api/route?strategy=` · `POST /api/ratings` · `POST /api/model-prefs` · `POST /api/credentials/{id}/rotate` ·
`GET/POST /api/plans`, `POST /api/plans/{id}/execute` · `GET/POST /api/workflows`, `POST /api/workflows/{id}/run|duplicate|delete` ·
`GET /api/workflow-runs[/{id}]`, `POST /api/workflow-runs/{id}/approve|reject|cancel` · `GET/POST /api/projects`,
`GET/POST /api/projects/{id}/memories`, `POST /api/projects/{id}/delete`, `POST /api/memories/{id}/delete` ·
`POST /api/account/password|totp/begin|totp/enable|totp/disable|logout-all|delete`, `GET /api/account/export`.
`POST /api/run` aceita `mode: "auto"` (`auto: {strategy, weights?, n, then, tag?, min_context?, diverse?}`) e
`mode: "plan"`, além de `project_id`, `use_memory`, `remember`.

## 9. Acrescentado na v0.8

`POST /api/jobs` (mesmo corpo de `/api/run`, em segundo plano com streaming), `GET /api/jobs`, `GET /api/jobs/{id}`
(texto parcial por chamada), `POST /api/jobs/{id}/cancel`; `POST /api/plans/{id}/execute` e `/api/workflows/{id}/run`
aceitam `background: true`; `POST /api/workflow-runs/{id}/resume`.

Decisões avaliadas e **não** implementadas nesta versão:

* **Memória semântica (embeddings):** exigiria um modelo de embeddings local (dependência pesada) ou chamadas a um
  provedor (custo e envio de dados a terceiros, além de não poder ser validado aqui sem chaves). A busca continua
  lexical; a interface já é isolada (`memory.retrieve`) para trocar o algoritmo depois.
* **Organizações/multiusuário com papéis:** o MAESTRO é instalado por pessoa; contas separadas na mesma instalação
  já são isoladas. Organizações exigiriam um servidor compartilhado, o que contraria a decisão de produto local.
  O modelo de dados filtra tudo por `user_id`, o que permite acrescentar um `org_id` no futuro sem reescrita.
* **Agendamento de workflows:** fora do escopo; a retomada e o segundo plano cobrem a execução longa.
* **Recuperação de senha por e-mail:** não implementada; a recuperação local pelo terminal
  (`platform-admin reset-password`) é segura para software instalado (quem acessa o terminal já controla os dados).

## 10. Próximas fases (anteriores)

1. Validação real com chaves (bloqueio atual).
2. Seleção automática: alimentar o `AdaptiveRouter` existente com as métricas de `calls` (qualidade avaliada,
   latência, custo) e expor os modos por custo/velocidade/qualidade.
3. Decomposição de tarefas em subtarefas e workflows com condições e aprovações.
4. Memória entre execuções com controle do usuário e proveniência.
5. Recuperação de senha, 2FA, backups, retenção; depois, organizações e planos.
6. Publicação em contêiner persistente (o `Dockerfile` atual serve a vitrine; a plataforma precisa de volume para
   `--data` e de `MAESTRO_MASTER_KEY` vinda de um gerenciador de segredos).
