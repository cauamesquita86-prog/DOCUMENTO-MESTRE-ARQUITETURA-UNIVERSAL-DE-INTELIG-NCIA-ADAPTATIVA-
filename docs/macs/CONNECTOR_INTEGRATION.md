# Integração de conectores

Uma ferramenta é um `Tool(name, category, description, handler, integration, real, always_allowed)` no registro `TOOLS`. O handler recebe `(plataforma, user_id, args, resultados_das_dependências)` e só é chamado por `Macs.execute`.

## Estado atual (sem exageros)
| Ferramenta | Integração | Estado |
|---|---|---|
| memoria.buscar / anotar / apagar | memória interna | **real**, testada |
| mave.estado / mave.validar | MAVE local | **real**, testada |
| relatorio.gerar | interna | **real**, testada |
| email.preparar | interna (rascunho) | **real**, não envia nada |
| llm.consultar | provedores BYOK | **real no código**; validada só contra o simulador. Chamada paga real **não validada** (aguarda autorização). |
| email.enviar | e-mail | **sem conector** — sempre `Unavailable` (BLOQUEADO) |
| github.analisar | GitHub | **sem conector** — sempre `Unavailable` (BLOQUEADO) |
| Google Drive, Calendar | — | **não implementados** |

## Adicionar um conector real
1. Implementar o handler usando credenciais do cofre (nunca em log).
2. Escolher a categoria correta (enviar = `send_external`, apagar = `delete`, gastar = `financial`/`purchase`).
3. Marcar `real=True` só quando houver chamada real testada contra o serviço.
4. Adicionar teste que prove: sem perfil → DENY; categoria sensível → REQUIRE_APPROVAL; aprovação vinculada.
5. Registrar a validação real em `AUTONOMY_TEST_REPORT.md`.
