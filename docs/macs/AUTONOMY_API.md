# API de autonomia

Todas exigem sessão autenticada (mesmo cookie/CSRF das demais rotas). Erros de regra → 400 (POST) / 404 (GET).

| Método | Rota | Corpo | Efeito |
|---|---|---|---|
| GET | `/api/autonomy` | — | perfil, níveis, categorias, ferramentas, aprovações pendentes, tarefas, estado do kill switch, integridade da auditoria |
| GET | `/api/autonomy/history` | — | eventos auditados |
| GET | `/api/autonomy/approvals` | — | aprovações |
| GET | `/api/autonomy/tasks/<id>` | — | tarefa, etapas, relatório |
| POST | `/api/autonomy/profile` | `{profile}` | substitui o perfil (validado) |
| POST | `/api/autonomy/command` | `{text}` | interpreta; aplica restrições; devolve `proposal` para ampliações |
| POST | `/api/autonomy/proposals/<20hex>/confirm` | — | aplica a ampliação proposta |
| POST | `/api/autonomy/preferences` | `{key, value}` | grava preferência (não é permissão) |
| POST | `/api/autonomy/approvals/<24hex>/(approve\|deny\|revoke)` | — | decide/revoga |
| POST | `/api/autonomy/tasks` | `{objective, project_id?}` | cria plano |
| POST | `/api/autonomy/tasks/<id>/run` | — | executa em segundo plano (job) |
| POST | `/api/autonomy/tasks/<id>/cancel` | — | cancela (cooperativo) |
| POST | `/api/autonomy/halt` | `{reason}` | parada de emergência |
| POST | `/api/autonomy/resume` | `{password}` | retoma (senha da conta) |
