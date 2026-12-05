# MAVE — Motor de Validação Autônoma do MAESTRO

**Idioma:** [English](en/MAVE.md) · Português (Brasil)

Você escolhe um projeto, escreve o que quer validar e o MAVE faz o resto: descobre a arquitetura, planeja, executa,
verifica de forma independente, corrige o que você autorizou, repete os testes e entrega um relatório com evidências.
Interface: **Validação** (celular ou computador). Linha de comando: `python scripts/mave_run.py`.

## MAVE 2.0 (2026-11-29)

| Capacidade | Como funciona | Limite honesto |
|---|---|---|
| **Modelo arquitetural** (`mave_arch.py`) | grafo de imports Python a partir do AST; cada dependência guarda `arquivo:linha`; distingue import tardio (dentro de função) de import na carga; ciclos (Tarjan), dependentes diretos/transitivos, testes que exercitam cada módulo, dependências externas, pontos de entrada, risco de alteração | só Python e só importações estáticas; chamadas e importações dinâmicas não são vistas |
| **Diagnóstico de causa provável** (`mave_diag.py`; agrupamento por assinatura, não é inferência causal) | extrai falhas da saída **completa**; agrupa falhas com a mesma assinatura como causa comum provável; liga ao componente pelo modelo; cada problema tem evidência, alternativas, confiança, riscos de correção e como comprovar | tudo nasce **HIPÓTESE**; sem mensagem explicativa → **INCONCLUSIVO**; heurístico, sem IA |
| **Plano explicado** | requisito, nível de prova, critério de aceitação, dependências, autorizações e risco por passo; **incerteza declarada** quando o objetivo não é reconhecido | interpretação ainda por vocabulário (português e inglês) |
| **Correção proporcional e reversível** | alvo = só arquivos apontados, **menos** testes, **menos** arquivos já alterados por terceiros, **menos** arquivos que nenhum teste exercita; acima de `max_fix_files` vira **proposta AGUARDANDO AUTORIZAÇÃO** com análise de impacto; depois da correção: reverificação + regressão; regressão falhou → **reverte só os arquivos da correção** | correções só por ferramenta determinística; falhas de lógica são diagnosticadas, não corrigidas |
| **Verificação independente da correção** | `verify_fix` compara antes × depois × regressão: APROVADA · PARCIALMENTE VALIDADA · REPROVADA → REVERTIDA · INCONCLUSIVA · AGUARDANDO AUTORIZAÇÃO · NÃO EXECUTADA | — |
| **Lint conforme o projeto** | com configuração do projeto, as regras dele; **sem** configuração, só regras de erro real (`E9,F63,F7,F82`), não estilo | — |
| **Ambiente reproduzível** | confere dependências declaradas; com a permissão **instalar dependências**, instala em ambiente virtual isolado (nunca no Python do sistema); registra impressão digital (`pip freeze`) | requirements.txt/pyproject; outros ecossistemas ainda não |
| **Memória técnica** (banco v5) | por projeto: hipóteses (recorrência contada; ≥3 → "padrão recorrente", nunca "confirmado"), correções confirmadas **neste** projeto, estratégias rejeitadas; mostrada como contexto; invalidação pela interface | nunca aplicada automaticamente nem levada a outro projeto |
| **Rastreabilidade** | versão = commit **+ alterações não commitadas** (com hash); permissões usadas; versão do MAVE; não deixa `__pycache__` no projeto | — |
| **Permissões** | ler · executar · corrigir (com limite de arquivos) · internet · instalar · orçamento — independentes | escrita remota, commit, PR e implantação: **não implementados** (indisponíveis) |

### MAVE 2.2 — painel, decisão explícita sobre propostas, acessibilidade e benchmark (2026-11-29)

