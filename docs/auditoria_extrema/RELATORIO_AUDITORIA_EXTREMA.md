# Relatório executivo — Operação Maestro: auditoria extrema (2026-12-05)

Branch `claude/ai-external-bridge`. Tudo abaixo foi medido nesta data neste ambiente (Linux, Python 3.13, 4 CPUs) salvo
indicação. Nada foi implantado, nenhuma API paga foi chamada, nenhuma credencial foi usada, nenhuma coleta de rede foi
ativada. "SIMULADO" = especialistas, juízes e provedores sintéticos.

## A. Estado inicial
HEAD 740744a, sincronizado com a origem; 1241 testes passando / 9 pulados; cobertura 88%; CI verde (45 verificações).

## B. Inventário
Núcleo `src/maestro` (roteamento, coordenador, benchmark, feedback, especialistas), plataforma (`platform/`: orquestrador,
store SQLite, provedores, vault), Discovery, AI bridge, servidor HTTP. 58 arquivos de teste. Matriz completa em
MATRIZ_DE_TESTES_E_COBERTURA.md.

## C. Bugs reais encontrados e corrigidos
1. **SEC-1..3 — custo via `usage` do provedor** (`platform/orchestrator.py`): tokens negativos geravam custo negativo
   (reproduzido: −999999,995 USD, contornando o orçamento); NaN causava `IntegrityError`; `usage` ausente registrava
   custo 0. Corrigido com `usage_tokens()` (rejeita bool, não inteiro, não finito, fora de 0..1e8) e cobrança pela
   estimativa quando o uso é inválido/ausente. Teste: `test_usage_integrity.py`.
2. **Alarmes falsos do `adaptive_audit`**: 12,19 quarentenas/1000 auditorias com juiz honesto de 90% → 0,01 (calibração
   sintética, 200 sementes); no benchmark completo, 96 → 0.
3. **Desempenho de `can_handle`** com 4096 categorias: 104 → 1181 tarefas/s (índice com invalidação).

## D. Testes extremos
Propriedade, fuzz, diferencial (CDF Beta; `can_handle`), concorrência, caos com SIGKILL entre processos, injeção de
falhas (cenário integrado), adversarial (5 ataques + atacante que conhece o segredo), mutação 67/67 + 21/21.
Suíte final: **1289 passaram, 9 pulados**.

## E. Teste de estresse (RELATORIO_STRESS_TESTING.md)
Primeiro limite real: servidor HTTP ~900 req/s; p99 3 s com 256 clientes (fila de 128 conexões). Núcleo: heap estável;
RSS linear pela memória de experiência (~0,29 KB/episódio, 141 MB em 400 k tarefas). Gargalo de categorias corrigido.

## F. Núcleo adaptativo / G. adaptive_audit (RELATORIO_INTELIGENCIA_ADAPTATIVA.md)
Regra de quarentena trocada de "média < limiar" para evidência posterior P(acerto < 0,7) ≥ 0,95, com agregação por
domínio e 20% de auditoria. Vence adaptive_cd com significância (Holm) nos 4 ataques e no integrado; vence regras fixas
em todos os cenários de feedback; **perde** para regras fixas em stationary (−0,0036) e para a cascata com juiz
honesto (0,765 × 0,789). Ataque parcial e tardio detectado só em 1/10. **Não ativado em produção**; critérios de
ativação no relatório (§5).

## H. Integridade financeira e transacional
Store com 4 processos × 6 rodadas sob SIGKILL: `integrity_check` ok, pares chamada+reserva atômicos, `nusd` coerente,
nenhuma transação confirmada perdida (`test_store_chaos.py`).

## I. Segurança (RELATORIO_SEGURANCA.md)
bandit: 10 achados médios, todos falsos positivos analisados; pip-audit: sem dependências de execução; gitleaks:
árvore de trabalho só com token de teste em `__pycache__` ignorado, histórico (144 commits) 0 achados. Nenhum segredo
impresso.

## J. Contratos de provedores (MATRIZ_CONTRATOS_PROVEDORES.md)
Tabela por provedor com fonte e data; validados só contra respostas simuladas. Autenticação de Gemini/Azure corrigida
na matriz a partir do código.

