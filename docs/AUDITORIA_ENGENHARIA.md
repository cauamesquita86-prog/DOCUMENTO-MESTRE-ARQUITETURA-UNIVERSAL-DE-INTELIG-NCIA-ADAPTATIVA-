# Auditoria de engenharia — 2026-11-28 (pós-integração na `main`)

Ponto de partida: `main` em `77b8743`. Cada achado foi **reproduzido** por um script ou teste antes de ser classificado.

* P0: crítico.
* P1: alto.
* P2: moderado.
* P3: baixo.
* P4: melhoria opcional.

## Corrigidos nesta auditoria (com teste de regressão)

| ID | Prio. | Achado | Reprodução | Correção | Teste |
|---|---|---|---|---|---|
| F1 | **P1** | Verificador que lança exceção derrubava o núcleo, quebrando a garantia de isolamento de falhas | `verifier=lambda t, v: 1/0` → `ZeroDivisionError` saía de `Coordinator.run` | Verificador isolado: a exceção vira evento `verifier_error` e "sem veredito" | `test_regression_f1_…` |
| F2 | P2 | Comparador de avaliação com defeito derrubava o núcleo | `Evaluator({"x": lambda v, e: 1/0})` | Avaliação isolada: evento `evaluator_error` | `test_regression_f2_…` |
| F3 | P2 | `policy_utilities()` deixava o roteador do chamador permanentemente guloso, desligando a exploração | `greedy` False → True após a chamada | Valor original restaurado em `finally` | `test_regression_f3_…` |
| F4 | P3 | A verificação prévia do orçamento ignorava `verifier_cost`; o orçamento podia ser excedido | orçamento 2,6 → gasto 3,0 | Estimativa por chamada inclui o custo do verificador | `test_regression_f4_…` |
| F5 | P3 | Snapshot não guardava o estado do RNG; roteador restaurado não reproduzia as escolhas | escolhas diferentes após `load_state_dict` | `rng_state` no snapshot (opcional, para compatibilidade com v0.2.0) | `test_regression_f5_…` |
| F6 | P3 | Timeout de rede no adaptador HTTP podia ser classificado como `error`, e não `timeout` | `BackendError` genérico | `BackendTimeout` (subclasse de `TimeoutError`) | `test_regression_http_timeout_…` |
| F7 | P3 | `ExperienceStore.failures()` carregava todos os episódios em memória | leitura completa da tabela | Filtro e limite no SQL | `test_failures_query_is_filtered_in_sql` |
| F8 | P4 | Sem observabilidade além da lista `events` | — | Eventos também vão para `logging.getLogger("maestro")` | `test_events_are_logged` |

**Impacto no benchmark (F4):** só a combinação *cascata × cenário `budget`* mudou, porque é a única que usa verificador com orçamento. O custo total passou de 449,65 para 449,63 e a utilidade mudou na 6ª casa decimal. Nenhuma conclusão mudou. Os resultados versionados foram regenerados.

## Consolidação v0.3.0 (mesma data, segunda rodada)

Problemas arquiteturais da rodada anterior, agora tratados, com evidência:

| Prio. | Problema | Solução | Evidência |
|---|---|---|---|
| P1 | Especialistas no mesmo processo; timeout não interrompia | `IsolatedSpecialist`: processo dedicado (spawn), JSON, terminate → kill, reinício com limite | `tests/test_isolation.py` (14, processos reais); timeout de 0,5 s encerra em 0,502 s (`scripts/perf.py`) |
| P2 | Núcleo não era seguro para várias threads | `RLock` no estado compartilhado, reserva atômica de orçamento, locks no roteador, breaker e conhecimento; especialistas fora do lock | `tests/test_concurrency.py` (10); o orçamento excedia 50 → 79 no código anterior |
| P2 | Page-Hinkley: alarmes falsos com especialistas ruidosos | δ e λ escalados pela variância da linha de base, ajustados em sementes de validação | `benchmarks/results/DETECTOR.md`: pior caso 10,9 → 0,29 por 1000 |
| P2 | Cadeia de hash: falso alarme de adulteração com custos inteiros | Normalização de tipos no digest | `test_regression_integer_costs_do_not_break_hash_chain` |
| P3 | Detector com NaN parava de funcionar silenciosamente | Dados ausentes ignorados | `test_regression_missing_data_ignored` |
| P3 | `check_integrity()` lançava exceção em banco danificado | Relata o dano em vez de lançar; `CorruptDatabase` na abertura | `tests/test_persistence.py` |
| P3 | Biblioteca imprimia avisos no stderr sem logging configurado | `NullHandler` | `test_demo_runs_real_failures_and_is_quiet_on_stderr` |
| P4 | Memória: um fsync por episódio | WAL + `synchronous=NORMAL` (opção `durable=True`) | 3 982 → 14 651 episódios/s |

