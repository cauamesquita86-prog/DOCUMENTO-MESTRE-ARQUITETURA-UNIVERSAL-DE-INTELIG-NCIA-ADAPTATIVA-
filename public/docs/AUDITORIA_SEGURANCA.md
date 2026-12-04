# Auditoria de segurança e credenciais — 2026-11-28

## Escopo e método

O escopo cobriu os quatro commits do histórico, todas as branches (`main` e `claude/adaptive-intelligence-architecture-u7zuhm`), as tags (não há nenhuma), a árvore de trabalho com arquivos não rastreados e ignorados, `public/` (o que é enviado ao navegador), a CI e o `vercel.json`.

| Ferramenta | Alvo | Resultado |
|---|---|---|
| Gitleaks 8.21.2 | histórico `--all` e diretório atual | nenhum vazamento |
| TruffleHog 3.88.0 (`--no-verification`) | histórico | 0 achados |
| detect-secrets 1.5 | todos os arquivos | 15 achados, todos **falsos positivos** (ver abaixo) |
| Varredura própria de todos os blobs do histórico | padrões OpenAI, Anthropic, GitHub, Vercel, AWS, chaves privadas, JWT, URLs com senha, atribuições `api_key=`/`token=` | nenhum |
| Nomes de arquivo no histórico | `.env`, `*.pem`, `*.key`, `*.sqlite`, `backup`… | nenhum |

Por que o TruffleHog rodou sem verificação: na verificação, ele testa as credenciais encontradas contra os provedores, e o proprietário proibiu testar autenticação. O ambiente também bloqueou essa ação.

Os 15 achados do detect-secrets ficam em `public/data/build.json` e são SHA-256 dos arquivos publicados, além do hash do commit. São públicos por definição e servem justamente para o navegador verificar o código.

## Credenciais

**Nenhuma credencial foi encontrada.** Nada foi removido, revogado ou alterado.

## Dados pessoais

| Item | Local | Exposição | Recomendação |
|---|---|---|---|
| E-mail pessoal (Gmail) do proprietário como autor | metadado do commit inicial `ef9f4fc`, criado pela interface web do GitHub | **Pública**: o repositório é público | Não é credencial. Para não repetir: ativar *Keep my email address private* no GitHub. Para remover do histórico seria preciso reescrevê-lo (`git filter-repo --mailmap`) e forçar o push em todas as branches, o que **exige autorização** e invalida hashes de commits. Recomendação: baixa prioridade |
| Links de sessão `claude.ai/code/session_…` em mensagens de commit | commits `1ecca88`, `e7b3beb`, `ef8d224` | Pública | Não dão acesso: exigem login do dono. Nenhuma ação necessária |

## Proteções implementadas

1. `.gitignore` cobre `.env*` (exceto `.env.example`), chaves e certificados, `.vercel/`, bancos e backups. Há teste automatizado disso.
2. `.env.example` só com nomes e valores vazios.
3. `maestro.config.load_config()`: valida ambiente (development/staging/production), formato das chaves e banco fora do código em produção. Nunca ecoa valores.
4. `maestro.redact`: toda mensagem de erro passa por redação antes de ir para memória, auditoria ou `Outcome`. Ela mascara os padrões conhecidos e os valores literais das variáveis de segredo. Há teste com um especialista que vaza a chave na exceção.
5. Pré-commit com Gitleaks (`.pre-commit-config.yaml`).
6. Job `secrets` na CI: Gitleaks sobre todo o histórico e sobre `public/`.
7. Frontend: o site não lê nenhuma variável de ambiente e não tem etapa de build na Vercel. Um teste garante que `public/` não contém padrões de credencial.
8. Adaptadores de LLM: a chave é lida da variável de ambiente só no momento da chamada e não aparece em `describe()`. Há teste.

## Correções do ciclo de elevação técnica (2026-12-04)

| ID | Gravidade | Componente | Defeito comprovado | Correção | Teste |
|---|---|---|---|---|---|
| E1 | Alta (P1) | `adapters.py` (OpenAI/Anthropic) e `platform/azure.py` | O `urllib` seguia redirecionamentos 302 e reenviava `Authorization`/`x-api-key` ao host de destino. Demonstrado em teste: o destino recebia a requisição. | Novo módulo `maestro/netsafe.py` (`OPENER` sem redirecionamento), usado por adaptadores, Azure e pelo cliente da plataforma (`providers.py`, que já tinha a proteção e agora a reaproveita). | `tests/test_netsafe.py` (falha sem a correção) |
| E2 | Alta (P1) | MAVE, serviço declarado em `maestro-validate.json` | Uma rota como `@outro.host/x` fazia `origem + rota` apontar para outro host (SSRF a partir do repositório validado, que não é confiável). Redirecionamentos do serviço local também eram seguidos. | Só caminhos absolutos (`/…`, não `//…`) e o host final precisa ser o da origem local; 3xx não é seguido. Rotas recusadas aparecem na evidência. | `tests/test_netsafe.py::test_mave_declared_routes_cannot_escape_local_host` |
| E3 | Média (P2) | `python -m maestro doctor` | As verificações de memória e isolamento usavam `assert`, que o Python remove com `-O`: o diagnóstico diria OK sem verificar. | `if` explícito com `RuntimeError`. | `tests/test_cli_observability.py::test_doctor_detects_broken_integrity_even_with_python_O` |
| E4 | Baixa (P3) | estatísticas do benchmark, avaliação, tarefas, memória da plataforma | 13 `zip()` sem `strict`: listas de tamanhos diferentes seriam truncadas em silêncio (comparações pareadas incompletas). | `zip(..., strict=True)`: um desalinhamento vira erro, não um resultado enviesado. A suíte inteira passa, então nenhum uso dependia do truncamento. | suíte completa |

## Vulnerabilidades e riscos remanescentes

| Item | Gravidade | Exploração | Situação |
|---|---|---|---|
| Timeout por thread não interrompe um especialista **no mesmo processo** | Média | Um especialista malicioso ou travado consome CPU | Mitigável: `IsolatedSpecialist` (processo filho, timeout efetivo, limites de recursos no POSIX) está implementado e testado em `tests/test_isolation.py`; o uso é opcional, por especialista |
| Especialistas comuns rodam no mesmo processo | Média | Código de especialista não confiável tem acesso total | Registre só especialistas confiáveis, ou rode-os com `IsolatedSpecialist` |
| Dependência do CDN jsDelivr para o Pyodide | Baixa | Comprometimento do CDN afetaria o Laboratório. Os `.py` do Maestro são verificados por SHA-256, o runtime não | Alternativa documentada: hospedar o Pyodide junto ao site |
| Redação por padrões não cobre formatos desconhecidos | Baixa | Uma chave com formato novo pode passar | Mitigação: redação literal dos valores das variáveis conhecidas |

## Licenças de terceiros

| Componente | Uso | Licença |
|---|---|---|
| Maestro (dependências de execução) | nenhuma | — |
| Pyodide 0.26.4 | carregado do CDN pelo navegador; não é redistribuído | MPL-2.0 |
| pytest, Playwright, pip-audit | só desenvolvimento e testes | MIT, Apache-2.0, Apache-2.0 |

Nenhuma é incompatível com as opções de licença em `docs/LICENCA.md`. **A licença do próprio Maestro continua pendente**, por decisão do proprietário.
