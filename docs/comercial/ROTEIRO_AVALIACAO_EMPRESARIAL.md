# Roteiro de avaliação empresarial (2 semanas)

Objetivo: a empresa decidir, com dados próprios, se o MAESTRO resolve um problema dela. O fornecedor não precisa ter
acesso a dados, chaves ou máquinas da empresa.

## Semana 1 — técnica e segurança

| Dia | Atividade | Responsável | Saída |
|---|---|---|---|
| 1 | Instalar em 1–2 máquinas de teste ([PRIMEIRO_USO.md](../PRIMEIRO_USO.md)); rodar `smoke_platform.py` | TI | "FUMAÇA OK" ou problema registrado |
| 1 | Revisão de segurança: [AUDITORIA_DISTRIBUICAO.md](../AUDITORIA_DISTRIBUICAO.md), código, `pip-audit`, `gitleaks` | Segurança | parecer |
| 2 | Jurídico: licença (hoje inexistente — ver [LICENCA.md](../LICENCA.md)) e termos de uso de cada provedor | Jurídico | autorização ou bloqueio |
| 2–3 | Chaves de teste com **limite de gasto** no console de cada provedor; orçamento no MAESTRO | TI | ≥ 2 provedores conectados |
| 3–5 | [VALIDACAO_REAL.md](../VALIDACAO_REAL.md) com 1 e depois 2 provedores | TI | tabela de resultado por provedor |

## Semana 2 — valor

| Dia | Atividade | Saída |
|---|---|---|
| 6 | Escolher 2–3 tarefas reais recorrentes; separar calibração (≥ 10) e avaliação (≥ 20) **antes** de rodar | conjuntos congelados |
| 7–9 | Rodar o protocolo real de [BENCHMARK_MODOS.md](../BENCHMARK_MODOS.md) | planilha de acurácia, custo, latência, falhas |
| 10 | Usuários finais usam livremente; registrar problemas em [AVALIACAO_INDEPENDENTE.md](../AVALIACAO_INDEPENDENTE.md) | lista de problemas |

## Critérios de decisão (definir antes de começar)

* Funciona nos sistemas da empresa sem exceção de segurança? (sim/não)
* Algum modo supera o "melhor modelo fixo" da empresa em qualidade **ou** custo, no conjunto de avaliação, por margem
  que importe ao negócio? (a empresa define a margem)
* O custo medido cabe no orçamento? Os usuários conseguiram usar sem treinamento além do guia?
