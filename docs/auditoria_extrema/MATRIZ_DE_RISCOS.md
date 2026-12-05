# Matriz de riscos (2026-12-05)

| ID | risco | prob. | impacto | estado | mitigação / evidência |
|---|---|---|---|---|---|
| R-01 | custo negativo/zero vindo do `usage` do provedor contorna orçamento | média (endpoint configurável) | alto | **corrigido** | `usage_tokens`; `test_usage_integrity.py` |
| R-02 | juiz comprometido envenena o aprendizado | média | alto | mitigado em SIMULAÇÃO; não ativado em produção | `adaptive_audit` calibrado; RELATORIO_INTELIGENCIA_ADAPTATIVA.md |
| R-03 | alarmes falsos da quarentena com juiz honesto | alta (antes) | médio | **corrigido** (0/60 execuções) | regra posterior + agregação por domínio |
| R-04 | ataque parcial (50%) e tardio não detectado | média | médio | **aberto** (1/10 detectado) | exige mais auditoria ou outra estatística |
| R-05 | segredo do sorteio de auditoria vazado | baixa | alto | aberto (limite do método) | segredo por operador; documentado com teste |
| R-06 | referência de auditoria com erro gera alarme falso | média | médio | aberto | sem detecção de referência divergente |
| R-07 | memória de experiência cresce linearmente (~0,29 KB/episódio) | alta em uso longo | baixo-médio | aberto (documentado) | poda por tempo existe; falta poda por volume |
| R-08 | degradação com muitas categorias declaradas | – | médio | **corrigido** (11,4×) | `can_handle` indexado + teste diferencial |
| R-09 | SSRF/rebinding se coleta de rede for ligada | baixa | alto | mitigado e testado | `discovery/net.py`, 29 testes; rede desligada por padrão |
| R-10 | retry após timeout duplica cobrança no provedor | média | médio | aberto (limite das APIs) | contabilidade marca custo parcial/desconhecido |
| R-11 | escala entre máquinas | – | alto (se necessária) | **não implementado** | RELATORIO_ESCALABILIDADE.md |
| R-12 | p99 de 3 s com > 192 conexões simultâneas no servidor demo | baixa | baixo | aceito (limite de projeto) | fila 128 + teto 64 |
| R-13 | contratos de provedores não reverificados contra APIs reais nesta data | – | médio | aberto (sem credenciais/gasto autorizado) | MATRIZ_CONTRATOS_PROVEDORES.md |