| Capacidade | Como funciona | Limite honesto |
|---|---|---|
| **Painel** (`GET /api/mave/overview`, seção "Painel") | por projeto: última execução, versão e resultados; totais de verificações, hipóteses e correções; **propostas aguardando decisão**; decisões tomadas; alertas (execução que falhou, relatório reprovado na verificação independente, verificação reprovada, conexão de provedor com problema); integrações, separando endereço oficial de endereço próprio (simulador **não** conta como real) | só agrega o que está registrado; não estima nada |
| **Aprovar / rejeitar proposta** (`POST /api/mave/runs/<id>/fixes/<n>/decide`) | ação explícita, com confirmação: **aprovar** inicia uma nova execução em que a correção só pode tocar **os arquivos da proposta** (o que a ferramenta mexer fora deles é desfeito), com reverificação, regressão e reversão seletiva; **rejeitar** não altera nada e grava "estratégia rejeitada — decisão humana" na memória. Cada proposta é decidida **uma vez**; outra conta não decide propostas alheias; tudo vai para a auditoria | aprovação vale para a lista de arquivos da proposta (até 50) |
| **Acessibilidade** | axe-core 4.10 (WCAG 2 A/AA) sem violações em login, aplicativo vazio e painel + relatório preenchidos, no desktop e no celular; corrigido: saídas longas com rolagem não recebiam foco pelo teclado (`scrollable-region-focusable`); aprovação testada **pelo teclado** em 390, 820 e 1440 px | leitor de tela real (NVDA/VoiceOver) não foi testado; Firefox e Safari não foram testados |
| **Interface bilíngue** (`web/i18n.js`) | todo rótulo, mensagem, diálogo, estado e título de verificação gerado pelo motor que aparece na interface existe em inglês e em português do Brasil; dados guardados e valores da API não mudam | texto livre fora do dicionário (ex.: saída bruta de ferramenta) aparece como foi produzido |

**Benchmark reproduzível** (`python scripts/bench_mave.py`, projetos sintéticos com semente fixa; resultado em
[`benchmarks/results/MAVE_BENCH.md`](../benchmarks/results/MAVE_BENCH.md)). Gargalo encontrado e corrigido no modelo
Python: as árvores sintáticas de todos os arquivos ficavam na memória até o fim da leitura. Agora só os comandos de
import são guardados.

| Modelo Python, projeto sintético | antes: tempo / pico de memória | depois: tempo / pico de memória |
|---|---|---|
| 50 arquivos | 0,019 s / 2,9 MiB | 0,017 s / 0,35 MiB |
| 500 arquivos | 0,192 s / 28,5 MiB | 0,150 s / 2,3 MiB |
| 3000 arquivos | 2,23 s / 172,9 MiB | 0,82 s / 15,7 MiB |

Mesma máquina (4 CPUs, Python 3.13), mediana de 3. O código antigo (da `main`) e o novo produzem resultado
**idêntico** no MAESTRO e no TRADW (comparação A/B na mesma árvore). O painel com 200 execuções responde em ~2 ms; 8
leituras concorrentes × 20 terminaram sem erro (latência mediana 25 ms, p95 50 ms). O benchmark mede tempo sem
`tracemalloc` e a memória numa execução separada: com o rastreador ligado, o tempo sai inflado várias vezes.

### MAVE 2.1 — outras linguagens e ecossistemas (2026-11-29)

