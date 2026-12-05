# Modelo de segurança do MACS

| Ameaça | Defesa | Evidência (teste) |
|---|---|---|
| Agente amplia as próprias permissões | `permissions_change` sempre DENY; `set_profile`/`confirm_proposal`/`decide_approval` exigem `actor="owner"` | `test_agent_cannot_change_its_own_permissions` |
| Injeção de instrução em dado externo | resultados de dependências marcados `untrusted`; comandos só de `source="owner"`; planejador usa o texto original do usuário | `test_external_content_cannot_configure_or_authorize` |
| Ferramenta contorna o motor | ferramentas só são chamadas por `execute` | `test_tool_cannot_bypass_engine` |
| Reuso de aprovação | vínculo por ferramenta+recurso+hash, uso único, expiração | `test_approval_is_single_use_bound_to_exact_operation_and_expires` |
| Execução descontrolada | kill switch global (também nas rotas antigas), timeout por etapa, limite por hora, máximo de etapas/tentativas | `test_kill_switch_blocks_new_operations_and_existing_entrypoints` |
| Integração inexistente fingida | ferramentas `real=False` levantam `Unavailable` (P1, etapa "bloqueada") | `test_send_without_connector_is_blocked_not_faked` |
| Adulteração do histórico | auditoria encadeada por SHA-256; `verify_audit` aponta o primeiro evento quebrado | `test_audit_chain_detects_tampering` |
| Vazamento de segredos | o MACS não lê nem registra chaves; LLM usa o cofre BYOK existente | revisão de código |

Severidades da autocorreção: **P0** violação de política → tarefa `interrompida (P0)` e parada de emergência; **P1** integração indisponível → etapa bloqueada; **P2** falha de etapa → para (nível ≤2) ou segue ramos independentes (nível ≥3); **P3** falha transitória → nova tentativa no nível 4.
