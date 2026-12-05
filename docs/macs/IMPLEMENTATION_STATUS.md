# Estado da implementação do MACS

| Requisito | Estado |
|---|---|
| Autonomia configurável, perfis persistentes por usuário | CONCLUÍDO |
| 5 níveis (0–4) | CONCLUÍDO |
| Motor ALLOW/DENY/REQUIRE_APPROVAL na hora da execução | CONCLUÍDO |
| Comandos em linguagem natural (restringe já, amplia com confirmação, ambíguo nunca amplia) | CONCLUÍDO (por padrões; frases fora dos padrões viram dúvida) |
| Aprovações únicas, vinculadas, expiráveis, revogáveis | CONCLUÍDO |
| Parada de emergência | CONCLUÍDO (também nas rotas antigas) |
| Autocorreção P0–P3, planejamento e execução de tarefas | CONCLUÍDO |
| Proteção contra injeção | CONCLUÍDO (para os caminhos existentes) |
| Centro de Autonomia (UI) | CONCLUÍDO, testado em navegador |
| Memória de preferências (não é permissão) | CONCLUÍDO |
| Auditoria encadeada | CONCLUÍDO |
| Conectores e-mail / GitHub / Drive / Calendar | BLOQUEADO — sem conector real |
| LLM real pago | NÃO VALIDADO — aguarda autorização |

Classificação geral: **PARCIALMENTE CONCLUÍDO**.
