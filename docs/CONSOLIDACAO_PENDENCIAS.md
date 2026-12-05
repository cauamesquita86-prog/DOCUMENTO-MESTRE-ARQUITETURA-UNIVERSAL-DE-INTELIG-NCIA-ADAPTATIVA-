# Consolidação de pendências — registro permanente (PR #26, `claude/ai-external-bridge`)

Última revisão: 2026-12-05 (§0 traz a operação de eliminação; §1 é o registro anterior, mantido). Estados permitidos: **RESOLVIDA**, **PARCIAL**, **BLOQUEADA**, **NÃO INICIADA**.
Nenhum item sai desta tabela sem evidência; itens encerrados permanecem com o estado e a evidência.

Limitação de rastreabilidade: os prompts anteriores a esta sessão só estão disponíveis como resumo da conversa e
como commits/documentos do repositório; nada aqui afirma exame de material além disso.

## 0. Operação de eliminação de pendências (2026-12-05, commits locais `6525343`…)

Estados desta seção: NÃO INVESTIGADA · IDENTIFICADA · EM CORREÇÃO · IMPLEMENTADA · VALIDADA LOCALMENTE · VALIDADA POR
CONTRATO · VALIDADA EM AMBIENTE REAL · VALIDADA EM INTEGRAÇÃO · RESOLVIDA · BLOQUEADA POR DEPENDÊNCIA EXTERNA.
"VALIDADA EM INTEGRAÇÃO" aqui significa integração entre módulos do próprio sistema contra provedores SIMULADOS.
Nenhum item foi validado em ambiente real (nenhuma chamada a provedor foi feita).

| ID | Componente | Problema | Correção | Testes | Evidências | Estado | Pendências / critério de encerramento |
|---|---|---|---|---|---|---|---|
| N-01 | `adapters.py` (núcleo) | enviava `max_tokens` + `temperature` à API oficial da OpenAI | `dialect` (auto: host `api.openai.com` → contrato oficial; demais → compatível); corpo vindo de `openai_contract` | 13 em `test_adapters.py` (fio real em localhost) | 3 mutantes mortos | VALIDADA POR CONTRATO | real: 1 chamada autorizada (mesma de P-01) |
| N-02 | plataforma × núcleo | `AdaptiveRouter` não era usado pela plataforma | `platform/adaptive.py` + `strategy: "adaptive"` em `Maestro.run`, workflows, planos e `/api/route`; schema v8 `run_categories` | 11 em `test_platform_adaptive.py` | 4 mutantes mortos (etapas contaminadas, circuito, ordem, exclusões) | VALIDADA EM INTEGRAÇÃO | real: notas de usuários sobre respostas de modelos reais |
| N-03 | clientes HTTP | três formas do corpo `/chat/completions` divergiam | `maestro/openai_contract.py` é a fonte única do corpo para `adapters`, `providers` (inclui Azure) e `bridge`; transportes mantidos separados de propósito (cada um com seu tratamento de erros, streaming e cancelamento; `azure.py` fala com a API de gerenciamento, não com o chat) | `test_all_three_clients_share_one_contract` + suítes existentes | — | VALIDADA LOCALMENTE | — |
| N-04 | descoberta | motor isolado | `Maestro.discovery_ingest/findings`, `GET/POST /api/discovery`, ferramentas MACS `descoberta.*` (negadas por padrão), SQLite por usuário apagado com a conta, auditoria | 9 em `test_discovery_integration.py` | — | VALIDADA EM INTEGRAÇÃO | fonte pública em rede: decisão do usuário (P-07) |
| N-05 | documentação | termos científicos além do código | `ARQUITETURA.md` (integração e o que não existe), `MAVE.md` ("causa provável", não inferência causal), `EQUIPES.md`, `MOTOR_DESCOBERTA.md` | — | revisão de todas as ocorrências de "causal", "esquecimento catastrófico", "aprendizado contínuo" | RESOLVIDA | — |
| N-06 | armazenamento | SQLite com conexão serializada | medido com `scripts/store_load.py`; replay adaptativo limitado a 5000 notas | `test_replay_cost_is_bounded` | ver §0.1 | VALIDADA LOCALMENTE | migração de banco não recomendada para o uso atual (§0.1) |
| N-07 | MAVE | `integrity()` aceitava qualquer saída com o marcador de truncamento (forjável pelo projeto ou por adulteração); conferência do relatório não checava hash | hash do trecho guardado (`shown_sha256`); trecho truncado sem esse hash é recusado; relatório confere integridade | 2 em `test_mave.py` | 1 mutante morto | VALIDADA LOCALMENTE | relatórios antigos (sem `shown_sha256`) com saída truncada passam a ser "não verificáveis" |
| N-08 | CLI | `python -m maestro bench --seeds 3` falhava ("unrecognized arguments") | `bench` repassa o restante a `maestro-bench` antes do argparse | `test_cli_bench.py` | — | VALIDADA LOCALMENTE | — |
| N-09 | benchmark | comparação com baseline externo (RouteLLM) | não executada: exige instalar o pacote e baixar modelos/roteadores treinados (rede, dependências pesadas) e respostas de LLMs reais para ser comparável | — | — | BLOQUEADA POR DEPENDÊNCIA EXTERNA | autorização de instalação/rede e dados reais |
| P-23 | MACS | timeout em thread | ver §1 | 3 + 3 mutantes | — | RESOLVIDA (local) | — |