## K. Discovery com rede
`discovery/net.py`: desligado por padrão; liga só com `MAESTRO_DISCOVERY_NETWORK=1` + allowlist. Bloqueia SSRF (IPs
privados/reservados, inclusive ::ffff:), redirecionamentos, credenciais na URL, respostas grandes (com e sem
Content-Length), tipo não-JSON; conexão fixada no IP resolvido; proveniência com SHA-256/ETag. 29 casos de teste, só
contra servidor local; teste prova que o modo offline não abre conexões.

## L. Escalabilidade (RELATORIO_ESCALABILIDADE.md)
Multi-processo na mesma máquina: funcional e testado. Várias máquinas: **não implementado, não comprovado**; arquitetura
de referência apenas projetada.

## M. Desempenho (RELATORIO_DESEMPENHO.md)
Linha de base → perfil → correção → remedição: `can_handle` 11,4× mais rápido no pior caso; sem regressão no resto.

## N. Observabilidade
Parcial: eventos `verifier_quarantine/release` agora trazem chave (categoria ou domínio) e `task_category`. Sem
exportação de métricas nem alarmes — não feito.

## O. Mutação
67/67 no núcleo (12 novos, incluindo "juiz em quarentena ensina", morto por teste com roteador espião) e 21/21 no bridge.
Mutante "sem limite de tamanho" sobrevivia; morto com teste sem Content-Length.

## P. Longa duração e falhas combinadas
Maior execução: 189 s / 400 k tarefas. Cenário `combined_failures` (falhas + deriva + indisponibilidade + 2 ataques):
adaptive_audit 0,702 é o melhor não-oráculo.

## Q. Pendências resolvidas
Ver ROADMAP_PENDENCIAS_RESIDUAIS.md: custo inválido, alarmes falsos, gargalo de categorias, conectores de rede, mutante
sobrevivente, caos transacional, cenário integrado — com evidência. As demais permanecem abertas ou bloqueadas.

## R. Riscos
MATRIZ_DE_RISCOS.md (R-01..R-13): 3 corrigidos, 2 mitigados, demais abertos com motivo.

## S. Limitações do ambiente
Python 3.11 local sem `_cffi_backend` (cryptography) e 3.12 sem pytest: rodados 78 testes novos em 3.11; a CI cobre
3.10–3.13 em três sistemas.

## T. Placar por setor

| Setor | Nota inicial | Nota final | Evidência | Pendência |
|---|---|---|---|---|
| Roteamento adaptativo (simulado) | Excelente não comprovado | 10/10 comprovado (em simulação) | benchmark 10 sementes + Holm; mutação | validação com modelos reais |
| Defesa contra juiz comprometido | Parcial | Excelente não comprovado | 0 FP, vitórias significativas | ataque parcial tardio; ativação; juiz real |
| Integridade financeira/transacional | Parcial | Excelente não comprovado | SEC-1..3 corrigidos; caos SIGKILL | retry após timeout (limite das APIs) |
| Segurança estática/segredos | Excelente não comprovado | 10/10 comprovado | bandit, pip-audit, gitleaks histórico | – |
| Discovery com rede | Não testado | Excelente não comprovado | 29 casos locais | nunca usado contra internet (proibido) |
| Contratos de provedores | Parcial | Parcial | mocks + fontes datadas | verificação real bloqueada |
| Desempenho | Parcial | Excelente não comprovado | 11,4× no gargalo | perfis em hardware de produção |
| Estresse | Não testado | Parcial | limites medidos | memória por volume; execução de horas |
| Escala distribuída | Não testado | Bloqueado | só projeto | implementação |
| Observabilidade | Parcial | Parcial | eventos com chave | métricas/alarmes |
| Testes/mutação | Excelente não comprovado | 10/10 comprovado | 1289 testes, 88/88 mutantes | – |

## U. Próximos bloqueios reais
1. Validar contratos e juiz contra APIs reais — exige credenciais e autorização de gasto explícitas.
2. Escala entre máquinas — exige implementação (fila, workers, banco servidor).
3. Detecção de ataque parcial/tardio — pesquisar teste sequencial (CUSUM) e medir FP.
4. Poda por volume da memória de experiência.
