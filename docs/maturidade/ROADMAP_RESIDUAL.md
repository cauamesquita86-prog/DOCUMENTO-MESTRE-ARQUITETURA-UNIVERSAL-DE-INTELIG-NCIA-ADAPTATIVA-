# Roadmap residual (2026-12-05)

| prioridade | item | estado | o que falta / bloqueio |
|---|---|---|---|
| P1 | teste funcional real de provedores | bloqueado | credencial do operador + conta sem faturamento confirmada (gratuidade nas páginas oficiais na data) |
| P1 | fila em banco servidor + 2 máquinas | não feito | PostgreSQL `SKIP LOCKED` atrás da mesma interface; teste com 2 hosts/containers |
| P2 | ativação do adaptive_audit | não ativado (decisão) | critérios em RELATORIO_ADAPTIVE_AUDIT.md |
| P2 | detector de referência divergente | aberto | dupla referência amostrada |
| P2 | políticas por empresa em configuração | aberto | arquivo de política por tenant |
| P2 | exportar métricas da plataforma (`platform/`) | aberto | `cost_state`, reservas, chamadas em andamento |
| P3 | reivindicação em lote na fila (> 4 k/s) | aberto | só se a demanda medida exigir |
| P3 | suavizar checkpoint do WAL | aberto | `wal_autocheckpoint` / checkpoint em segundo plano |
| P3 | traces distribuídos | aberto | OpenTelemetry opcional (dependência) |
| P3 | execução de horas | parcial | maior: 1 M episódios (~90 s) e 400 k tarefas (189 s) |

Resolvido nesta fase (com evidência): memória limitada e agregada; sessão HTTP limitada; CUSUM + auditoria sob
suspeita (ataque parcial tardio 1/10 → 7/10, 0 FP nos cenários do benchmark; ver RELATORIO_FASE_FINAL.md para alarmes falsos em ambiente não estacionário); fila durável entre processos com cerca, idempotência,
dead-letter e backpressure; métricas Prometheus; repetição segura e estado de custo; verificação real do erro de
autenticação em 3 provedores; demonstração B2B.