| Capacidade | Como funciona | Limite honesto |
|---|---|---|
| **Outras linguagens** (`mave_langs.py`) | analisadores registrados por extensão: JavaScript/TypeScript (`import`, `export … from`, `require`, `import()`), Go (`go.mod` + pacotes), Rust (`mod`, `use crate::`), Java (`import`, por caminho de pacote), C# (`using` × `namespace` declarado). Cada dependência guarda `arquivo:linha`, o tipo (**estático** ou **dinâmico**) e a base (**textual**). Importações com caminho calculado (`import(variavel)`, `require(expr)`, `Class.forName`) vão para **não resolvidas**, nunca para o grafo. Ciclos consideram só arestas estáticas | leitura **textual**, não AST: reflexão, injeção de dependência, aliases (`paths` do tsconfig, bundler) e código gerado não são vistos |
| **Ecossistemas** (`mave_eco.py`) | detecta npm, pnpm, Yarn, pip, Poetry, uv, Maven, Gradle, Cargo, Go e NuGet pelos manifestos e travas; aponta inconsistências **verificáveis por leitura**: travas de gerenciadores diferentes ao mesmo tempo, `packageManager` diferente da trava, dependência declarada ausente do `package-lock.json`, dependências sem trava, `go.mod` sem `go.sum`, binário Rust sem `Cargo.lock`, Poetry sem `poetry.lock`, `requirements.txt` sem versões | resolução real de versões e vulnerabilidades fora de Python exigem as ferramentas de cada ecossistema (e internet): ficam em `not_verified` no relatório |
| **Desempenho do modelo Python** | uma única passada pelos comandos de cada arquivo (antes: travessias repetidas da AST) e mapa reverso calculado uma vez | o custo restante é a própria análise sintática (`ast.parse`) |

Medição (mediana de 3, mesma máquina, sem cache): modelo Python do **MAESTRO 0,79 s → 0,30 s**; do **TRADW** (613
módulos, só leitura) **6,44 s → 3,50 s**. As arestas, os imports tardios, as dependências externas e o resumo ficaram
**idênticos** antes e depois nos dois projetos. Única diferença: a evidência de 2 arestas agora é a **primeira linha**
do arquivo que cria a dependência (antes dependia da ordem de travessia).

Correção automática de **lógica** continua **não implementada de propósito**: o diagnóstico de causa provável já gera hipóteses,
reprodução e prova necessária, mas gerar o patch exigiria um modelo de IA (provedor real, hoje bloqueado). Quando
existir, entra no mesmo fluxo já validado: alvo proporcional → diff → regressão → `verify_fix` → reversão seletiva.

### Auditoria que motivou o 2.0 (correções de afirmações anteriores)

* **"95 apontamentos" no TRADW estava errado.** O MAVE contava linhas da evidência *truncada*; o `ruff` (0.16, sem
  configuração do projeto) aponta **1369**. Agora a contagem vem do resumo da própria ferramenta.
* **A correção anterior no TRADW foi desproporcional:** 311 arquivos reescritos (ordenação de imports, imports não
  usados, anotações) — majoritariamente estilo, inclusive em `competicao/*`, que os 122 testes não exercitam; a
  "regressão aprovada" não cobria esses arquivos. Com o 2.0 (regras de erro real), o TRADW tem **0 erros reais** e
  **nenhuma** correção é aplicada.
* **933 × 932:** medições de **momentos diferentes** (testes foram acrescentados entre elas), publicadas lado a lado.
  No mesmo commit (`e2a20cd`), a suíte comum e a suíte rodada pelo MAVE deram **934 aprovados, 8 ignorados** — iguais.
* A autovalidação anterior registrou a versão `31f2793` com alterações não commitadas — agora a versão indica isso.

## Fluxo

1. **Projeto** — origem: `maestro` (o próprio MAESTRO), URL `https://` de repositório (github.com, gitlab.com,
   bitbucket.org; privado → credencial `GIT_TOKEN` do projeto) ou `local:<pasta>` (só pastas liberadas pelo
   administrador em `MAESTRO_MAVE_LOCAL_ROOTS`). Autorizações por projeto: **executar código**, **corrigir**,
   **internet**, **orçamento** (US$ 0–20) para testes pagos.
2. **Objetivo** em linguagem natural ("validar tudo", "testes e segurança", "provedores reais"…, em português ou
   inglês) → áreas:
   estrutura, testes, qualidade, segurança, dependências, desempenho, API/web, provedores.
3. **Descoberta** (só leitura): linguagens, frameworks, bancos, testes e executor, rotas, variáveis de ambiente usadas,
   CI, Docker, `maestro-validate.json` (opcional: `start`, `health`, `routes` para testar o serviço).