**Custos e regressões medidos:**

* Isolamento: ~93 µs por chamada (p99 141 µs), contra 5,6 µs em processo; inicialização de 77 ms.
* Núcleo com 1 thread: 25 326 → 25 050 tarefas/s (−1%).
* Com 8 threads e especialistas Python puros: 6 071 tarefas/s, menos que com 1 thread (GIL + disputa de lock).
* Detector: o `adaptive_cd` perde utilidade em `recovery` (−0,008) e `noisy_feedback` (−0,010); a significância contra as regras em `recovery` foi perdida.

## Abertos (documentados; correção exige mudança de arquitetura ou de contrato)

| Prio. | Achado | Por que não foi corrigido agora | Fase do roadmap |
|---|---|---|---|
| P2 | Especialistas **não isolados** (`FunctionSpecialist`, `ToolSpecialist`, `LLMSpecialist` usados diretamente) continuam no processo do núcleo, com timeout por thread que não interrompe | O isolamento é opt-in (custo de ~90 µs e exigência de JSON); usar `IsolatedSpecialist` para código não confiável | Fase 2 |
| P2 | Isolamento sem sandbox de sistema: o processo filho tem as permissões do usuário (arquivos, rede) | Exige contêiner, seccomp ou usuário dedicado; fora do escopo de uma biblioteca | Fase 5 |
| P3 | Uma instância de `IsolatedSpecialist` atende uma chamada por vez | Pool de processos é a próxima etapa | Fase 4 |
| P3 | Detector mais lento para mudanças em especialistas ruidosos (atraso mediano 8 → 21 obs.) | Troca deliberada por menos alarmes falsos | Fase 1 |
| P3 | Memória grava um commit por episódio (~280/s medidos no Windows) | Precisa de API de lote com semântica de cadeia de hash definida | Fase 4 |
| P3 | `run_with_timeout` cria uma thread por chamada quando há timeout | Custo baixo na escala atual | Fase 4 |
| P3 | Domínio declarado é o único critério de capacidade (sem verificação semântica) | Decisão de projeto; exige decomposição e interpretação de tarefas | Fase 2 |
| P4 | Métricas não exportadas em formato padrão (Prometheus/OpenTelemetry) | Adicionaria dependência; hoje há `logging` e `events` | Fase 5 |

## Avaliação geral

* **Arquitetura:** separação clara entre contratos (`Specialist`, `Router`, `Evaluator`) e núcleo. O núcleo não conhece fornecedores.
* **Acoplamento:** `benchmark.py` e `demo.py` dependem do núcleo, nunca o contrário.
* **Persistência:** SQLite com migração versionada, cadeia de hash, WAL e lock. Adequada para um processo; não é um banco compartilhado entre servidores.
* **Testabilidade:** 114 testes; cobertura de 90% medida na CI.
* **Compatibilidade:** CI em Linux, Windows e macOS, com Python de 3.10 a 3.13.
* **Prontidão para produção: NÃO.** Isolamento e concorrência agora existem e são testados, mas ainda faltam validação com modelos reais, sandbox de sistema, testes de longa duração (dias) e operação monitorada.


---

## v0.5 — auditoria adversarial (2026-11-28)

