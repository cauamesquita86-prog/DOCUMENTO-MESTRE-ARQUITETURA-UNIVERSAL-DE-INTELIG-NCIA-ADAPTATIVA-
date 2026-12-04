# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/);
versionamento [SemVer](https://semver.org/lang/pt-BR/).

## [Não lançado] — Identidade permanente (banco v6)

### Corrigido
- **Ids reaproveitados:** o SQLite reaproveitava o id do último registro apagado; uma equipe salva com a conexão OpenAI
  nº 2 passava a rodar, sem aviso, numa conexão Anthropic criada depois com o mesmo nº 2 (reproduzido). Agora:
  - migração versionada **v6**: toda tabela com `id INTEGER PRIMARY KEY` é recriada com `AUTOINCREMENT` (ids nunca se
    repetem), preservando linhas, valores, índices e restrições; dentro de uma transação (falha → ROLLBACK, banco fica
    na v5); instalações novas já nascem assim;
  - equipes e workflows guardam o **provedor** de cada referência; a execução recusa a referência se o provedor mudar;
    a migração preenche o provedor das referências existentes a partir da conexão atual;
  - referência a conexão apagada continua inválida ("conexão não encontrada").
- Limite declarado: um id que já tinha sido reaproveitado **antes** da v6 não pode ser detectado a posteriori.
- 5 testes (migração numa cópia v5, ROLLBACK, instalação nova, reaproveitamento, provedor trocado) e 1 mutante.

## [Não lançado] — Auditoria pós-integração (PRs #22 e #23)

### Corrigido
- **Decisões simultâneas sobre a mesma proposta** eram aceitas as duas ("aprovar" e "rejeitar" ao mesmo tempo: a
  correção era aplicada E a memória registrava a rejeição). Agora ler → conferir → gravar é atômico, a decisão é gravada
  antes de qualquer efeito e é desfeita se a nova execução não puder começar.
- **Memória técnica herdada por outro projeto:** apagar um projeto do MAVE não apagava a memória dele, e o SQLite
  reaproveita o id do último projeto apagado — o projeto novo mostrava as hipóteses do antigo. A memória agora é apagada
  junto (o diálogo de confirmação diz isso).
- **Dados da pessoa traduzidos:** em inglês, um projeto chamado "Painel" aparecia como "Dashboard". Colunas com dados
  digitados e identificadores não são mais traduzidas.
- 4 testes de regressão (cada um falha no código anterior) e 1 mutante novo (35/35).

### Encontrado nesta auditoria e corrigido depois (ver "Identidade permanente (banco v6)")
- Equipes, workflows e planos guardam `credential_id`; o SQLite reaproveitava o id de uma conexão apagada.

## [Não lançado] — Internacionalização (inglês / português do Brasil)

### Adicionado
- Interface da plataforma bilíngue: `src/maestro/web/i18n.js` (dicionário central, padrões com variáveis, tradução de
  diálogos), seletor de idioma acessível com preferência salva; idioma inicial pelo navegador. Só apresentação: dados,
  identificadores, valores da API e estados guardados não mudam.
- `README.md` em inglês e `README.pt-BR.md` em português, com o mesmo conteúdo técnico; `docs/en/` (INSTALL, QUICKSTART,
  FIRST_USE, ARCHITECTURE, PLATFORM, MAVE, PROVIDERS, ROADMAP, LICENSING, índice), `docs/pt-BR/README.md` (índice),
  `docs/GLOSSARY.md` (bilíngue); SECURITY, CONTRIBUTING, CODE_OF_CONDUCT e modelos de PR/issue bilíngues.
- O planejador do MAVE entende objetivos em inglês (mesmo plano que o equivalente em português).
- `tests/test_i18n.py` (12) e `tests/test_docs_i18n.py` (5): cobertura de tradução, alternância, persistência,
  acessibilidade, layout em 3 resoluções, dados inalterados, sincronização dos READMEs, links e glossário.

### Corrigido
- Números de testes desatualizados no README ("157 passed", "779 passed") e afirmação desatualizada no MAVE.md
  ("ainda não cria ambiente virtual próprio").

## [Não lançado] — MAVE 2.2

### Adicionado
- Painel do MAVE (`/api/mave/overview` e seção "Painel"): projetos, execuções, verificações, hipóteses, correções,
  propostas pendentes, decisões, alertas e integrações.
- Aprovar ou rejeitar propostas de correção pela interface, com confirmação; a aprovação vale só para os arquivos da
  proposta, numa nova execução verificada; cada proposta é decidida uma vez; decisões vão para a auditoria e a memória.
- `scripts/bench_mave.py` e `benchmarks/results/MAVE_BENCH.md`: benchmark reproduzível (tempo, CPU, memória,
  concorrência do painel).

### Corrigido
- Acessibilidade: saídas longas com rolagem agora recebem foco pelo teclado (axe-core: `scrollable-region-focusable`).
- Depois de aprovar uma proposta, a interface acompanha a nova execução até o fim (antes ficava parada em "executando").

### Alterado
- Modelo arquitetural Python guarda só os comandos de import: pico de memória com 3000 arquivos 172,9 → 15,7 MiB e
  tempo 2,23 → 0,82 s, com resultado idêntico.

## [Não lançado] — MAVE 2.1

### Adicionado
- `mave_langs.py`: dependências entre arquivos de JavaScript, TypeScript, Go, Rust, Java e C# (leitura textual, com
  `arquivo:linha`, dinâmico × estático e importações não resolvidas declaradas).