4. **Plano**: verificações com nível de prova, credenciais/autorizações necessárias, custo estimado e dependências.
5. **Execução isolada**: ambiente limpo (o projeto NÃO enxerga chaves do MAESTRO; só as credenciais associadas a ele),
   limite de tempo por verificação e total, limite de CPU, cancelamento, uma execução por projeto (sem duplicadas).
6. **Verificação independente** (`Verifier`): o estado final é recalculado só a partir da evidência bruta (saída e código
   de saída) — o executor não aprova. Ex.: código 0 com "2 failed" na saída → REPROVADO; tudo ignorado → INCOMPLETO.
7. **Correção autorizada**: ferramenta determinística (ex.: `ruff --fix`), uma tentativa por verificação (sem laço),
   **nunca em arquivos de teste** (revertidos se tocados, inclusive `teste_*.py`/`testes/`), diff com hash registrado,
   **nada enviado ao repositório remoto**. Depois: repete a verificação e roda a **regressão** (suíte de testes).
8. **Relatório**: plano, resultados, evidências (comando, código, início e fim da saída, SHA-256, duração, commit),
   correções, regressões, gasto, pendências e hash do relatório; reconferido por `verify_report` (hash, aprovação sem
   evidência, "real" com nível errado, evidência que não sustenta a aprovação).

## Níveis de prova e estados

Níveis: 1. análise estática · 2. teste local · 3. teste simulado · 4. integração real · 5. validação operacional.
Estados: APROVADO COM EVIDÊNCIA REAL · APROVADO EM SIMULAÇÃO · APROVADO EM TESTE LOCAL · REPROVADO · INCOMPLETO ·
AGUARDANDO CREDENCIAL · AGUARDANDO AUTORIZAÇÃO · BLOQUEADO POR DEPENDÊNCIA EXTERNA · NÃO TESTADO.
Não há nota geral: cada item mostra o próprio estado. Simulação nunca vira "real" (teste automatizado garante).

## Credenciais

Cadastre uma vez em **Validação → Credencial**: cifrada no cofre, nunca exibida, mascarada nas evidências, injetada
só nos projetos a que pertence (ou em todos, se você escolher), com "último uso" e **Revogar**. Testes com provedores
reais do MAESTRO usam as conexões da aba Conexões (inclusive Azure, automática ou manual) e o orçamento do projeto.

## Custos e limites

Orçamento por projeto (padrão US$ 0 = nada pago roda; o teste real aparece como AGUARDANDO AUTORIZAÇÃO). Tempo máximo
por verificação e por execução; CPU limitada; projetos financeiros: só testes locais/simulados — o MAVE não executa
operações de mercado e não envia ordens.

## Evidências desta versão (2026-11-29)

* **Autovalidação do MAESTRO** (`benchmarks/results/MAVE_MAESTRO.md`): 11 verificações aprovadas (estáticas, 932 testes
  locais, interface no navegador, ciclo de vida, 57/57 cenários simulados), provedores reais AGUARDANDO AUTORIZAÇÃO,
  conferência independente ok. Três defeitos do próprio MAVE foram encontrados assim e corrigidos com teste.
* **Projeto externo TRADW** (repositório privado; relatório não publicado aqui): ver ESTADO_OPERACIONAL_MAESTRO.md.

## Limitações

* Interpretação do objetivo por palavras-chave (determinística), não por IA.
* Correção automática só de problemas que uma ferramenta determinística resolve (lint); falhas de lógica são
  diagnosticadas com evidência, não corrigidas automaticamente.
* Serviço web de projeto externo só é testado se declarado em `maestro-validate.json`; integração real de projeto
  externo também precisa ser declarada.
* Dependências do projeto: com a permissão **instalar dependências**, o MAVE as instala num ambiente virtual isolado
  (Python: `requirements.txt`/`pyproject`); sem ela, precisam estar instaladas no ambiente. Outros ecossistemas são
  detectados e verificados por leitura (MAVE 2.1), não instalados.
* Não envia correções ao repositório (PR) — exigiria token com escrita; fica como diff no relatório.
