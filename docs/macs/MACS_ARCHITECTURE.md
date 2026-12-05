# MACS — Arquitetura do Maestro Autonomy Control System

Código: `src/maestro/platform/macs.py` (motor, ferramentas, tarefas, auditoria), ligado à plataforma em `services.py` (`Maestro.macs`) e exposto pela API em `app.py` (`/api/autonomy*`). Interface: seção **Centro de Autonomia** de `platform.html`/`platform.js`.

## Princípio
**Pensar e propor não é permissão.** O agente pode planejar livremente; toda execução passa por um único portão, `Macs.execute`, que consulta o motor de permissões (`decide`) no momento da execução, com o perfil lido do banco naquele instante.

## Componentes
| Componente | Onde | Função |
|---|---|---|
| Perfil de autonomia | tabela `macs_profiles` | nível 0–4, ferramentas e escopos, proibições, regras de aprovação, horários, limites. Versionado. |
| Motor de permissões | `decide()` | função pura: perfil + pedido → ALLOW / DENY / REQUIRE_APPROVAL com motivo. |
| Aprovações | `macs_approvals` | únicas, vinculadas (ferramenta + recurso + hash dos argumentos), expiram, revogáveis, uso único. |
| Interrupção de emergência | `macs_state` | `halt` bloqueia tudo, revoga aprovações pendentes e cancela tarefas; `resume` exige a senha da conta. |
| Comandos em linguagem natural | `interpret()` | restrições aplicadas na hora; ampliações viram proposta (`macs_proposals`) que exige confirmação. |
| Planejador / executor | `plan`, `create_task`, `run_task` | plano determinístico em etapas; execução idempotente, com tentativas, timeout e autocorreção P0–P3. |
| Ferramentas | registro `TOOLS` | cada uma declara categoria e se tem conector real (`real=False` nunca finge executar). |
| Auditoria | `macs_audit` | registro encadeado por hash; `verify_audit` detecta adulteração. |
| Preferências | perfil `preferences` | memória de preferências; **preferência não é permissão**. |

## Fluxo de uma execução
1. `guard`: kill switch ativo → recusa.
2. `decide(perfil, pedido)` na hora.
3. `REQUIRE_APPROVAL` sem aprovação válida → cria pedido de aprovação e para.
4. `ALLOW` → executa em thread com timeout; resultado de fonte externa marcado `untrusted`.
5. Tudo é auditado (`macs.decision`, `macs.exec`, `macs.exec_done`, …).

As rotas antigas que executam algo (`run`, `execute_plan`, `mave_start`, `start_workflow`) chamam `_macs_guard`: a parada de emergência vale para a plataforma inteira.

## Esquema
Migração 6 (`SCHEMA_VERSION = 6`) cria 6 tabelas `macs_*`. Exclusão de conta remove todas; exportação inclui `autonomy`.
