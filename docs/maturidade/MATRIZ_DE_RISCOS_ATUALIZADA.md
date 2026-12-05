# Matriz de riscos atualizada (2026-12-05)

| id | risco | estado anterior | estado atual | evidência |
|---|---|---|---|---|
| R-01 | custo negativo/NaN via `usage` | corrigido | corrigido | `test_usage_integrity.py` |
| R-02 | juiz comprometido envenena o aprendizado | mitigado (simulação) | mitigado melhor (simulação); não ativado | RELATORIO_ADAPTIVE_AUDIT.md |
| R-03 | alarmes falsos com juiz honesto | corrigido | reduzido: 0 FP só nos 7 cenários do benchmark (10 sementes); com juiz honesto NÃO estacionário o CUSUM h6 alarma em 63% das sementes (100 sementes, `adversarial_eval.json`) — por isso o CUSUM fica desligado em produção | idem |
| R-04 | ataque parcial/tardio não detectado | aberto (1/10) | **reduzido** (7/10; atrasos ~metade) | CUSUM + auditoria sob suspeita |
| R-05 | segredo do sorteio vazado | aberto | aberto (limite do método) | teste documentado |
| R-06 | referência com erro gera alarme falso | aberto | aberto | sem detector de referência divergente |
| R-07 | memória cresce sem limite | aberto | **corrigido** (limite + agregação; disco 20,9 MB em 1 M) | RELATORIO_MEMORIA_E_RETENCAO.md |
| R-08 | degradação com muitas categorias | corrigido | corrigido | auditoria anterior |
| R-09 | SSRF se coleta de rede ligada | mitigado | mitigado (rede desligada por padrão; 29 testes) | `test_discovery_net.py` |
| R-10 | retry após timeout duplica cobrança | aberto | **corrigido**: timeout/502/504 não são repetidos; custo "possibly_billed" com estimativa | testes de plataforma e bridge |
| R-11 | escala entre máquinas | não implementado | **parcial**: fila durável entre processos implementada e testada; várias máquinas não | RELATORIO_ESCALABILIDADE_DISTRIBUIDA.md |
| R-12 | p99 3 s com > 192 conexões no servidor demo | aceito | aceito | não reavaliado nesta fase |
| R-13 | contratos não verificados contra APIs reais | aberto | **parcial**: erro de autenticação verificado em 3 provedores; funcional bloqueado por credencial | RELATORIO_PROVEDORES_REAIS.md |
| R-14 | sessão HTTP com memória `:memory:` sem limite | – (novo) | **corrigido** (2000 episódios/eventos por sessão) | `server.py` |
| R-15 | atacante que mente pouco (≈2%) não é detectado | – (novo, medido) | aceito/documentado | `test_mimicking_attacker_bound_is_documented` |
| R-16 | teto da fila ~4,2 k tarefas/s (escritor único) | – (novo, medido) | aceito para 1 máquina | `stress_queue.py` |
| R-17 | picos de ~1 s no checkpoint do WAL | – (novo, medido) | aberto (baixo) | `stress_memory.py` |
| R-18 | gratuidade dos provedores não verificável neste ambiente | – | aberto | páginas oficiais inacessíveis |
| R-20 | juiz que conhece a regra de liberação | novo (fase final) | aberto: ~128 mentiras aceitas/1000 auditorias em todas as políticas | auditoria aleatória com segredo |
| R-21 | cadeia de hash bifurcava com vários processos | novo (fase final) | corrigido (d73c6a7), teste com 8 processos | — |
| R-22 | `/metrics` documentado mas inacessível (404) | novo (fase final) | corrigido (68ee226), teste HTTP | — |
| R-23 | falha após envio gravada como custo zero | novo (fase final) | corrigido (314e525) | — |
| R-24 | exclusão de conta deixava arquivos MAVE no disco | novo (fase final) | corrigido (2bb007a) | — |
