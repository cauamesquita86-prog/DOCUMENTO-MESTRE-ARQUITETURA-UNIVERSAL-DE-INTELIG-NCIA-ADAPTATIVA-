# Relatório de maturidade final (2026-12-05)

Branch `claude/ai-external-bridge` (PR #26). Estado inicial verificado: HEAD `e79d6be`, sincronizado, CI 45/45,
1289 testes. Estado final: **1325 passaram, 9 pulados**; ruff limpo; mutação 77/77 + 21/21; gitleaks histórico 0.
Custo: **zero** — nenhuma chamada que gere tokens, nenhum serviço pago, nenhum deploy.

Níveis: I = implementado; L = testado localmente; INT = testado em integração (processos reais); REAL = validado com
serviço real; DIST = validado em ambiente distribuído; PROD = em produção.

| Setor | Nota inicial | Nota final | Nível | Evidência | Limitação | Próximo critério |
|---|---|---|---|---|---|---|
| Arquitetura | Parcial | Excelente não comprovado | I, L, INT | fila durável, retenção, métricas sem dependências novas | várias máquinas | banco servidor + 2 hosts |
| Inteligência adaptativa | Excelente não comprovado | Excelente não comprovado | L (simulação) | significativo vs regras fixas em 7 cenários de feedback; perde em stationary (−0,0036) | nenhum modelo real | piloto com tráfego real |
| Roteamento | 10/10 em simulação | 10/10 em simulação | L | benchmark + mutação | idem | idem |
| Memória | Parcial | 10/10 comprovado (local) | I, L, INT | 1 M episódios, disco constante, SIGKILL na compactação | escritor único | partição por tenant |
| Segurança | 10/10 comprovado | 10/10 comprovado (estático + testes) | L | bandit sem achados novos, gitleaks 0, mutação | sem pentest externo | revisão externa |
| Integridade financeira | Excelente não comprovado | Excelente não comprovado | L, INT | repetição segura, `cost_state`, caos | sem conta real | conciliação com fatura real |
| Concorrência | Excelente não comprovado | 10/10 comprovado (1 máquina) | INT | processos + SIGKILL na fila, memória e store | 1 máquina | 2 hosts |
| Recuperação | Parcial | Excelente não comprovado | INT | lease/reentrega/dead-letter; compactação atômica | sem falha de disco real | – |
| Desempenho | Excelente não comprovado | Excelente não comprovado | L | tabelas reproduzíveis | hardware único | medir em produção |
| Eficiência | Parcial | Excelente não comprovado | L | retenção −4%, métricas −13% (opcional) | – | – |
| Observabilidade | Parcial | Excelente não comprovado | I, L | 12 perguntas → métricas; `/metrics` | sem traces distribuídos; plataforma não exportada | OpenTelemetry opcional |
| Provedores | Parcial | Parcial | REAL (só erro de autenticação) | 3 provedores reais; redação real | sem credencial; gratuidade não verificável | 1 chamada gratuita real por provedor |
| Discovery | Excelente não comprovado | Excelente não comprovado | L | 29 casos locais | nunca contra internet | autorização explícita |
| Escalabilidade | Bloqueado | Parcial | INT (1 máquina) | 4 processos, SIGKILL, 4,2 k/s | não distribuída | DIST |
| Testabilidade | 10/10 comprovado | 10/10 comprovado | L | 1325 testes, 98 mutantes mortos | – | – |
| Manutenibilidade | Excelente não comprovado | Excelente não comprovado | – | stdlib apenas; ruff limpo; interfaces pequenas | módulos grandes (`orchestrator.py`) | dividir orquestrador |
| Documentação | Excelente não comprovado | Excelente não comprovado | – | 12 relatórios com comandos | – | – |
| Prontidão operacional | Parcial | Parcial | – | limites, métricas, fila | sem PROD, sem provedor real funcional | piloto |
| Preparação comercial | Não testado | Parcial | L | demo B2B reproduzível com ganho medido em simulação | nenhum cliente/modelo real | piloto com dados sintéticos do cliente |

Nenhum setor recebeu 10/10 sem comprovação; "10/10" acima vale só no nível indicado.

## Avaliação comercial

Pronto para **demonstração técnica** com dados sintéticos e para um **piloto controlado** de uma máquina. Não pronto
para alegar ganho com modelos reais, escala distribuída ou operação em produção: faltam credencial e conta gratuita
confirmada para validar provedores, um banco servidor para várias máquinas e um piloto com tráfego real.

Detalhes: RELATORIO_MEMORIA_E_RETENCAO, RELATORIO_ADAPTIVE_AUDIT, RELATORIO_ESCALABILIDADE_DISTRIBUIDA,
RELATORIO_OBSERVABILIDADE, RELATORIO_PROVEDORES_REAIS, MATRIZ_CONTRATOS_PROVEDORES, RELATORIO_SEGURANCA_FINAL,
RELATORIO_DESEMPENHO_FINAL, MATRIZ_DE_RISCOS_ATUALIZADA, DEMONSTRACAO_B2B, ROADMAP_RESIDUAL.
