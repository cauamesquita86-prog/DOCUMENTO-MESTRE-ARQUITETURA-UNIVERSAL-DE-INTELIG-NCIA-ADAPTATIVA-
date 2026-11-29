# Revisão de segurança para distribuição pública (2026-11-29)

Escopo: o que muda quando qualquer pessoa baixa o MAESTRO do GitHub e roda no próprio computador. Método: execução de
ferramentas + leitura de código + testes de regressão. Isto reduz riscos conhecidos; **não** é certificação nem
garantia de ausência de falhas.

| Item | Verificação feita | Resultado |
|---|---|---|
| Segredos no histórico Git | `gitleaks git . --log-opts=--all` (8.21.2, config do repositório) — 45 commits | nenhum vazamento; também roda na CI |
| Segredos nos arquivos | `gitleaks dir .` | nenhum vazamento |
| Arquivos sensíveis versionados | `git ls-files` contra `*.sqlite3`, `*.key`, `.env*`, `master*` | nenhum; `.gitignore` cobre esses padrões |
| Dependências | `pip-audit` sobre as dependências declaradas | nenhuma vulnerabilidade conhecida; Dependabot ativo |
| Credenciais em logs | busca por chave/segredo em chamadas de log/print; teste de eco da chave em erros de provedor | chaves não são registradas; erros de provedor têm a chave removida (teste existente) |
| Isolamento entre usuários | consultas a tabelas do usuário filtram por `user_id` ou passam antes por verificação de dono; `tests/test_isolation.py` | sem achado |
| Corrida em aprovação de workflow | leitura de código | **achado e corrigido:** duas aprovações simultâneas podiam avançar duas vezes; agora compara-e-troca no banco (`test_workflow_approval_*`) |
| Cofre BYOK | Fernet; `master.key` criado com `O_EXCL` e 0600; chave mestra perdida é recusada (não substituída) | sem achado; no Windows o modo 0600 não equivale a uma ACL — documentado em [VALIDACAO_WINDOWS_MACOS.md](VALIDACAO_WINDOWS_MACOS.md) |
| Autenticação | scrypt; TOTP opcional; limite de tentativas | sem achado |
| Sessões | cookie `HttpOnly; SameSite=Strict`; `--secure-cookie` para HTTPS; "sair de todos os dispositivos" | sem achado |
| CSRF | POST exige cabeçalho `X-Maestro-Request` + verificação de `Origin` | sem achado |
| DNS rebinding | lista de `Host` aceitos (localhost/127.0.0.1 + `--allowed-host`) | sem achado |
| Porta exclusiva no Windows | `SO_REUSEADDR` no Windows permite que outro processo use a mesma porta | **achado e corrigido:** `SO_EXCLUSIVEADDRUSE` na plataforma e na vitrine; a fumaça na CI do Windows verifica a recusa da 2ª cópia |
| Azure (2026-11-29) | endereço só de domínios oficiais Azure via HTTPS (sem IP/porta → sem SSRF); token de renovação Microsoft cifrado e rotacionado; chaves via `listKeys` só com as permissões do usuário; OIDC sem segredo no Actions; auditoria `azure.*`; isolamento por usuário | testes em `tests/test_azure.py` |
| Atributo `hidden` anulado por CSS | campos ocultos apareciam em formulários | **achado e corrigido** (regra global) |
| Exposição de rede | padrão `127.0.0.1`; aviso explícito ao usar outro `--host` | sem achado |
| Interface | CSP `default-src 'self'` sem `unsafe-eval`; conteúdo sempre via `textContent` | sem achado |
| Exportação | "Exportar meus dados" omite chaves e 2FA; **novo** `platform-admin report` só com contagens (teste verifica ausência de chave, e-mail, tarefa e nome de conexão) | sem achado |
| Atualizações | não há atualização automática (nada baixa código sozinho); atualizar = `git pull` + script de partida | decisão consciente; documentado |
| Integridade de dados | SQLite WAL; `platform-admin check`; backup/restauração com verificação | sem achado |
| Configurações locais | pasta de dados 0700; `--allow-custom-base-url` desligado por padrão (risco de SSRF em servidor exposto) | sem achado |

## Riscos residuais (aceitos e documentados)

* Quem tem acesso à sua conta do sistema operacional tem acesso a `master.key` e ao banco: a proteção é a da sua conta.
* Respostas dos modelos são texto não confiável; o MAESTRO não executa código vindo delas.
* Rodar com `--host 0.0.0.0` sem HTTPS na frente expõe a interface à rede local.
* Demonstrações: use o simulador ou uma conta com **limite de orçamento** e chaves de baixo limite; nunca mostre a tela
  de Conexões com uma chave sendo digitada.
