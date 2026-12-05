# Relatório da fase final — confiabilidade empresarial e preparação B2B (2026-12-05)

Branch `claude/ai-external-bridge` (PR #26). Todos os números abaixo vêm de execuções locais reproduzíveis cujos
comandos estão indicados; os arquivos JSON brutos estão em `docs/maturidade/`. Nenhuma chamada paga, nenhum provedor
real, nenhum dado real de empresa.

## 1. Mapa de integração

```
cliente HTTP ──► server.py (host/Origin/CSRF, limite de taxa, corpo, conexões; /api/live, /api/ready, /metrics)
                   │
                   ├─► platform/services.py (Maestro: contas = empresas, trials, orçamento, preços, MAVE, export/exclusão)
                   │       ├─► platform/store.py (SQLite; toda consulta filtrada por user_id)
                   │       └─► platform/orchestrator.py ─► platform/providers.py (HTTP aos provedores; reached_provider,
                   │               usage_tokens) — custo gravado com cost_state na MESMA transação da chamada
                   │
                   └─► coordinator.py (Coordinator: decisão por tarefa)
                           ├─► router (AdaptiveRouter: estatística por especialista e categoria)
                           ├─► feedback.py (VerifierTrust: Beta + CUSUM opcional + MAESTRO_CUSUM_KILL)
                           ├─► memory.py (ExperienceStore: episódios com cadeia de hash, retenção, compactação)
                           └─► observability.py (Metrics Prometheus, store_gauges, queue_gauges, peak_rss_mb)
workqueue.py (fila durável SQLite: lease com cerca, idempotência por chave, dead-letter, effect() no máximo uma vez)
bridge/core.py, bridge/multi.py (ponte para IAs externas: mesmas regras de custo e de repetição)
```

Fronteiras de confiança: o servidor é a única entrada de rede; isolamento de empresa = filtro `user_id` na plataforma
e `namespace` na memória; o juiz automático é tratado como não confiável (auditado contra referência).

## 2. Memória (`scripts/stress_memory.py`, resultados em `mem_*.json`)

| modo | episódios | RSS pico | disco | linhas | gravações/s | p50 | p95 | p99 | compactações (média/máx) | reabrir + verificar cadeia |
|---|---|---|---|---|---|---|---|---|---|---|
| limite 50 k | 10 k | 24 MB | 6,8 MB | 10 000 | ~11 200 | 32 µs | 67–88 µs | ~300 µs | 0 | 172 ms |
| limite 50 k | 100 k | 28,5 MB | 19,2 MB | 54 991 | 9 150 | 37 µs | 80 µs | 325 µs | 9 (15,6/20,5 ms) | 1,0 s |
| limite 50 k | 1 M | 33,1 MB | 20,9 MB | 54 811 | 11 037 | 28 µs | 62 µs | 201 µs | 189 (14,7/35,1 ms) | 0,98 s |
| sem limite | 1 M | 32,7 MB | 275,4 MB | 1 000 000 | 13 030 | 28 µs | 60 µs | 226 µs | 0 | **16,5 s** |

Integridade da cadeia e contagem total (1 000 000) conferidas após reabrir em todas as execuções. Leitura: com limite,
disco e tempo de recuperação ficam constantes; sem limite, a verificação completa na abertura cresce linearmente
(16,5 s em 1 M) — por isso o limite é o padrão recomendado.

**Defeitos encontrados e corrigidos nesta fase:**
* *Cadeia de hash bifurcava com vários processos* (d73c6a7): o último hash era lido fora da transação de escrita;
  dois processos encadeavam no mesmo anterior e `verify_chain()` acusava adulteração inexistente. Agora leitura e
  inserção ocorrem sob `BEGIN IMMEDIATE`. Teste com 8 processos sincronizados falhava antes e passa depois.
* *Corrida de migração* (d73c6a7): primeira abertura simultânea gerava `CorruptDatabase` falso; migração repetível.
* *Histórico do Coordinator sem limite* (a19c723): agora `max_history=100 000` por padrão.

Compactação multiprocesso: 8 processos, 4800 episódios, banco novo — contagem exata e cadeia íntegra.

## 3. Defesa adaptativa do juiz (`scripts/adversarial_eval.py --seeds 100`, `adversarial_eval.json`)

Seis políticas × 9 cenários × 100 sementes, mais dados insuficientes e ataque coordenado. Principais resultados:

* **Atacante que conhece a regra** (mente enquanto a posterior está confortável, volta a ser honesto perto do
  limiar): ~128 mentiras aceitas por 1000 auditorias em **todas** as políticas — igual a não ter defesa. Nenhuma
  política implementada resolve esse caso; a mitigação é auditoria aleatória com segredo e referência independente.
* **Alarmes falsos com juiz honesto não estacionário:** CUSUM h6 dispara em 63% das sementes (mudança legítima: 74%)
  contra 33% e 28% da posterior Beta sozinha. Estacionário: posterior 3%, h6 5%, h4 28%.
* **Atacante mimético (concordância 0,72):** atraso mediano posterior 171 auditorias, h6 83,5, h4 33.
* **Dados insuficientes:** 3 auditorias nunca detectam; 5 auditorias detectam em 95% das sementes.
* **Coordenado (3 de 8 categorias):** h6 mantém 47% das atacadas em quarentena no fim.

Decisões: o CUSUM continua **desligado por padrão em produção**; `suspect_frac=0.5` mantido apenas no benchmark
(reduzir aumenta alarmes falsos sem ganho contra o atacante consciente). Desligamento imediato sem reinício:
`MAESTRO_CUSUM_KILL=1` (lido a cada auditoria) ou `cusum_killed=True`; testado que a sequência de eventos fica idêntica
à da política só-Beta.

## 4. Fila (`workqueue.py`)

Distinção explícita: **entrega** é pelo menos uma vez; **execução** do handler pode repetir após queda;
**confirmação** (`ack` com cerca de lease) é registrada uma vez; **efeito externo** só tem garantia se passar por
`queue.effect(lease, nome, fn)`: concluído → resultado gravado é devolvido sem repetir; iniciado e não confirmado →
`EffectUncertain` e a tarefa vai para dead-letter (decisão humana), nunca repetição cega. Não há "exactly-once" de
execução e o documento não afirma isso. Testado com `os._exit(9)` real no meio do efeito. PostgreSQL: não
implementado; a fila depende de SQLite em disco local (um host).

## 5. Observabilidade

`/metrics` **nunca funcionou antes desta fase** (estava atrás do filtro `/api/` e devolvia 404, embora documentado);
corrigido em 68ee226 com teste HTTP real. Novos: `/api/live`, `/api/ready` (503 sem vaga de conexão ou cenário),
`maestro_rejected_connections`, `maestro_queue_expired_leases`, `maestro_queue_uncertain_effects`. Nada de conteúdo de
tarefa, sessão ou credencial é exportado (teste verifica ausência de marcadores).

## 6. Provedores e integridade financeira

Regra única em `providers.reached_provider(exc)`: timeout, 500/502/504, fluxo interrompido, resposta não-JSON/grande
demais/formato inesperado/vazia e reset de conexão após envio ⇒ a requisição **pode ter sido cobrada**:
`cost_state='possibly_billed'`, custo gravado = estimativa (nunca zero), **sem repetição**. Recusa de conexão, DNS e
4xx de validação ⇒ `not_executed`, custo 0. Tokens inválidos (negativo, NaN, inf, texto, bool, > 10⁸) ⇒ custo
desconhecido, nunca negativo. `cost_state` é gravado no mesmo INSERT (não existe linha de chamada sem estado; teste
dedicado); chamadas órfãs reconciliadas como `possibly_billed`. Mesmas regras na ponte (`RunResult.cost_state`,
`Step.cost_state`). Nenhuma chamada real a provedor foi feita.

## 7. Segurança e isolamento empresarial

* Sonda HTTP entre empresas em **todas** as rotas com ID (GET e POST) usando IDs de A e vizinhos, sobrescrita de
  workflow com ID de A, listas e export sem marcadores de A — também com A trabalhando em paralelo e após reinício
  do servidor; namespaces da memória isolados após compactação e reinício.
* Exclusão de conta: nenhuma linha residual em nenhuma tabela com `user_id`, e diretórios de workspace MAVE apagados
  (antes ficavam no disco — corrigido em 2bb007a). Export agora inclui planos, execuções, orçamento, preços,
  preferências, avaliações e MAVE (somente nomes de segredos, nunca valores).
* Bandit: 10 achados médios, todos analisados e benignos (8 × B608 nomes fixos de tabela; 2 × B104 comparação com
  "0.0.0.0"). Gitleaks: histórico sem vazamentos; árvore só acusa `__pycache__` (ignorado pelo git).

## 8. Desempenho

Orquestração p50 ~0,2 ms. Gravação de memória ~11–13 mil episódios/s por processo; a correção da cadeia
(`BEGIN IMMEDIATE`) não mostrou perda mensurável (11 402 → 11 037/s com limite, dentro do ruído; sem limite 11 821 →
13 030/s). Compactação média 14–25 ms a cada ~5 000 episódios.

## 9. Compatibilidade

Imports Unix-only removidos do nível de módulo; `tests/test_portability_guard.py` impede regressão. CI cobre Linux,
Windows, macOS Intel; macOS arm64 roda só no evento `pull_request` (ver relatório final para o estado das execuções).

## 10. Testes de falhas

SIGKILL/`os._exit` real durante compactação contínua, durante efeito externo e durante worker; queda de worker com
reentrega (demo: 142 reentregas, 0 dead-letter); reinício com memória e fila reabertas do disco; corrida de migração;
8 escritores simultâneos.

## 11. Preparação para licenciamento B2B

| item | estado | observação |
|---|---|---|
| empresas (tenants) | implementado | tenant = conta; isolamento por `user_id`; sem organização com vários usuários |
| limites | implementado | orçamento, teto global, limite de taxa, conexões, corpo, fila com backpressure |
| trial | implementado | expiração 5–120 min, limite de operações, rotas permitidas, purga |
| exportação | implementado e testado | completa para dados do tenant; sem valores de segredos |
| exclusão | implementado e testado | sem resíduo em banco e disco (MAVE) |
| separação de ambientes | parcial | por diretório de dados e variáveis; sem perfis dev/homolog/prod formais |
| cobrança automática | não implementado | fora do escopo por decisão; nada cobra o cliente |
| SSO, SLA, contrato, DPA | não implementado | dependem de decisão comercial e jurídica |

## 12. Limitações

Um host (SQLite); sem escala horizontal; sem PostgreSQL; nenhuma medição com modelos ou clientes reais; atacante que
conhece a regra de liberação não é contido; com pouco volume, ambiente estável, falhas técnicas ou orçamento apertado o
Maestro perde para regras fixas (demonstração B2B).

## 13. Roadmap

1. Auditoria aleatória com segredo e referência independente (atacante consciente da política).
2. Backend PostgreSQL para fila e plataforma (vários hosts).
3. Piloto com provedor real em conta de teste com teto financeiro autorizado pelo responsável.
4. Organização com vários usuários, papéis e SSO.
5. Perfis formais de ambiente e rotação de chaves.