### 0.1 Medições (Linux, Python 3.13, local)

- **Carga do Store** (`scripts/store_load.py --threads 1 4 16 64 --ops 200`): vazão estável em ~5 mil operações/s
  (gravação + nota + reconstrução da política); sem erros, contagem de linhas exata e `PRAGMA integrity_check = ok`
  em todos os níveis. Latência de gravação p50 0,15 ms em qualquer nível; p99 0,5 ms (1 thread), 20 ms (4),
  93 ms (16), 430 ms (64). Conclusão: o lock único limita a vazão, não a correção; uma execução real leva
  segundos no provedor, então ~5 mil operações/s de banco cobre uso individual e equipes pequenas. Para dezenas de
  usuários simultâneos, o próximo passo é um pool de leitura em WAL ou outro banco — não feito (sem demanda medida).
- **Replay adaptativo**: 20 000 notas ≈ 100 ms; limitado a 5000 (≈ 25 ms).
- **Benchmark** (`python -m maestro bench --seeds 10 --extras`, 22 s): acurácia, custo, latência simulada, testes
  estatísticos, ablação, partida a quente e diagnóstico **idênticos** aos de `benchmarks/results/results.json`;
  só `routing_overhead_us` (tempo de relógio) difere. Resultado (utilidade, pareado por semente, Holm): adaptativo
  com detecção de mudança vence regras em `drift` (+0,064), `drift_gradual` (+0,038) e `noisy_feedback` (+0,044);
  **perde** em `outage` (−0,004), `novel` (−0,005), `faults` (−0,013) e `budget` (−0,022); empata nos demais.
  Especialistas SIMULADOS; não diz nada sobre modelos reais.
- **Verificação final** (árvore do commit desta revisão): `pytest` 1181 aprovados, 9 ignorados, 0 falhas; `ruff`
  limpo; `build_site --check` ok; mutação geral 49/49; mutação da ponte 21/21 (3 âncoras atualizadas porque o
  código foi movido para `openai_contract.py` — mesmas mutações, novo endereço).
- **Gitleaks** (histórico completo): nenhum vazamento. Varredura de diretório acusa 2 tokens fictícios de teste em
  caches `.pyc` não versionados.

## 0.2 Auditorias pós-push (commits locais `1341898`…, ainda sem CI remota)