Ponto de partida: `main` em `b3dda37` (v0.4.0, PR #4 integrado, CI verde). Método: ataque direto ao sistema em execução
(conexões ociosas em massa, chamadas simultâneas, SIGKILL do pai, entradas hostis), testes de propriedade e
teste de mutação. Cada item abaixo foi **reproduzido antes** da correção e tem teste de regressão.

| # | Sev. | Defeito | Evidência (antes) | Causa raiz | Correção | Teste |
|---|---|---|---|---|---|---|
| A1 | P1 | Processo filho órfão a 100% de CPU | pai morto com SIGKILL durante chamada travada → filho vivo, `ps` 99% CPU | o filho só percebia o fim do pai ao voltar a ler o canal, o que nunca acontecia num laço infinito | thread vigia no filho espera o *sentinel* do pai e encerra (`os._exit(70)`) | `test_16_child_dies_when_parent_is_killed_mid_call` |
| A2 | P1 | Timeout não respeitado com chamadas simultâneas ao mesmo especialista | 3 chamadas com prazo 0,5 s terminaram em 0,50 / 1,09 / 1,68 s | a espera pelo lock do processo não tinha prazo | o prazo cobre a fila; quem não consegue a vez levanta `WorkerBusy` (classe `busy`, não abre circuito nem ensina qualidade 0; o núcleo tenta outro) | `test_15`, `test_17` |
| A3 | P1 | Conexões ociosas prendiam threads para sempre (slowloris) | 300 conexões incompletas → 302 threads no servidor | `http.server` sem timeout por conexão e sem teto de threads | timeout de 10 s por conexão e teto de 64 conexões simultâneas (excedentes fechadas na hora) | `test_regression_idle_connections_are_closed_and_capped` |
| A4 | P2 | GET sem cookie criava sessão: um cliente despejava as sessões de todos | `/api/metrics` sem cookie → nova sessão a cada chamada; teto global de 200 | leitura com efeito colateral | leituras nunca criam sessão; cota de 20 sessões por cliente (IP) | `test_regression_get_without_cookie...`, `test_regression_one_client_cannot_evict_everyone` |
| A5 | P3 | Erros do próprio `http.server` (ex.: PUT) saíam em HTML sem CSP nem demais cabeçalhos | `PUT /api/task` → 501 `text/html`, sem CSP | `send_error` padrão | `send_error` sobrescrito: JSON + cabeçalhos de segurança | `test_regression_protocol_errors_are_json...` |
| A6 | P2 | Histórico ilimitado no `Coordinator` (decisões e eventos) em processos longos | crescimento linear da memória por tarefa | listas sem limite | parâmetro opcional `max_history` (padrão: sem limite, compatível); a vitrine usa 500 | coberto pelos testes de servidor |
| A7 | P2 | Interface quebrava na primeira visita após A4 e sem mensagem quando o servidor caía | `integrity` nula → erro de JS; `fetch` rejeitado sem tratamento | — | estado vazio explicado; erro de rede amigável; botão desabilitado durante execução; código de requisição nas mensagens de erro | `test_ui_renders_hostile_input...` |

Efeito colateral encontrado e corrigido durante a própria auditoria: a primeira versão da cota de sessões (5 por IP)
fazia 20 visitantes atrás do mesmo NAT perderem sessões na medição de carga; a cota passou a 20.

Não confirmados como defeito (investigados): XSS na interface (a interface só usa `textContent`; teste com payload
hostil confirma); JSON profundamente aninhado (rejeitado com 400); expressões com 190 níveis de parênteses (resolvidas);
roteador de regra fixa que repete o mesmo especialista (comportamento intencional da estratégia "modelo único",
limitado por `max_attempts`).

### Prevenção permanente adicionada

* **Testes de propriedade** (`tests/test_properties.py`, 550 casos gerados com semente): o roteador sempre escolhe um
  candidato e mantém utilidades finitas sob entradas NaN/∞; o núcleo respeita `max_attempts` e não repete especialista
  enquanto houver elegível não tentado; máquina de estados do circuit breaker.
* **Fuzz da API** (40 corpos aleatórios/malformados por execução): nunca 500, nunca vaza caminho ou pilha.
* **Teste de mutação dirigido** (`scripts/mutation_check.py`, também na CI): 14 defeitos plausíveis inseridos nos
  controles críticos; a primeira execução na CI deixou viva a mutação "fila sem prazo": ela removia só uma das duas barreiras
  (a espera com prazo) e a outra (o prazo restante) ainda produzia `WorkerBusy` — mutante quase equivalente.
  O mutante passou a reproduzir o defeito original completo (sem as duas barreiras); depois disso, 14/14 em 3
  execuções locais seguidas. O resultado da CI vale como fonte final.
* **CI:** cobertura mínima de 80% (medida: 85%), instalação limpa por *wheel* fora do repositório em Linux/Windows/macOS,
  CodeQL (Python e JavaScript), Dependabot (pip, GitHub Actions, Docker).
