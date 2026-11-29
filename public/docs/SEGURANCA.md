# Security policy / Política de segurança

**Language / Idioma:** [English](#english) · [Português (Brasil)](#português-brasil)

## English

### Supported versions

| Version | Support |
|---|---|
| 0.5.x | ✅ proof of concept — do not use in production |
| 0.4.x | ⚠️ critical fixes only |
| 0.3.x | ❌ |
| ≤ 0.2.x | ❌ |

> Note (2026-11-29): the package version is now **0.9.0**; this table has not been updated since 0.5 and the support
> policy for 0.9.x is a pending owner decision. Until then, treat every version as a proof of concept, not for production.

### Reporting vulnerabilities

Do not open a public issue for vulnerabilities. Use **Security → Report a vulnerability** (GitHub Private
Vulnerability Reporting) in this repository. Expected initial response: within 7 days. Reports may be written in
English or Portuguese.

### Library threat model

* Regular specialists run **in the core's process**, with the same permissions: only register trusted code. The
  per-thread timeout returns control, but does not interrupt the thread.
* `IsolatedSpecialist` runs the specialist in **another process**: effective timeout (SIGTERM → SIGKILL), bounded
  restart, **JSON messages (never pickle)** and, on POSIX, memory and CPU limits. This contains hangs and crashes; **it
  is not a sandbox** against malicious code (the child has the user's permissions).
* The budget limits declared/observed cost, not system resources.
* SQLite and the audit log store payloads in plain text; protect these files. The hash chain **detects** tampering, it
  does not prevent it.
* Expressions are evaluated through an AST with an allow-list, never with `eval`.
* Secrets only through environment variables; error messages and logs go through masking.

### Showcase (`python -m maestro serve`)

Controls, tests and deployment recommendations (Portuguese): [PUBLIC_DEMO.md](PUBLIC_DEMO.md). Summary: listens locally
by default; no route executes the visitor's code, command or file; validated and bounded inputs; CSRF protection; rate
limiting and a cap on concurrent processes; isolated sessions; CSP `default-src 'self'`; generic errors.

The old Pyodide demo (`site/`, `public/`, `vercel.json`) is static and runs in the visitor's browser; it is not hosted.

### Platform (`python -m maestro platform`)

Controls and tests: [docs/en/PLATFORM.md](docs/en/PLATFORM.md) §5. Highlights: listens only on `127.0.0.1`; **DNS
rebinding blocking** (`Host` header restricted to loopback or `--allowed-host`); keys encrypted with a master key kept
outside the database; scrypt passwords; TOTP 2FA; sessions with a cap and expiry; model answers treated as data; no
tool, file or process is reachable from model answers. MAVE never writes to remote repositories, never deploys and
applies fixes above the configured limit only after an explicit human approval restricted to the proposal's files.
The interface translation layer (`web/i18n.js`) is served from the same origin under the same CSP and changes only
what is displayed.

### Automated checks (CI)

Gitleaks over the full history, `pip-audit`, CodeQL (Python and JavaScript), Dependabot, ruff, security tests
(`pytest -m security`) including API fuzzing, and mutation testing of the critical controls (`scripts/mutation_check.py`).

---

## Português (Brasil)

### Versões suportadas

| Versão | Suporte |
|---|---|
| 0.5.x | ✅ prova de conceito — não usar em produção |
| 0.4.x | ⚠️ apenas correções críticas |
| 0.3.x | ❌ |
| ≤ 0.2.x | ❌ |

> Observação (2026-11-29): a versão do pacote agora é **0.9.0**; esta tabela não foi atualizada desde a 0.5 e a
> política de suporte da 0.9.x é uma decisão pendente do proprietário. Até lá, trate toda versão como prova de
> conceito, não para produção.

### Relatando vulnerabilidades

Não abra issue pública para vulnerabilidades. Use **Security → Report a vulnerability**
(GitHub Private Vulnerability Reporting) deste repositório. Resposta inicial esperada em até 7 dias. Relatos podem ser
escritos em português ou inglês.

### Modelo de ameaça da biblioteca

* Especialistas comuns rodam **no processo do núcleo**, com as mesmas permissões: só registre código confiável.
  O timeout por thread devolve o controle, mas não interrompe a thread.
* `IsolatedSpecialist` executa o especialista em **outro processo**: timeout efetivo (SIGTERM → SIGKILL),
  reinício com limite, mensagens **JSON (nunca pickle)** e, no POSIX, limites de memória e CPU.
  Isso contém travamentos e quedas; **não é um sandbox** contra código malicioso (o filho tem as permissões do usuário).
* O orçamento limita custo declarado/observado, não recursos do sistema.
* SQLite e log de auditoria guardam payloads em texto; proteja esses arquivos. A cadeia de hash **detecta**
  adulteração, não a impede.
* Expressões são avaliadas por AST com lista branca, nunca com `eval`.
* Segredos só por variáveis de ambiente; mensagens de erro e logs passam por mascaramento.

### Vitrine (`python -m maestro serve`)

Controles, testes e recomendações de implantação: [PUBLIC_DEMO.md](PUBLIC_DEMO.md). Resumo: escuta local por padrão;
nenhuma rota executa código, comando ou arquivo do visitante; entradas validadas e limitadas; proteção CSRF;
limite de requisições e de processos simultâneos; sessões isoladas; CSP `default-src 'self'`; erros genéricos.

A demonstração antiga em Pyodide (`site/`, `public/`, `vercel.json`) é estática e roda no navegador do visitante;
não está hospedada.

### Plataforma (`python -m maestro platform`)

Controles e testes: [docs/PLATAFORMA.md](docs/PLATAFORMA.md) §5. Destaques: escuta só em `127.0.0.1`; **bloqueio de DNS
rebinding** (cabeçalho `Host` restrito a loopback ou `--allowed-host`); chaves cifradas com a chave mestra fora do banco;
senhas com scrypt; 2FA TOTP; sessões com teto e expiração; respostas de modelos tratadas como dados; nenhuma ferramenta,
arquivo ou processo é acessível a partir de respostas de modelos. O MAVE nunca escreve em repositórios remotos, nunca
implanta e só aplica correções acima do limite configurado depois de uma aprovação humana explícita, restrita aos
arquivos da proposta. A camada de tradução da interface (`web/i18n.js`) é servida pela mesma origem, sob a mesma CSP, e
só muda o que é exibido.

### Verificações automáticas (CI)

Gitleaks no histórico completo, `pip-audit`, CodeQL (Python e JavaScript), Dependabot, ruff, testes de segurança
(`pytest -m security`) incluindo fuzz da API, e teste de mutação dos controles críticos (`scripts/mutation_check.py`).