- `mave_eco.py`: ecossistemas npm, pnpm, Yarn, pip, Poetry, uv, Maven, Gradle, Cargo, Go e NuGet, com inconsistências
  verificáveis por leitura.
- Relatório e interface mostram as outras linguagens e os ecossistemas. 14 testes novos e 2 mutantes novos.

### Alterado
- Modelo arquitetural Python mais rápido (MAESTRO 0,79 → 0,30 s; TRADW 6,44 → 3,50 s), com resultado idêntico; a
  evidência de cada dependência passa a ser a primeira linha que a cria.
- GitHub Actions: `checkout` v7, `setup-python` v7, `codeql-action` v4 (mesmas versões dos PRs do Dependabot #6–#8).

## [Não lançado] — MAVE 2.0

### Adicionado
- `mave_arch.py` (modelo arquitetural com origem rastreável), `mave_diag.py` (diagnóstico causal com correlação),
  plano explicado com incerteza, correção proporcional/reversível com verificação independente (`verify_fix`),
  ambiente reproduzível (instalação isolada com permissão), memória técnica (banco v5), relatório e interface 2.0.
- 14 testes do MAVE 2.0 (cenários adversariais) + 1 de interface; 3 mutantes novos (30/30 detectados).

### Corrigido
- Contagem de lint a partir da evidência truncada (TRADW: "95" → real 1369); correção desproporcional (311 arquivos de
  estilo); versão sem indicar árvore suja; `__pycache__` deixado no projeto validado; falha sem mensagem diagnosticada
  como se tivesse causa.
- Windows: caminhos do modelo arquitetural agora em formato POSIX (antes nenhum teste era reconhecido e a correção não
  executava); arquivos dos testes gravados em UTF-8.
- Interface: invalidar memória pede confirmação e mostra erro do servidor; download do relatório libera a URL temporária.

## [Não lançado] — MAVE: validação autônoma

### Adicionado
- `platform/mave.py`: descoberta, plano por objetivo, execução isolada, verificador independente, correção autorizada
  (nunca em testes) com regressão, relatório com hash e reconferência. Banco v4 (`mave_projects`, `mave_secrets`,
  `mave_runs`). Seção **Validação** na interface; `scripts/mave_run.py`; `docs/MAVE.md`.
- Autovalidação do MAESTRO e validação do TRADW executadas (ver ESTADO_OPERACIONAL).

### Corrigido (encontrado pela autovalidação do MAVE)
- Suíte com todos os testes ignorados era tratada como reprovada (agora INCOMPLETO).
- Evidência guardava só o fim da saída (resumos no início se perdiam).
- Limite de espaço de endereçamento impedia o Chromium de abrir (trocado por limite de CPU).
- Ambiente isolado removia proxy/certificados mesmo com internet autorizada.
- Arquivos de teste com nome em português (`teste_*.py`) não eram protegidos da correção automática.

## [Não lançado] — Microsoft Azure (Azure OpenAI e Azure AI Foundry)

### Adicionado
- Provedores `azure-openai` e `azure-foundry` no adaptador comum (chat, streaming, cancelamento, erros, custos,
  orçamento, roteador, paralelo, consolidação). Endereço só de domínios oficiais Azure (sem IP/porta).
- "Conectar Microsoft Azure": login por código de dispositivo (celular), descoberta de assinaturas/recursos/implantações
  pelo Azure Resource Manager, conexão com `listKeys`, renovação e desconexão; migração do banco v3 (`azure_links`).
- Actions: Azure por chave (secret) ou identidade federada OIDC sem segredo (`id-token: write`).
- Duas modalidades explícitas na interface: **Conectar automaticamente com Microsoft** (descoberta + atualização do
  catálogo das conexões a cada descoberta) e **Configurar conexão manualmente** (assistida; testa cada implantação
  informada com 1 token e descarta as inexistentes).

### Corrigido
- Campos com atributo `hidden` continuavam visíveis por causa do CSS dos formulários.

## [Não lançado] — operação 100% em nuvem pelo celular

### Adicionado
- Painel **Operação** na interface (`/api/ops`): saúde do banco e do cofre, alertas, execuções em andamento com
  cancelamento, sessões ativas e auditoria da própria conta — sem segredos e isolado por usuário.
- **GitHub Codespaces** (`.devcontainer/`, `scripts/cloud/codespace_start.sh`): o MAESTRO inicia sozinho, porta
  privada (login GitHub) + login do MAESTRO, cookie `Secure`, dados persistentes em `/workspaces/.maestro-platform`.
- **GitHub Actions disparáveis pelo celular:** *Nuvem — testes e demonstração* e *Nuvem — provedores reais*
  (chaves só em Secrets; preços em `cloud/precos.json`; teto máximo de US$ 2; benchmark exige simulação e `SIM`;
  execuções pagas nunca em paralelo; resultado no Summary e, opcionalmente, comentado na issue).
- Protocolo de tarefas (modelo de issue "Tarefa MAESTRO", `docs/PROTOCOLO_TAREFAS.md`), `docs/OPERACAO_CELULAR.md`,
  `docs/ESTADO_OPERACIONAL_MAESTRO.md`.

## [Não lançado anterior] — preparação para usuários reais (versão continua 0.9.0)

### Corrigido (auditoria do primeiro uso no navegador; cada item com teste de regressão)
- Execução sem modelo, com 1 modelo em modo de comparação ou sem provedor conectado: agora a tela diz o que fazer
  antes de chamar o servidor (antes: "escolha de 1 a 6 modelos").
- Modelos sem preço: a mensagem não listava quais (o detalhe se perdia na execução em segundo plano) e aparecia o texto
  "null"; agora lista os modelos e oferece **"Executar mesmo assim (custo desconhecido)"**.
- Botão **Testar** da conexão não dava retorno; "Salvar preço" sem modelos falhava em silêncio; "1 modelos acessíveis".
- Workflows: execução mostra andamento e o estado final; texto da confirmação de custo explicado.
- **Windows:** `SO_REUSEADDR` deixava uma segunda cópia (ou outro programa) usar a mesma porta; agora porta exclusiva.
- **Aprovação de workflow sob corrida** (dois cliques/abas) podia avançar duas vezes; agora compara-e-troca no banco.
- Roteador: sem exploração ficava preso no primeiro modelo barato (medido no novo benchmark); nova opção `explore`
  (padrão desligada) no modo Automático.
- Script do Windows fechava a janela sem mostrar o erro e não verificava Python 3.10+; terminal agora explica como
  encerrar (Ctrl+C) e confirma "MAESTRO encerrado."; simulador não imprime traceback quando o cliente cancela.

### Roteador (investigação com experimentos; ver docs/BENCHMARK_MODOS.md)
- Causas medidas de o roteamento ficar abaixo do melhor modelo fixo: qualidade desconhecida tratada como igual (o
  barato vencia para sempre) e notas escassas amplificadas pela normalização. Novo **aprendizado UCB** (`auto.ucb`;
  na interface, "aprender com as minhas notas"), padrão desligado: 0,521 → 0,685 no mundo generalista; supera o
  modelo fixo no mundo de especialistas (0,689 vs 0,647). Benchmark agora com os dois mundos.

### Validação real e demonstração
- `platform-admin validate-real`: lista de verificação com SUAS chaves já cadastradas (autenticação, modelos, tarefa,
  latência, custo, streaming, cancelamento, erro, paralelo, orçamento), teto de gasto, relatório sem segredos.
- `scripts/real_benchmark.py`: benchmark real com gabarito calculado por programa, calibração ≠ avaliação, teto total.
- `scripts/demo_empresarial.py`: demonstração narrada em 10 atos, sem credenciais, rotulada SIMULADO.
- Simulador recusa modelo inexistente com 404, como os provedores reais.

### Experiência de uso
- Celular: alvos de toque do menu ≥ 40 px, caixas de seleção maiores, campos com 16 px (sem zoom automático no iPhone).
- "Baixar resultado (.md)" em cada execução. Mensagem de orçamento excedido em português ("por execução", "diário").

### Documentação
- ESTRATEGIA_COMERCIAL, PROGRAMA_AVALIADORES, RELATORIO_AVALIACOES (vazio: nenhuma avaliação recebida),
  atualização de LICENCA (comparação para o objetivo declarado + recomendação, sem escolher), VALIDACAO_REAL §8–9.

### Adicionado
- `scripts/start/maestro.command` (duplo clique no macOS); `.gitattributes` (CRLF no `.bat`).
- `python -m maestro platform-admin report`: diagnóstico **sem segredos** (sem chaves, e-mails, tarefas ou respostas).
- `scripts/smoke_platform.py`: ciclo de vida completo (iniciar → usar → encerrar → reiniciar → persistência → porta
  ocupada), agora na CI de Linux, Windows e macOS.
- `scripts/multimodel_scenarios.py`: auditoria dos 5 adaptadores e cenários A–G contra o simulador (57 verificações).
- `scripts/modes_benchmark.py`: benchmark simulado dos modos com calibração/avaliação separadas e hipóteses desfavoráveis.
- Documentação: PRIMEIRO_USO, AVALIACAO_INDEPENDENTE (+ modelo de issue), VALIDACAO_WINDOWS_MACOS, BENCHMARK_MODOS,
  AUDITORIA_DISTRIBUICAO e o pacote `docs/comercial/` (visão geral, apresentação, arquitetura, ficha, benchmarks,
  demonstração, avaliação empresarial, requisitos de piloto, monetização).

## [0.9.0] — 2026-11-29

### Corrigido (auditoria executando o sistema real; cada item com teste de regressão)
- **Chave mestra perdida** gerava uma chave nova em silêncio e deixava as chaves salvas ilegíveis; agora a abertura é
  recusada com instruções, e `platform-admin forget-credentials` recupera a instalação.
- **Orçamento sob concorrência:** execuções simultâneas passavam todas pelo limite; verificação e reserva agora são
  atômicas e as reservas são liberadas ao fim (inclusive em falha).
- Execuções em andamento quando o processo terminava ficavam "executando" para sempre; agora "interrompida (processo encerrado)".
- **Porta ocupada** terminava com traceback (plataforma e vitrine); agora mensagem clara e código de saída 1.
- Excluir a conta não cancelava execuções em andamento, que continuavam gravando dados da conta apagada.
- Celular: após o cadastro a página ficava no meio (seção Modelos) e o cabeçalho fixo ocupava 1/4 da tela.

### Adicionado
- `docs/VALIDACAO_REAL.md`: roteiro seguro para a primeira validação com chaves reais (inserir, verificar, testar 1 e 2
  provedores, identificar falha de autenticação, custos, revogação).
- Solução de problemas da plataforma em TROUBLESHOOTING.md.

## [0.8.0] — 2026-11-28

### Adicionado
- **Streaming** (SSE) nos três protocolos: OpenAI/DeepSeek/xAI, Anthropic e Gemini; interface mostra as respostas ao vivo.
- **Cancelamento** de execuções (individual, paralela, equipe, plano, workflow): interrompe o recebimento, não envia
  chamadas pendentes e registra custo **desconhecido** (não zero) para chamadas interrompidas.
- **Execuções em segundo plano** (`POST /api/jobs`, `GET /api/jobs/{id}`, `POST /api/jobs/{id}/cancel`) com limites por usuário.
- **Workflows**: estado persistido a cada etapa, execução em segundo plano, **retomada** após reinício com troca de estado
  atômica (sem execução duplicada).
- **Benchmark reproduzível do roteador** (`scripts/router_benchmark.py`, `benchmarks/results/ROUTER.md`) e de carga da
  plataforma (`scripts/load_platform.py`, `benchmarks/results/PLATFORM_LOAD.md`).
- Partida simplificada: comando `maestro-platform`, `--open`, `scripts/start/maestro.sh` e `maestro.bat` (validados na CI
  nos 3 sistemas); guia de primeiros passos na interface.
- `--allowed-host` para acesso por outros nomes de host.

### Corrigido
- **Segurança:** DNS rebinding (o servidor local aceitava qualquer `Host`; um site malicioso podia falar com ele pelo
  navegador). Agora só nomes de loopback ou configurados.
- **Segurança:** recusas antes de ler o corpo mantinham a conexão aberta; o corpo não lido virava a "próxima requisição".
- Gemini responde chave inválida com HTTP 400 (`API_KEY_INVALID`), não 401: era mostrado como "falha de conexão"
  (verificado na API real).
- Roteador: só custo e latência eram normalizados; a estratégia "equilibrada" se comportava como "menor custo".
  Métricas agora na mesma escala; desconhecido = média dos conhecidos; pesos da equilibrada escolhidos por benchmark.

### Não validado
- Chamadas reais a provedores (chave OpenAI do ambiente recusada; sem chaves dos demais).

## [0.7.0] — 2026-11-28

### Adicionado
- Roteamento automático explicável (custo, latência, qualidade por notas, confiabilidade, equilibrado, pesos próprios;
  especialidades e exclusões; diversidade de provedores); modo **Automático**; notas 👍/👎 nas respostas.
- **Planos**: decomposição de tarefas com validação (sem ciclos), revisão/edição pelo usuário e execução em níveis paralelos.
- **Workflows**: etapas de modelo, condições, aprovações humanas, laços limitados; salvar, editar, duplicar, histórico.
- **Memória** por projeto e usuário: notas, guardar resultado, recuperação seletiva com origem, retenção e exclusão.
- Conta: troca de senha (encerra sessões), **2FA TOTP** (RFC 6238, sem reuso de código), sair de todos os dispositivos,
  exportar dados (sem segredos), excluir conta; troca de chave de API sem perder a antiga se a nova falhar.
- Administração local: `python -m maestro platform-admin reset-password | backup | restore | purge | check`.
- Retentativa controlada (429/5xx/timeout, até 2, sem custo calculado nas falhas); migração automática do banco.
- Documentação: INSTALL, PROVIDERS, CONFIGURATION, RELEASE, docs/EQUIPES, WORKFLOWS, MEMORIA, CUSTOS, DEPENDENCIAS.

### Corrigido
- `credential_id: true` era aceito como a conexão 1 (`int(True) == 1`).
- Chave de API ecoada pelo provedor em mensagens de erro podia aparecer na tela/log (achado na validação real).
- Limite de 120 req/min derrubava a própria interface (≈10 leituras por ação): agora 600/min (login segue em 10/min).
- Sessões sem limpeza e sem teto por conta; chamadas com preço desconhecido entravam como US$ 0 sem aviso.
- Restauração de backup corrompido derrubava o comando; conexão do banco ficava aberta após comandos administrativos.
- `.coverage` estava versionado por engano.

### Não validado
- Provedores reais: a chave da OpenAI cadastrada foi recusada (HTTP 401); nenhum segundo provedor disponível.

## [0.6.0] — 2026-11-28

### Adicionado
- **MAESTRO Platform (MVP)** — `python -m maestro platform`, extra `[platform]` (`cryptography`):
  contas (scrypt), sessões, cofre de chaves BYOK (Fernet, amarrado ao dono), adaptadores oficiais OpenAI, Anthropic,
  Google Gemini, DeepSeek e xAI, catálogo de modelos, modos individual/paralelo/sequencial/revisão cruzada/consolidação/equipe,
  comparação determinística, equipes salvas, histórico, consumo e orçamento com confirmação para preço desconhecido.
- Simulador local de provedores (`--simulator`), sempre rotulado na interface.
- `docs/PLATAFORMA.md`; testes `test_platform.py` (33 + 5 reais opcionais) e `test_platform_ui.py`.

### Não validado
- Chamadas a provedores reais (sem chaves no ambiente de desenvolvimento).

## [0.5.0] — 2026-11-28

### Corrigido (auditoria adversarial; detalhes em docs/AUDITORIA_ENGENHARIA.md §v0.5)
- Filho isolado ficava órfão a 100% de CPU se o pai morresse durante uma chamada travada.
- Prazo de `IsolatedSpecialist` não valia para quem esperava na fila do mesmo processo (novo `WorkerBusy`).
- Servidor: conexões ociosas presas para sempre; teto de conexões; timeout por conexão.
- Servidor: GET sem cookie criava sessões (despejo de sessões alheias); cota por cliente.
- Servidor: erros de protocolo em HTML sem cabeçalhos de segurança.
- Interface: erro de JS na primeira visita; falta de mensagem quando o servidor está fora do ar.

### Adicionado
- `Coordinator(max_history=...)`; `X-Request-Id` e `request_id` nas respostas de erro e nos logs do servidor.
- Interface: exemplo de entrada por categoria, estado de carregamento, mensagens com código de requisição.
- Testes de propriedade, fuzz da API, regressões; `scripts/mutation_check.py`.
- CI: cobertura mínima 80%, instalação limpa por wheel em 3 SOs, teste de mutação; CodeQL; Dependabot.
- `EVALUATION.md` (protocolo de avaliação externa) e modelo de issue "Avaliação externa".

## [0.4.0] — 2026-11-28

### Adicionado
- **Vitrine interativa** (`python -m maestro serve`): servidor HTTP só com biblioteca padrão, interface web
  responsiva (`maestro/web`), API JSON (`/api/info`, `/api/scenario`, `/api/task`, `/api/metrics`, `/api/reset`).
- **7 cenários demonstrativos reais** (`maestro.showcase`, `python -m maestro scenario all`): execução normal,
  simultaneidade, falha, timeout, circuit breaker, recuperação e memória — todos com processos reais.
- Segurança da API: escuta local por padrão, lista branca de ações, validação e limite de corpo, proteção CSRF,
  limite de requisições, limite de cenários simultâneos, sessões isoladas, CSP restrita, erros genéricos.
- `Dockerfile` (usuário sem privilégios, healthcheck) e `scripts/load_web.py` (carga local).
- Documentos para visitantes: QUICKSTART, DEMO_GUIDE, INSTALLATION, ARCHITECTURE, PUBLIC_DEMO, TROUBLESHOOTING, FAQ.
- Testes: `test_showcase.py`, `test_server.py` (API e segurança contra servidor real), `test_web_ui.py` (Chromium).

### Alterado
- SECURITY.md atualizado para a v0.3+/0.4 (isolamento por processo e vitrine).

## [0.3.0] — 2026-11-28

### Adicionado
- **Isolamento por processo** (`IsolatedSpecialist`):
  - timeout efetivo (terminate → kill) com limite operacional documentado;
  - reinício automático com limite por janela; heartbeat (`ping`);
  - mensagens em JSON, nunca pickle;
  - limites de memória e CPU no POSIX;
  - proteção contra órfãos (EOF do canal, daemon, `atexit`).
- `maestro.faults`: especialistas com falhas injetadas (trava, morre, ignora SIGTERM, estoura memória) para testes e demonstração.
- **Núcleo seguro para várias threads:**
  - `RLock` no estado compartilhado e reserva atômica de orçamento;
  - locks no `AdaptiveRouter`, no `CircuitBreaker` e na `KnowledgeBase`;
  - `Coordinator.status()` e contadores.
- Logs estruturados JSON com mascaramento (`maestro.observability`); `NullHandler` por padrão.
- CLI `python -m maestro demo | doctor | bench` (script `maestro`).
- `ExperienceStore(durable=...)`, `CorruptDatabase`, `check_integrity()` que relata em vez de lançar.
- `scripts/perf.py`, `scripts/evaluate_detector.py`, `benchmarks/results/DETECTOR.md`.
- Testes de isolamento (14), concorrência (10), recuperação (6) e CLI (5): total de 157.

### Alterado
- **Detector Page-Hinkley escalado pela variância** de cada especialista (padrão). O modo antigo continua disponível com `ph_scale_by_variance=False`.
  - Alarmes falsos: pior caso 10,9 → 0,29 por 1000 observações.
  - Benchmark: o `adaptive_cd` perde utilidade em `recovery` (−0,008) e `noisy_feedback` (−0,010). A vantagem sobre as regras em `recovery` deixa de ser significativa.
- SQLite em `synchronous=NORMAL` (WAL): escrita 3,7× mais rápida. Uma queda de energia ou do SO pode perder as últimas transações; `durable=True` restaura o modo `FULL`.
- Erros técnicos detalhados: `timeout`, `crash`, `ipc`, `startup_timeout` e `unavailable` contam para o circuit breaker.

### Corrigido
- **Cadeia de hash acusava adulteração** quando custo ou latência eram gravados como `int` (o SQLite devolve `float`).
- **Orçamento podia ser excedido sob concorrência** (50 → 79 reproduzido); agora há reserva atômica.
- O detector com entrada `NaN` contaminava a média e nunca mais alarmava (falha silenciosa); dados ausentes agora são ignorados.
- Fábrica malformada em `IsolatedSpecialist` é rejeitada antes de iniciar o processo.

## [Não lançado — integrado na 0.3.0]

### Corrigido (auditoria de engenharia 2026-11-28 — docs/AUDITORIA_ENGENHARIA.md)
- F1 (P1): exceção no verificador derrubava o núcleo; agora isolada como evento `verifier_error`.
- F2: exceção em comparador de avaliação isolada (`evaluator_error`).
- F3: `policy_utilities()` não altera mais o modo guloso do roteador do chamador.
- F4: orçamento considera `verifier_cost` antes de cada chamada.
- F5: snapshot do `AdaptiveRouter` inclui o estado do RNG (campo opcional; snapshots v0.2.0 continuam válidos).
- F6: timeout de rede nos adaptadores → `BackendTimeout`, classificado como `timeout`.
- F7: `ExperienceStore.failures()` filtra no SQL.

### Adicionado
- F8: eventos do núcleo emitidos via `logging.getLogger("maestro")`.
- README: escopo do `PolicyGate`, da memória e do timeout descrito sem exagero.

### Corrigido (anteriormente)
- CI: `pip-audit` falhava em 3 execuções seguidas por CVEs em `filelock`/`setuptools` do ambiente do runner. Agora roda em venv isolado só com o Maestro.
- Teste de vazão da memória reprovava no Windows (284 episódios/s medidos; limite reduzido para 100/s, documentado).
- Closures de timeout/relógio capturavam variáveis de laço (ruff B023).
- `maestro-bench` falhava no Windows (UnicodeEncodeError no console cp1252); arquivos de saída e leitura agora usam UTF-8 explícito. Teste de regressão adicionado.
- `ExperienceStore` passa a fechar conexões esquecidas na coleta de lixo.
- `public/` desatualizado em relação ao código; detectado pela própria verificação da CI.

### Adicionado
- README reescrito para visitantes externos; `docs/INSTALACAO.md`, `CONFIGURACAO.md`, `EXECUCAO.md`, `TESTES.md`, `SOLUCAO_DE_PROBLEMAS.md` e `FAQ.md`.
- `examples/quickstart.py` (componentes reais, sem rede) com teste.
- Marcadores pytest por categoria; ruff; cobertura; CI em Linux/Windows/macOS com permissões mínimas.
- `CODE_OF_CONDUCT.md`, modelos de issue e de PR, contato privado de vulnerabilidades.

## [0.2.0] — 2026-11-28

### Corrigido (auditoria: docs/AUDITORIA.md)
- `RecursionError` com expressões longas: os solucionadores agora limitam o tamanho da entrada.
- Injeção de atributos via snapshot: `load_state_dict` usa lista branca de parâmetros.
- A acurácia contava tarefas sem gabarito como acerto.
- O orçamento podia ser excedido: a estimativa agora usa o custo observado.
- `ExperienceStore` falhava quando usada em outra thread.
- Atualização do roteador com custo O(total de braços).

### Adicionado
- Timeout, circuit breaker, requisitos por tarefa (`max_cost`, `max_latency`), classificação de erros e catálogo de especialistas.
- Verificador de produção separado do gabarito (`retry_on="verifier"`, `learn_from="verifier"`).
- Detecção de mudança de regime (Page-Hinkley) e `explain()`/`uncertainty()` no roteador adaptativo.
- `CascadeRouter`, `ToolSpecialist` e adaptadores `OpenAICompatibleBackend`/`AnthropicBackend` via `LLMSpecialist`.
- Memória v2 com migração, cadeia SHA-256, namespaces, backup, expiração, eventos e auditoria de políticas.
- `PolicyGate`, para validar uma política antes de promovê-la, com rollback.
- `KnowledgeBase` com estados epistêmicos e sondagem intervencional.
- Benchmark v2 com 11 cenários e 6 estratégias, permutação + Holm, experimentos H9 e de diagnóstico.
- Site com laboratório executando o código real no navegador (Pyodide) e testes de navegador.
- 98 testes de unidade, integração, sistema, regressão, carga e segurança; CI com verificação do build e auditoria de dependências.

### Alterado
- As regras do baseline B passam a ser derivadas automaticamente do elenco.

## [0.1.0] — 2026-11-28

### Adicionado
- Núcleo `Coordinator`: seleção de candidatos por domínio, execução com
  isolamento de falhas, avaliação, aprendizado online, novas tentativas
  (`retry_on="error"|"failure"`), orçamento de custo, log de auditoria JSONL.
- Interface `Specialist`; `SimulatedSpecialist` (ruído determinístico por
  tarefa) e `FunctionSpecialist`.
- Roteadores `FixedRouter`, `RuleBasedRouter`, `AdaptiveRouter` (Thompson
  sampling descontado, compartilhamento hierárquico, penalização de custo e
  latência, `state_dict`).
- `ExperienceStore`: episódios e snapshots de política em SQLite, rollback,
  reaquecimento (`replay_into`).
- Benchmark *The Intelligence Routing Challenge*: cenários `stationary`,
  `drift`, `novel`, `faults`; oráculo; IC 95%; diferenças pareadas;
  sensibilidade ao fator de desconto.
- Documentação: arquitetura, modelos matemáticos, metodologia, hipóteses,
  trabalhos relacionados, licença, roadmap, segurança, contribuição.
- 45 testes automatizados; CI no GitHub Actions.