| Id | Defeito | Causa | Correção | Teste | Estado |
|---|---|---|---|---|---|
| N-10 | teste real disparava geração PAGA só com a chave | sem confirmação nem modelo explícito | exige `_MODEL` e `MAESTRO_LIVE_CONFIRM_PAID=1`; Azure exige `_ENDPOINT` | `test_live_*` | RESOLVIDA (local) |
| N-11 | sem teto de custo do operador | só tetos por usuário | `MAESTRO_GLOBAL_DAILY_USD`/`_MONTHLY_USD`; preço desconhecido recusado; valor inválido bloqueia | `test_global_*` | RESOLVIDA (local; **um processo**) |
| N-12 | data futura virava "a mais recente" no Discovery | sem limite superior | qualidade "data no futuro", ignorada | `test_future_date…` | RESOLVIDA (local) |
| N-13 | ISO com fração de segundo marcado inválido | 4 formatos fixos | normalização compatível com 3.10 | `test_common_iso…` | RESOLVIDA (local; 3.10 aguarda CI) |
| N-14 | fusos diferentes comparados pela data LOCAL | `date()` de datetime com offset | tudo normalizado para UTC | `test_offsets_are_compared…` | RESOLVIDA (local) |
| N-15 | chamada interrompida por queda do processo sumia do consumo | `calls` gravada só após a resposta | `inflight_calls` (schema v9) gravada antes do envio; reconciliada no reinício como custo desconhecido com estimativa conservadora | `test_call_interrupted…` | RESOLVIDA (local) |
| N-16 | retentativa após timeout registrada como custo conhecido | tentativa expirada pode ter sido cobrada | `cost_known=0` e `cost_note` | `test_successful_retry…` | RESOLVIDA (local) |
| N-19 | queda entre gravar `calls` e dar baixa em `inflight_calls` contava a chamada DUAS vezes no reinício | duas escritas sem transação | `store.tx()` envolve as duas; reconciliação idempotente | `test_crash_between_recording…` (falha sem a correção) | VALIDADO LOCALMENTE |
| N-20 | teste do Codespace deixava um servidor órfão a cada execução (Linux/macOS) | `pkill -f "--port N"`: padrão lido como opção, pkill saía com erro 2 | `pkill -f -- …` e o teste agora FALHA se o processo sobreviver | `test_codespace_start_script…` | VALIDADO LOCALMENTE |
| N-21 | migração v8→v9 sem teste com dados antigos nem interrupção | — | teste com dados preexistentes e migração interrompida (sem COMMIT) | `test_v8_to_v9_migration…` | VALIDADO LOCALMENTE |
| N-22 | exceção NÃO prevista (bug) dentro de `_call` ficava em `inflight_calls` até o reinício | reconciliação só na inicialização | novo `except Exception`: grava na hora como "erro interno", custo desconhecido com estimativa conservadora se já houve envio, e relança | `test_unexpected_error_during_call_is_recorded_immediately` (falha sem a correção) | VALIDADO LOCALMENTE |
| N-23 | dinheiro em `float` | REAL no SQLite, somas de float | schema v11: `calls.cost_nusd` e `budget_reservations.nusd` em nano-dólar INTEIRO, mantidos por gatilhos em todo caminho de escrita; dados antigos convertidos na migração; somas do orçamento em inteiro → `Decimal`; colunas REAL mantidas para compatibilidade | `test_v10_to_v11_migration…` (fracionários, 10×0,1, 1 nano, US$ 5 mi, negativo), `test_every_write_path…`, mutações novas | VALIDADO LOCALMENTE. Limite: exato até ~US$ 9 mi por linha; arredondamento de meio-nano = ROUND do SQLite (afastado de zero) |
| N-24 | Discovery comparava só a DATA; `stale` nunca envelhecia depois de salvo; upsert misturava `observed_at` máximo com `stale` da última execução | `observed_at` AAAA-MM-DD; `stale` gravado na ingestão | `observed_instant` (UTC, microssegundos, só se a fonte deu hora) + `observed_precision` ("instante"/"dia", sem inventar hora); coluna nova por ALTER guardado; observação e instante andam juntos; `stale` recalculado na leitura | 6 testes `test_same_day…`, `test_store_…` (falham sem a correção) | VALIDADO LOCALMENTE |
| N-17 | cadastro revela se o e-mail existe | mensagem "e-mail já cadastrado" | sem envio de e-mail não há resposta uniforme sem fluxo fictício; o TEMPO já é igual (hash antes do INSERT, agora testado) e há limite `auth` (10/min) | `test_duplicate_signup_pays_the_same_hash_cost` | ACEITO COMO RISCO |
| N-18 | teto global não valia entre processos | reservas em memória | reservas em `budget_reservations` (v10) dentro de `BEGIN IMMEDIATE`; reservas de processo morto (mesma máquina) liberadas no início; checagem de processo vivo **sem sinal** no Windows (antes `os.kill(pid,0)` = Ctrl+C); `COMMIT` falho agora faz ROLLBACK | `test_global_cap_holds_across_real_processes`, `test_reservation_of_dead_process…`, `test_liveness_check_never_signals_on_windows`, `test_failed_commit…` | VALIDADO LOCALMENTE (mesma máquina) + CI. **Entre servidores: NÃO protegido** — requisitos em PRODUCTION_READINESS §3; BLOQUEADA POR INFRAESTRUTURA |
| N-25 | `connect(verify=True)` fazia até 50 chamadas reais (1 token) fora do orçamento e sem registro | verificação de implantações Azure | limite `MAX_VERIFY_CALLS=5` (acima disso recusa) e cada chamada auditada ANTES do envio (`credential.verify_call`, custo desconhecido) | `test_manual_verify_calls_are_capped_and_audited` | VALIDADO LOCALMENTE |
| S-01 | site: link markdown aceitava `data:`/`vbscript:` | só `javascript:` bloqueado | só http(s) ou relativo | conferido com node (7 casos) | VALIDADO LOCALMENTE (conteúdo é do próprio repositório; risco era baixo) |
| B-01 | benchmark de roteamento | — | `scripts/bench_router.py`: dados sintéticos, p50/p95/p99 por estratégia (~50–140 µs por decisão com 8 candidatos) | `tests/test_bench_router.py` | IMPLEMENTADO (números só sintéticos) |
| S-02 | limitador de requisições "lavável" (plataforma e vitrine) | `clear()` ao lotar | remove só janelas vencidas; falha fechada | `test_limiter_cannot_be_flushed…`, `test_public_demo_limiter…` | VALIDADO LOCALMENTE |
| S-03 | sem HSTS atrás de HTTPS; health não via o banco | — | HSTS com `--secure-cookie`; `/api/health` faz `SELECT 1` (503) | `test_hsts_only…`, `test_health_reports_database_failure` | VALIDADO LOCALMENTE |
| S-04 | isolamento entre usuários sem varredura completa | testes pontuais | varredura automática de todas as rotas com ID | `test_http_every_id_route_is_isolated_between_users` | VALIDADO LOCALMENTE (nenhum achado) |
| P-AZ | Azure: implantação de modelo de raciocínio recusa `max_tokens` | sempre `max_tokens` | na recusa 400 que cita `max_completion_tokens`, refaz 1× e memoriza por implantação; outros 400 não repetem | `test_azure_reasoning_deployment…`, `test_azure_other_400…` | SIMULADO (stub fiel à documentação); PENDENTE de validação externa |
| D-01 | Discovery: conector gratuito | só JSON/CSV genéricos | `GitHubIssuesFileSource` (API REST v3, arquivo exportado pelo usuário; PRs e URLs não canônicas descartados; atribuição por URL) | `test_github_issues_adapter_…` (fixture fictícia, sem rede) | VALIDADO LOCALMENTE; coleta em rede NÃO implementada (exige liberar host e decisão de fonte/licença) |
| A-01 | inteligência adaptativa sob feedback adversarial | não testado | cenário `adversarial_feedback` (juiz comprometido, igual para todos) | `tests/test_benchmark_adversarial.py`, `tests/test_feedback_trust.py`; 10 sementes | defesa `adaptive_audit` calibrada (regra posterior + agregação por domínio): 0 falsos positivos com juiz honesto (antes 96); vence adaptive_cd com significância nos 4 ataques e no cenário integrado; vence regras fixas em todos os cenários de feedback; ataque parcial tardio detectado só 1/10 (ver auditoria_extrema/RELATORIO_INTELIGENCIA_ADAPTATIVA.md); SIMULADO, não ativada em produção |
| DOC | prontidão para produção | inexistente | `docs/PRODUCTION_READINESS.md` (conclusão: não pronto para produção empresarial) | — | FEITO |

