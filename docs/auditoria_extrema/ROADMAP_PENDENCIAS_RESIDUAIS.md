# Pendências residuais (2026-12-05)

Só entra como "resolvida" o que tem implementação e evidência. Ordem por prioridade.

| prioridade | pendência | estado | o que falta / bloqueio |
|---|---|---|---|
| P1 | Escala distribuída (fila, workers, idempotência, banco servidor) | não implementado | projeto e implementação; teste com ≥ 2 instâncias reais (RELATORIO_ESCALABILIDADE.md) |
| P1 | Validação de contratos contra APIs reais | bloqueado | credenciais e autorização explícita de gasto (proibido nesta missão) |
| P2 | Detecção de ataque parcial/tardio pelo `adaptive_audit` | aberto | testar CUSUM/teste sequencial sobre concordância; medir FP |
| P2 | Ativação do `adaptive_audit` na plataforma | não ativado (por decisão) | critérios em RELATORIO_INTELIGENCIA_ADAPTATIVA.md §5 |
| P2 | Poda por volume da memória de experiência | aberto | limite configurável + teste de crescimento |
| P2 | Simulação de workers (duplicação, atraso, fora de ordem) | não feito | depende do desenho distribuído |
| P3 | Execução de longa duração (horas) | parcial | maior execução: 189 s / 400 k tarefas |
| P3 | Detector de referência divergente | aberto | auditar a própria referência (dupla referência amostrada) |

Resolvidas nesta auditoria (com evidência): custo via `usage` inválido/ausente (R-01, SEC-1..3); alarmes falsos do
juiz (R-03); gargalo de categorias (R-08); conectores Discovery com rede desligada por padrão (R-09); mutante
sobrevivente "juiz em quarentena ensina" (morto por teste dedicado); caos transacional com SIGKILL; cenário integrado.
