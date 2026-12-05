# Relatório de testes do MACS

Data: 2026-12-04. Ambiente: Linux, Python do projeto, Chromium do Playwright.

| Conjunto | Resultado |
|---|---|
| `tests/test_macs.py` (34 testes: motor, níveis, escopo, horários, limites, persistência, isolamento, linguagem natural, aprovações, kill switch, tarefas, autocorreção P0–P3, injeção, auditoria, exclusão de conta, HTTP ponta a ponta) | 34 passaram |
| `tests/test_macs_ui.py` (navegador real: restrição aplicada, ampliação só proposta, tarefa planejada e executada, parada e retomada, auditoria íntegra, sem erros de JS) | 1 passou |
| `tests/test_i18n.py` (todo texto novo tem tradução EN) | 12 passaram |
| Suíte completa | 1083 passaram, 9 ignorados (dependem de ambiente) |
| `ruff check src tests scripts` | sem erros |

## O que NÃO foi validado
- Envio real de e-mail, GitHub, Drive, Calendar: não há conector (bloqueado, não simulado).
- `llm.consultar` contra provedor pago real: só simulador; chamada real depende de autorização explícita.
- macOS: sem runner disponível no CI.