## 1. Matriz

| ID | Componente | Prior. | Estado anterior | Ação realizada | Evidência | Estado final | Dependência | Responsável |
|---|---|---|---|---|---|---|---|---|
| P-01 | Ponte OpenAI — chamada real | P1 | sem chamada real | ponte preparada (modelo, parâmetros, piso de preço, teto) | `tests/test_ai_bridge.py`, mutação 21/21 | BLOQUEADA | autorização explícita de gasto (não concedida) | Usuário |
| P-02 | Ponte OpenAI — preços oficiais | P0 | tabela de 2026-12-04 | reconferida na fonte; `gpt-6.1-terra` acrescentado (1,00/5,00) | `test_official_price_table_maps_each_model_to_its_own_prices` | RESOLVIDA | — | Agente |
| P-03 | CI macOS arm64, Python 3.13 | P2 | nunca executado | causa investigada: anotação do GitHub "not acquired by Runner … capacity constraints" | §3 | BLOQUEADA | capacidade de runners do GitHub | Serviço externo |
| P-04 | CI macOS arm64, Python 3.10 / scripts / instalação | P2 | cancelado | — | `2ca61d5`: jobs 145375661465, 145375660963, 145375705907 `success` | RESOLVIDA | — | — |
| P-05 | CI macOS Intel | P2 | — | — | `9715f75` e `2ca61d5`: 3.10 e 3.13 `success` | RESOLVIDA | — | — |
| P-06 | Multi-IA — IAs reais | P1 | sem chaves | adaptadores e simulador já cobrem as 5 IAs; parâmetro de limite corrigido por fornecedor | `tests/test_multi_ai_bridge.py`, `tests/test_openai_wire_contract.py` | BLOQUEADA | chaves (formulário seguro) + autorização de gasto | Usuário |
| P-07 | Motor de descoberta | P1 | só plano | implementado: fontes locais/fixture, normalização, classificação, dedup, relevância, evidência, desatualização, SQLite idempotente, CLI | `tests/test_discovery.py` (12), `docs/MOTOR_DESCOBERTA.md` | PARCIAL | fonte pública em rede exige escolha de fonte/licença e liberação de host | Usuário |
| P-08 | Licença | P4 | nenhuma | — | — | BLOQUEADA | decisão | Usuário |
| P-09 | Deploy | P4 | proibido | — | — | BLOQUEADA | decisão | Usuário |
| P-10 | Ponte OpenAI — modelo padrão descontinuado | P1 | `gpt-4o-mini` "Deprecated" | padrão → `gpt-6.1-terra` (página oficial: Model ID `gpt-6.1-terra`, Chat Completions suportado) | `test_default_model_has_price_and_is_not_refused` | PARCIAL | uma chamada real confirma que o modelo responde com o limite de 32 | Usuário (autorização) |
| P-11 | CI — execução dupla (push + pull_request) | P3 | dobrava a demanda arm64 | job `plan`: push para branch COM PR aberto dispensa macos-latest (o pull_request cobre); sem PR, main, pull_request, manual ou falha da consulta → matriz completa | CI real em `8a2392f`: run push 47451259263/47451266278 com 0 jobs macos-latest, run pull_request com 4; 5 casos simulados localmente | RESOLVIDA | — | Agente |
| P-12 | Ponte OpenAI — `max_tokens` obsoleto | P1 | enviava `max_tokens` | OpenAI recebe `max_completion_tokens`; DeepSeek/xAI/Azure mantêm `max_tokens`; simulador recusa os dois juntos | `tests/test_openai_wire_contract.py` (9), 3 mutações novas mortas | RESOLVIDA (simulado) | confirmação real em P-01 | Agente |
| P-13 | Ponte OpenAI — modelo de raciocínio | P1 | não tratado | `reasoning_effort: "none"` e sem `temperature` em `gpt-6.1-terra` | `test_reasoning_model_turns_reasoning_off_and_omits_temperature` | PARCIAL | aceitação real de `reasoning_effort` em `/chat/completions` não comprovada | Usuário (autorização) |
| P-14 | Trials — resgate parcialmente concluído | P0 | falha após marcar convite consumia o convite e podia deixar conta órfã | compensação: apaga a conta criada e devolve o convite ao estado `convite` | `tests/test_trials_redeem_atomic.py` (3; falham sem a correção) | RESOLVIDA | — | Agente |
| P-15 | Trials — queda do processo no meio do resgate | P0 | compensação só cobria exceções | `Store.tx()` (BEGIN IMMEDIATE, reentrante); `redeem` inteiro numa transação; compensação removida | `test_process_killed_mid_redeem_leaves_invite_intact` (processo morto com `os._exit` antes do COMMIT), concorrência 8 threads → 1 conta, repetição recusada; mutante "resgate sem transação" | RESOLVIDA | — | Agente |
| P-16 | MACS — reauditoria | P2 | só mutação global | auditados kill switch, aprovações (uso único atômico, vínculo a ferramenta/recurso/args), tarefas e execução; 2 defeitos achados (P-19, P-20) e corrigidos | `tests/test_macs.py` (36) + 2 mutantes novos | RESOLVIDA | — | Agente |
| P-17 | Azure — modelos de raciocínio | P3 | `max_tokens` enviado | documentado; não alterado (sem conta para validar) | `docs/AZURE_INTEGRATION.md` | BLOQUEADA | credencial Azure | Usuário |
| P-18 | Qualidade global | P2 | — | reexecutado | §2 | RESOLVIDA | — | Agente |
| P-19 | MACS — `halt()` não atômico | P0 | 3 gravações separadas: queda entre elas deixava parada ativa com aprovações vivas (voltavam a valer após retomar) | `halt()` numa transação | `test_halt_is_atomic…`; mutante "interrupção não atômica" | RESOLVIDA | — | Agente |
| P-20 | MACS — interrupção entre decisão e execução | P1 | `execute()` decidia e só depois executava; parada chegada no intervalo não valia | revalidação da parada imediatamente antes do handler | `test_halt_arriving_after_decision_still_blocks_execution`; mutante | RESOLVIDA | — | Agente |
| P-21 | Store — exclusão de conta não atômica | P1 | ~30 DELETE em autocommit: queda deixava conta meio apagada | `delete_user` numa transação | `test_delete_user_is_all_or_nothing`; mutante | RESOLVIDA | — | Agente |
| P-22 | Descoberta — negação ignorada | P2 | "sem multa" virava conformidade | negação imediata (pt/en, até uma palavra no meio) ignora o termo | `test_negated_terms_do_not_classify` | RESOLVIDA | — | Agente |
| P-23 | MACS — ferramenta que estoura o tempo | P3 | a thread seguia e podia iniciar novas ações | barreira de tempo (`platform/fence.py`): após o prazo nenhuma nova ação com efeito começa, inclusive em threads filhas; isolamento por processo avaliado e não adotado (ver §0) | 3 testes + 3 mutantes | RESOLVIDA (local) | requisição já enviada não é desfeita (limite documentado) | Agente |

