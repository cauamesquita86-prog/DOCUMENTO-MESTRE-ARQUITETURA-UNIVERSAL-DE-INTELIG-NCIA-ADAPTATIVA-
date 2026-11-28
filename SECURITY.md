# Política de segurança

## Versões suportadas

| Versão | Suporte |
|---|---|
| 0.5.x | ✅ prova de conceito — não usar em produção |
| 0.4.x | ⚠️ apenas correções críticas |
| 0.3.x | ❌ |
| ≤ 0.2.x | ❌ |

## Relatando vulnerabilidades

Não abra issue pública para vulnerabilidades. Use **Security → Report a vulnerability**
(GitHub Private Vulnerability Reporting) deste repositório. Resposta inicial esperada em até 7 dias.

## Modelo de ameaça da biblioteca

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

## Vitrine (`python -m maestro serve`)

Controles, testes e recomendações de implantação: [PUBLIC_DEMO.md](PUBLIC_DEMO.md). Resumo: escuta local por padrão;
nenhuma rota executa código, comando ou arquivo do visitante; entradas validadas e limitadas; proteção CSRF;
limite de requisições e de processos simultâneos; sessões isoladas; CSP `default-src 'self'`; erros genéricos.

A demonstração antiga em Pyodide (`site/`, `public/`, `vercel.json`) é estática e roda no navegador do visitante;
não está hospedada.

## Plataforma (`python -m maestro platform`)

Controles e testes: [docs/PLATAFORMA.md](docs/PLATAFORMA.md) §5. Destaques: escuta só em `127.0.0.1`; **bloqueio de DNS
rebinding** (cabeçalho `Host` restrito a loopback ou `--allowed-host`); chaves cifradas com a chave mestra fora do banco;
senhas com scrypt; 2FA TOTP; sessões com teto e expiração; respostas de modelos tratadas como dados; nenhuma ferramenta,
arquivo ou processo é acessível a partir de respostas de modelos.

## Verificações automáticas (CI)

Gitleaks no histórico completo, `pip-audit`, CodeQL (Python e JavaScript), Dependabot, ruff, testes de segurança
(`pytest -m security`) incluindo fuzz da API, e teste de mutação dos controles críticos (`scripts/mutation_check.py`).