Totais: 23 itens — 13 RESOLVIDA (P-12 só em simulação), 3 PARCIAL, 6 BLOQUEADA, 1 NÃO INICIADA.

## 2. Verificações (local, Linux, Python 3.13, HEAD desta revisão)

Ver o relatório do commit. Comandos: `ruff check .`, `python scripts/build_site.py --check`, `python -m pytest -q`,
`python scripts/bridge_mutation_check.py`, `python scripts/mutation_check.py`. Dependências de execução: nenhuma
(`dependencies = []`). Cobertura de linhas: não medida (ferramenta não incluída no projeto).

## 3. CI macOS em 2ca61d5 (resultado individual)

| Job | push (run 47428621767) | pull_request (run 47428633708) |
|---|---|---|
| Testes (macos-latest, Python 3.10) | aprovado | cancelado (sem runner) |
| Testes (macos-latest, Python 3.13) | cancelado (sem runner) | cancelado (sem runner) |
| Scripts de partida (macos-latest) | aprovado | cancelado (sem runner) |
| Instalação limpa (macos-latest) | cancelado (sem runner) | aprovado |
| Testes (macos-15-intel, 3.10 / 3.13) | — | aprovado / aprovado (run 47428633698) |

Nenhum job falhou por código. Python 3.13 em arm64 segue **sem comprovação**.

## 4. Execução dupla da CI (P-11) — análise, não aplicada

`ci.yml` roda em `push` (`main`, `claude/**`) e em `pull_request`; para um commit com PR, a matriz macOS arm64 roda
duas vezes. Opções:

1. Rodar macOS arm64 só em `pull_request` e em `push` para `main`. Corta metade da fila; **branches `claude/**` sem PR
   perdem arm64** (mantêm Linux, Windows; macOS Intel só roda em PR).
2. Consultar a API do GitHub dentro do workflow para pular o push quando houver PR aberto. Mantém cobertura; acrescenta
   uma chamada de API e um passo a manter.
3. Manter como está (situação atual).

Aplicada a opção 2 (job `plan` em `ci.yml`). Casos verificados localmente com `gh` falso: push com PR → sem macOS
arm64; push sem PR → matriz completa; falha da API → matriz completa; push na `main` e `pull_request` → completa.

## 5. Modernização da ponte OpenAI (fontes consultadas em 2026-12-04)

- Referência `POST /v1/chat/completions`: "`max_tokens` … now deprecated in favor of `max_completion_tokens`, and is
  not compatible with o-series models"; `max_completion_tokens` inclui tokens de raciocínio.
- Página `gpt-6.1-terra`: Model ID `gpt-6.1-terra`; Chat Completions suportado; `reasoning.effort` aceita `none`…`max`;
  US$ 1,00 entrada / 5,00 saída por 1M (Standard, contexto ≤272K). A página não traz linha de "Status".
- `gpt-4o-mini`, `gpt-4.1-mini`, `gpt-5-mini`: "Deprecated". `gpt-4.1-nano`: "Shut down".
- Teto de um roundtrip no padrão novo: ≈ US$ 0,0003 (antes ≈ US$ 0,00004 em `gpt-4o-mini`).
- Nenhuma chamada paga foi feita. O comando real continua exigindo `--max-usd`, `--price-in/--price-out` ≥ piso oficial
  e `--confirm-paid`.

## 6. Decisões que dependem do usuário

1. Autorizar (ou não) uma chamada real única — necessária para P-01, P-10, P-13.
2. Escolher entre as opções de P-11.
3. Chaves e gasto das outras IAs (P-06); credencial Azure (P-17).
4. Fonte pública para o motor de descoberta (P-07); licença (P-08); deploy (P-09).
