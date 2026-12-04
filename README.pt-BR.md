# Maestro — Núcleo de Coordenação Adaptativa

**Idioma:** [English](README.md) · Português (Brasil)

[![CI](https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue)
![Dependências de execução](https://img.shields.io/badge/depend%C3%AAncias%20de%20execu%C3%A7%C3%A3o-nenhuma-brightgreen)
![Licença](https://img.shields.io/badge/licen%C3%A7a-pendente-lightgrey)

Biblioteca Python que coordena **especialistas**: modelos, ferramentas ou serviços que sabem resolver tipos de tarefa. Para cada tarefa, o Maestro:

* decide quem deve resolvê-la, com base no desempenho observado, na incerteza estatística, no custo e na latência;
* executa com circuit breaker e, quando configurados, timeout e orçamento; especialistas podem rodar **em processos isolados**, com timeout que realmente encerra o processo;
* avalia o resultado e aprende com ele;
* quando uma memória é configurada, registra cada decisão com verificação de integridade.

O projeto também oferece um portão de validação (`PolicyGate`): com ele, uma política aprendida só substitui a estável depois de um teste estatístico num conjunto separado. O uso do portão é opcional e explícito; o núcleo não o aciona sozinho.

> **Versão 0.9.0, projeto experimental testável.** Iniciativa da TAKIMISHI.
> O código foi testado em Linux, Windows e macOS pela CI. Os resultados experimentais vêm de **especialistas simulados**, e a integração com modelos de IA reais **ainda não foi validada**. Leia [Limitações](#11-limitações-conhecidas) antes de tirar conclusões.

## Plataforma multimodelo (v0.9)

```bash
# Windows: duplo clique em scripts\start\maestro.bat · macOS: duplo clique em scripts/start/maestro.command · Linux:
sh scripts/start/maestro.sh                # instala na primeira vez e abre http://127.0.0.1:8100/
maestro-platform --simulator --open        # sem chaves: provedores SIMULADOS, rotulados na tela
```

Roda **no seu computador** (não há serviço hospedado). Conecte provedores (OpenAI, Anthropic, Gemini, DeepSeek, xAI e **Microsoft Azure OpenAI / AI Foundry** — [docs/AZURE_INTEGRATION.md](docs/AZURE_INTEGRATION.md)) com sua própria chave de API (cifrada
localmente) e use vários modelos juntos: individual, paralelo com comparação, sequencial, revisão cruzada,
consolidação, equipes, **respostas ao vivo com cancelamento**, **roteamento automático explicável**, **planos** (divisão de tarefas), **workflows** com
aprovação humana e **memória por projeto**. Conta com 2FA, backup e restauração. **A interface está disponível em
inglês e em português do Brasil** (seletor de idioma no topo; a escolha fica salva).

**Estado honesto:** a integração com provedores reais está implementada e testada contra simuladores de protocolo;
a validação com chamadas reais ainda não foi concluída ([PROVIDERS.md](PROVIDERS.md#estado-da-validação-com-provedores-reais)).
**Primeiro uso (passo a passo, Windows/macOS/Linux): [docs/PRIMEIRO_USO.md](docs/PRIMEIRO_USO.md)** ·
**Sem computador, só com o celular (Codespaces + Actions): [docs/OPERACAO_CELULAR.md](docs/OPERACAO_CELULAR.md)** ·
Avaliação independente: [docs/AVALIACAO_INDEPENDENTE.md](docs/AVALIACAO_INDEPENDENTE.md) ([programa de avaliadores](docs/PROGRAMA_AVALIADORES.md)) ·
Demonstração sem chaves: `python scripts/demo_empresarial.py` · **Validação autônoma de projetos (MAVE): [docs/MAVE.md](docs/MAVE.md)** · Para empresas: [docs/comercial/](docs/comercial/README.md) ·
Benchmarks (simulados): [docs/BENCHMARK_MODOS.md](docs/BENCHMARK_MODOS.md) ·
Validar com suas chaves: [docs/VALIDACAO_REAL.md](docs/VALIDACAO_REAL.md) · Instalação: [INSTALL.md](INSTALL.md) · Provedores: [PROVIDERS.md](PROVIDERS.md) · Configuração: [CONFIGURATION.md](CONFIGURATION.md) ·
Arquitetura e API: [docs/PLATAFORMA.md](docs/PLATAFORMA.md) · Glossário bilíngue: [docs/GLOSSARY.md](docs/GLOSSARY.md) ·
Índice da documentação em português: [docs/pt-BR/README.md](docs/pt-BR/README.md).

![Plataforma](docs/figures/plataforma.png)

## Validar um projeto pelo painel (MAVE) — passo a passo

```bash
pip install -e ".[platform]"                                   # ou: sh scripts/start/maestro.sh
MAESTRO_MAVE_LOCAL_ROOTS="$HOME/projetos" maestro-platform --open   # libera só esta pasta para análise local
```

1. Crie a conta na tela inicial (fica só no seu computador).
2. Em **Validação Autônoma (MAVE)** → **Novo projeto**: nome, origem (`local:/caminho/do/projeto`, `maestro` ou um
   repositório Git) e as autorizações (executar, corrigir com limite de arquivos, internet, instalar dependências).
3. Escreva o objetivo (ex.: "qualidade e testes") e clique em **Iniciar**. A tela acompanha até o fim e abre o
   relatório: plano, evidências, arquitetura (Python e, por leitura textual, JS/TS/Go/Rust/Java/C#), ecossistemas de
   dependências, diagnósticos (sempre **HIPÓTESE** ou **INCONCLUSIVO**) e correções com o diff.
4. No **Painel**: estado de cada projeto, alertas e **propostas aguardando sua decisão**. "Ver diff e impacto" abre o
   relatório; **Aprovar** aplica a correção só aos arquivos da proposta, numa nova execução com regressão e reversão
   automática; **Rejeitar** não altera nada e fica registrado.
5. **Projetos e memória**: o que o MAVE aprendeu sobre cada projeto, com botão para invalidar.

Não existe site publicado do MAESTRO: a plataforma roda localmente. Detalhes e limites: [docs/MAVE.md](docs/MAVE.md).

## Experimente em 2 minutos

```bash
git clone https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-.git maestro && cd maestro
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e .
python -m maestro scenario all                   # 7 cenários reais no terminal
python -m maestro serve                          # vitrine interativa em http://127.0.0.1:8000/
```

Sem chave de API, conta ou dependência externa. A vitrine mostra o núcleo **real** coordenando especialistas em
**processos reais**: roteamento explicado, execução paralela, falha, timeout que mata o processo, circuit breaker,
reinício e memória que detecta adulteração. Os especialistas são **determinísticos ou simulados**: nenhum modelo de
linguagem é usado. Guia: [DEMO_GUIDE.md](DEMO_GUIDE.md) · Segurança da vitrine e hospedagem: [PUBLIC_DEMO.md](PUBLIC_DEMO.md).

![Vitrine do Maestro](docs/figures/vitrine.png)

Comece por: [QUICKSTART](QUICKSTART.md) · [EVALUATION](EVALUATION.md) (protocolo de avaliação externa) · [ARCHITECTURE](ARCHITECTURE.md) · [INSTALL](INSTALL.md) ·
[TROUBLESHOOTING](TROUBLESHOOTING.md) · [FAQ](FAQ.md) · [CONTRIBUTING](CONTRIBUTING.md) · [SECURITY](SECURITY.md)

---

## Sumário

1. [O que o Maestro faz (e o que não faz)](#1-o-que-o-maestro-faz-e-o-que-não-faz)
2. [Primeiros passos](#2-primeiros-passos)
3. [Arquitetura](#3-arquitetura)
4. [Estrutura do repositório](#4-estrutura-do-repositório)
5. [Requisitos e compatibilidade](#5-requisitos-e-compatibilidade)
6. [Instalação](#6-instalação)
7. [Configuração](#7-configuração)
8. [Uso](#8-uso)
9. [Testes](#9-testes)
10. [Benchmark: resultados medidos](#10-benchmark-resultados-medidos)
11. [Limitações conhecidas](#11-limitações-conhecidas)
12. [Segurança](#12-segurança)
13. [Reportar bugs e contribuir](#13-reportar-bugs-e-contribuir)
14. [Roadmap](#14-roadmap)
15. [Documentação](#15-documentação)
16. [Licença](#16-licença)

---

## 1. O que o Maestro faz (e o que não faz)

Cada funcionalidade tem uma classificação explícita:

| Funcionalidade | Estado | Onde |
|---|---|---|
| Núcleo coordenador: descoberta de candidatos, roteamento, execução isolada, avaliação, nova tentativa | IMPLEMENTADO e testado | [`coordinator.py`](src/maestro/coordinator.py) |
| Timeout, circuit breaker, orçamento (com custo observado e reserva atômica), limites de custo e latência por tarefa | IMPLEMENTADO e testado | [`resilience.py`](src/maestro/resilience.py), [`coordinator.py`](src/maestro/coordinator.py) |
| **Isolamento de especialistas em processo**: timeout efetivo (terminate → kill), reinício com limite, heartbeat, mensagens JSON, limites de memória/CPU (POSIX) | IMPLEMENTADO e testado com processos reais | [`isolation.py`](src/maestro/isolation.py) |
| **Núcleo seguro para várias threads** (mesma instância) | IMPLEMENTADO e testado (2–100 threads) | [`coordinator.py`](src/maestro/coordinator.py) |
| Logs estruturados (JSON) com mascaramento de segredos; `status()` do núcleo | IMPLEMENTADO e testado | [`observability.py`](src/maestro/observability.py) |
| CLI: `python -m maestro demo`, `doctor`, `scenario`, `serve`, `bench` | IMPLEMENTADO e testado | [`__main__.py`](src/maestro/__main__.py) |
| **Vitrine interativa local**: 7 cenários reais, API HTTP protegida, interface web | IMPLEMENTADO e testado (API, segurança, Chromium desktop/celular); **não hospedada** | [`showcase.py`](src/maestro/showcase.py), [`server.py`](src/maestro/server.py), [PUBLIC_DEMO](PUBLIC_DEMO.md) |
| Verificador de produção separado do gabarito (nova tentativa e aprendizado sem resposta correta conhecida) | IMPLEMENTADO e testado | [`coordinator.py`](src/maestro/coordinator.py) |
| Roteamento adaptativo: Thompson sampling descontado, compartilhamento hierárquico, penalização de custo e latência | IMPLEMENTADO, testado e **validado experimentalmente** (simulação) | [`routing.py`](src/maestro/routing.py) |
| Detecção de mudança de desempenho (Page-Hinkley escalado pela variância de cada especialista) | IMPLEMENTADO, testado e **validado experimentalmente** (simulação) | [`routing.py`](src/maestro/routing.py), [avaliação](benchmarks/results/DETECTOR.md) |
| Estratégias de comparação: modelo único, regras fixas, cascata estilo FrugalGPT | IMPLEMENTADO e testado | [`routing.py`](src/maestro/routing.py), [`benchmark.py`](src/maestro/benchmark.py) |
| Memória persistente SQLite: migração de schema, cadeia de hash contra adulteração, namespaces, backup, expiração, concorrência | IMPLEMENTADO e testado | [`memory.py`](src/maestro/memory.py) |
| Portão de validação de políticas com rollback | IMPLEMENTADO e testado | [`policy.py`](src/maestro/policy.py) |
| Ferramentas exatas reais (aritmética, ordenação, texto, lógica) com limites de entrada | IMPLEMENTADO e testado | [`specialists.py`](src/maestro/specialists.py) |
| Adaptadores para APIs no formato OpenAI e Anthropic | PARCIAL: testados só contra um servidor local que imita os protocolos | [`adapters.py`](src/maestro/adapters.py) |
| Base de conhecimento epistêmica (fato, hipótese, inferência) e teste intervencional de alarmes | EXPERIMENTAL: escopo mínimo | [`knowledge.py`](src/maestro/knowledge.py) |
| Mascaramento de segredos em erros e logs; validação de configuração | IMPLEMENTADO e testado | [`redact.py`](src/maestro/redact.py), [`config.py`](src/maestro/config.py) |
| **MAVE — validação autônoma de projetos**: modelo arquitetural (AST em Python; leitura textual em JS/TS/Go/Rust/Java/C#), ecossistemas de dependências, diagnóstico causal como hipótese, correções proporcionais e reversíveis, aprovação humana explícita, memória técnica, painel | IMPLEMENTADO e testado localmente e na CI (sem modelo de IA) | [`platform/mave*.py`](src/maestro/platform/), [docs/MAVE.md](docs/MAVE.md) |
| Interface da plataforma bilíngue (inglês / português do Brasil) | IMPLEMENTADO e testado (Chromium; celular, tablet, desktop) | [`web/i18n.js`](src/maestro/web/i18n.js) |
| Demonstração antiga no navegador (Pyodide, sem isolamento por processo) | EXPERIMENTAL: só local, não hospedada | [`site/`](site/), [`scripts/serve_site.py`](scripts/serve_site.py) |
| Uso com modelos de IA reais | PLANEJADO; sem validação por falta de credenciais | [ROADMAP](ROADMAP.md) |
| Decomposição de objetivos em subtarefas | PLANEJADO | [ROADMAP](ROADMAP.md) |
| Grafos causais estruturais e inferência probabilística | PLANEJADO | [ROADMAP](ROADMAP.md) |
| Comparação com RouteLLM e com o FrugalGPT original | PLANEJADO | [docs/TRABALHOS_RELACIONADOS.md](docs/TRABALHOS_RELACIONADOS.md) |

**O Maestro não é um modelo de IA**, o núcleo não interpreta linguagem natural e não é um serviço web hospedado. É uma biblioteca (com uma vitrine web local opcional e uma plataforma multimodelo local) que você chama do seu código.

## 2. Primeiros passos

Linux/macOS. No Windows, veja a [seção 6](#6-instalação).

```bash
git clone https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-.git maestro
cd maestro
python3 -m venv .venv && source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
python -m maestro doctor      # verifica o ambiente
python -m maestro demo        # demonstração real: processos isolados, falhas reais, decisões do roteador
python examples/quickstart.py
pytest
```

`python -m maestro demo` coloca quatro especialistas em processos isolados. Um deles é exato, outro é lento, outro **trava** (o timeout encerra o processo de verdade) e outro **morre** a cada 3 chamadas (é reiniciado automaticamente). A demonstração mostra as decisões do roteador, o estado de cada processo e a integridade da memória.

Saída real de `python examples/quickstart.py` (Linux, Python 3.13):

```
tarefas: 200  acurácia: 0.985  custo médio: 0.470
escolhas nas últimas 50 tarefas: exato=44 instavel=6
integridade da memória: {'sqlite': True, 'chain': True, 'first_bad_row': None, 'schema_version': 2}
  exato     qualidade média=0.99 incerteza=0.014 utilidade esperada=0.960
  instavel  qualidade média=0.86 incerteza=0.110 utilidade esperada=0.853
```

O exemplo faz dois especialistas competirem: uma ferramenta exata e uma função que erra de propósito. O roteador aprende a preferir a correta, e a memória confirma a própria integridade. Resultado medido de `pytest` em 2026-11-29 (Linux, Python 3.13, com Playwright e Chromium): `996 passed, 8 skipped`. Sem Playwright, os testes de navegador são ignorados; no Windows/macOS alguns testes específicos de POSIX também são ignorados (na CI, Windows/Python 3.13: `945 passed, 15 skipped`, medido no PR #21). Uma parte da contagem são casos gerados dos testes de propriedade e de fuzz, não testes escritos um a um.

## 3. Arquitetura

```
             ┌──────────────────────────── Coordinator ─────────────────────────────┐
  Task ────► │ 1. candidatos: domínio declarado, disponível, circuito fechado,      │
             │    dentro de max_cost / max_latency                                   │
             │ 2. Router.select(task, candidatos) ──► (escolhido, pontuações)        │
             │ 3. Specialist.solve(task) com timeout  [exceção ≠ queda do núcleo]   │
             │ 4. Evaluator (gabarito, mede)  ·  Verifier (produção, decide)         │
             │ 5. Router.update(...)  →  aprendizado online                          │
             │ 6. ExperienceStore (SQLite, cadeia de hash) + log de auditoria (JSONL)│
             │ 7. falha técnica e ainda há tentativas e orçamento? volta ao passo 2  │
             └───────────────────────────────────────────────────────────────┬──────┘
                                                                             ▼
                                                                          Outcome
  PolicyGate: valida um novo estado do roteador num conjunto separado → promove ou rejeita (rollback)
```

| Módulo | Responsabilidade | Entrada → Saída |
|---|---|---|
| [`types.py`](src/maestro/types.py) | `Task`, `Outcome`, `Decision`, `Evaluation` | — |
| [`specialists.py`](src/maestro/specialists.py) | Interface `Specialist`; `ToolSpecialist` (real), `SimulatedSpecialist` (benchmark), `FunctionSpecialist` | `Task` → `SpecialistOutput` |
| [`adapters.py`](src/maestro/adapters.py) | `LLMSpecialist` + backends HTTP (OpenAI-compatível, Anthropic), só com a biblioteca padrão | `Task` → prompt → resposta tipada |
| [`routing.py`](src/maestro/routing.py) | `FixedRouter`, `RuleBasedRouter`, `AdaptiveRouter`, `CascadeRouter`, `PageHinkley` | candidatos → escolha + pontuações |
| [`coordinator.py`](src/maestro/coordinator.py) | Núcleo: orquestra tudo acima | `Task` → `Outcome` |
| [`evaluation.py`](src/maestro/evaluation.py) | Avaliador, métricas, IC 95%, teste de permutação, Holm | `Outcome`s → métricas |
| [`memory.py`](src/maestro/memory.py) | `ExperienceStore`: episódios, eventos, snapshots, auditoria de políticas | — |
| [`policy.py`](src/maestro/policy.py) | `PolicyGate` | roteador candidato → promover/rejeitar |
| [`knowledge.py`](src/maestro/knowledge.py) | `KnowledgeBase` com estados epistêmicos | — |
| [`resilience.py`](src/maestro/resilience.py) | `run_with_timeout` (thread; não interrompe), `CircuitBreaker` | — |
| [`isolation.py`](src/maestro/isolation.py) | `IsolatedSpecialist`: especialista em processo próprio, timeout efetivo, reinício | `Task` → JSON → processo filho → JSON |
| [`faults.py`](src/maestro/faults.py) | Especialistas com falhas **injetadas** (trava, morre, estoura memória) para testes e demo | — |
| [`observability.py`](src/maestro/observability.py), [`__main__.py`](src/maestro/__main__.py) | Logs JSON; CLI `demo`/`doctor`/`bench` | — |
| [`redact.py`](src/maestro/redact.py), [`config.py`](src/maestro/config.py) | Mascaramento de segredos; validação de configuração | — |
| [`tasks.py`](src/maestro/tasks.py) | Gerador de tarefas com gabarito independente | — |
| [`benchmark.py`](src/maestro/benchmark.py) | The Intelligence Routing Challenge (CLI `maestro-bench`) | sementes → `RESULTS.md`/JSON |
| [`demo.py`](src/maestro/demo.py) | API JSON da demonstração local | — |
| [`platform/`](src/maestro/platform/) | Plataforma multimodelo local (contas, chaves cifradas, modos de orquestração, roteamento, planos, workflows, memória) e MAVE (`mave.py`, `mave_arch.py`, `mave_langs.py`, `mave_eco.py`, `mave_diag.py`) | API HTTP → JSON |
| [`web/`](src/maestro/web/) | Interfaces da plataforma e da vitrine; `i18n.js` guarda o dicionário central inglês/português | — |

Detalhes: [docs/ARQUITETURA.md](docs/ARQUITETURA.md). A matemática da seleção está em [docs/MODELOS_MATEMATICOS.md](docs/MODELOS_MATEMATICOS.md).

**Linguagens suportadas na análise de arquitetura do MAVE:** Python (AST, com evidência arquivo:linha de cada
dependência); JavaScript, TypeScript, Go, Rust, Java e C# (leitura textual, padrões por linguagem; importações com
caminho calculado aparecem como não resolvidas, nunca como dependência confirmada). **Ecossistemas de dependências
detectados:** npm, pnpm, Yarn, pip, Poetry, uv, Maven, Gradle, Cargo, módulos Go e NuGet (consistência entre
manifesto e trava verificável por leitura; resolução de versões e auditoria de vulnerabilidades fora de Python exigem as
ferramentas de cada ecossistema e aparecem como "não verificado").

## 4. Estrutura do repositório

```
.
├── src/maestro/            # biblioteca (núcleo sem dependências de execução) e platform/ (plataforma web e MAVE)
├── tests/                  # 37 arquivos de teste pytest + conftest.py (categorias)
│   └── e2e/                # teste de navegador (opcional)
├── examples/quickstart.py  # primeiro contato, sem rede nem credenciais
├── benchmarks/results/     # resultados versionados do benchmark (RESULTS.md, results.json, summary.json, MAVE_BENCH.md)
├── docs/                   # documentação técnica em português; docs/en/ (inglês); docs/GLOSSARY.md (bilíngue)
├── scripts/                # perf.py, evaluate_detector.py, bench_mave.py, mutation_check.py, demonstração local
├── site/                   # fonte da demonstração local (HTML/CSS/JS)
├── public/                 # demonstração gerada por scripts/build_site.py (verificada na CI)
├── .github/                # CI, modelos de issue e de PR
├── pyproject.toml          # pacote, extras [dev], [e2e] e [platform], ruff, marcadores pytest
├── .env.example            # nomes de variáveis (sem valores)
├── .gitleaks.toml, .pre-commit-config.yaml   # varredura de segredos
├── CHANGELOG.md, ROADMAP.md, CONTRIBUTING.md, CODE_OF_CONDUCT.md, SECURITY.md
└── vercel.json             # só a fonte dos cabeçalhos de segurança aplicados pelo servidor local
```

## 5. Requisitos e compatibilidade

* **Python 3.10, 3.11, 3.12 ou 3.13.**
* **Nenhuma dependência de execução** no núcleo. Só a biblioteca padrão, inclusive `sqlite3`. A plataforma acrescenta `cryptography` (extra `[platform]`).
* **Desenvolvimento** (extra `dev`): `pytest`, `pytest-cov`, `ruff`. **Navegador** (extra `e2e`, opcional): `playwright`.
* **Sistemas verificados pela CI** ([workflow](.github/workflows/ci.yml)):
  * Linux (Ubuntu) com Python 3.10 a 3.13;
  * Windows e macOS com Python 3.10 e 3.13.
* Outras plataformas não são declaradas compatíveis.

## 6. Instalação

**Linux / macOS**

```bash
git clone https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-.git maestro
cd maestro
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

**Windows (PowerShell)**

```powershell
git clone https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-.git maestro
cd maestro
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

Sem Git: *Code → Download ZIP* na página do repositório. Problemas comuns estão em [docs/SOLUCAO_DE_PROBLEMAS.md](docs/SOLUCAO_DE_PROBLEMAS.md). Guia completo: [docs/INSTALACAO.md](docs/INSTALACAO.md).

## 7. Configuração

**Nada precisa ser configurado** para rodar exemplos, testes e benchmark.

Variáveis de ambiente só são necessárias para os adaptadores de LLM ou para fixar o banco de memória:

```bash
cp .env.example .env      # Windows: copy .env.example .env
```

| Variável | Uso |
|---|---|
| `MAESTRO_ENV` | `development` (padrão), `staging`, `production` |
| `MAESTRO_DB_PATH` | caminho do SQLite (obrigatório fora de `development`) |
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` | só se usar esses provedores |

O `.env` é ignorado pelo Git, e há um teste que garante isso. Para validar a configuração sem expor valores:

```python
from maestro.config import load_config
print(load_config().describe())
```

Detalhes: [docs/CONFIGURACAO.md](docs/CONFIGURACAO.md).

## 8. Uso

**Na sua aplicação.** Este é o código que o próprio `examples/quickstart.py` exercita:

```python
from maestro import AdaptiveRouter, Coordinator, ExperienceStore, Task, ToolSpecialist

with ExperienceStore("maestro.sqlite3", namespace="minha-app") as memoria:
    nucleo = Coordinator([ToolSpecialist()], AdaptiveRouter(change_detection=True), memory=memoria,
                         max_attempts=2, default_timeout=10, budget=100.0)
    r = nucleo.run(Task("t1", "math.arith", "17 * 23", expected=391))
    print(r.specialist, r.value, r.success, r.error_kind)   # exact_tools 391 True None
    print(memoria.check_integrity())
```

**Com um modelo de linguagem.** Por exemplo, um servidor local compatível com OpenAI, sem chave:

```python
from maestro.adapters import LLMSpecialist, OpenAICompatibleBackend
llm = LLMSpecialist("local", ("math", "logic"),
                    OpenAICompatibleBackend(model="seu-modelo", base_url="http://localhost:8080/v1", api_key_env=None))
```

> Esta integração está testada só contra um servidor fictício. Veja [docs/API.md](docs/API.md).

**Benchmark:**

```bash
maestro-bench --seeds 10 --extras --out results     # experimento completo, ≈ 1 min
maestro-bench --seeds 3 --scenarios drift            # um cenário
```

**Benchmark dos analisadores do MAVE** (projetos sintéticos com semente fixa; tempo, CPU, memória, concorrência do painel):

```bash
python scripts/bench_mave.py                      # grava benchmarks/results/MAVE_BENCH.md
```

**Demonstração local no navegador** (opcional, precisa de internet para baixar o Pyodide do CDN):

```bash
python scripts/build_site.py && python scripts/serve_site.py --port 8000   # http://127.0.0.1:8000/
```

Mais em [docs/EXECUCAO.md](docs/EXECUCAO.md).

## 9. Testes

| Categoria | Comando | O que verifica |
|---|---|---|
| Todos | `pytest` | medido em 2026-11-29: `996 passed, 8 skipped` (≈ 3,5 min, Linux, com Chromium) |
| Isolamento | `pytest -m isolation` | processos reais: exceção, morte, laço infinito, travamento, SIGTERM ignorado, memória, reinício, canal quebrado, mensagem inválida, paralelismo |
| Concorrência | `pytest -m concurrency` | 2/10/50/100 threads na mesma instância; orçamento sob disputa; snapshots durante operação; estresse |
| Recuperação | `pytest -m recovery` | processo morto (SIGKILL) durante gravações; arquivo e página corrompidos; restauração de backup |
| Experiência | `pytest -m ux` | `doctor`, `demo`, argumentos inválidos, logs JSON |
| Unitários | `pytest -m unit` | módulos isolados |
| Integração | `pytest -m integration` | núcleo + memória + políticas; adaptadores contra servidor HTTP local; exemplo do README |
| Segurança | `pytest -m security` | limites de entrada, snapshots maliciosos, mascaramento de segredos, `.env` ignorado, entradas maliciosas |
| Regressão | `pytest -m regression` | defeitos encontrados nas auditorias |
| Desempenho | `pytest -m performance -s` | vazão do núcleo e da memória (limites folgados) |
| Benchmark | `pytest -m benchmark` | reprodutibilidade e oráculo como limite superior |
| Navegador | `pytest -m e2e` | opcional; requer Playwright (e Pyodide local para a demonstração antiga); inclui os testes da interface em inglês e português |
| Mutação | `python scripts/mutation_check.py` | controles críticos: 36/36 mutantes detectados (2026-11-29) |
| Cobertura | `pytest --cov=maestro` | a CI exige ≥ 80%; medido 83% (Windows, Python 3.13, 2026-11-29) |
| Estático | `ruff check src tests scripts examples` | — |

O que é **real**, **simulado** e **mock** em cada categoria, com pré-requisitos, procedimento e critério de aprovação: [docs/TESTES.md](docs/TESTES.md).

## 10. Benchmark: resultados medidos

*The Intelligence Routing Challenge*:

* 11 cenários, 6 estratégias, 10 sementes;
* intervalo de confiança de 95%;
* teste de permutação pareado com correção de Holm.

**Especialistas simulados.** Utilidade por tarefa = `acerto − 0,05·custo − 0,1·latência`. Tabelas completas: [benchmarks/results/RESULTS.md](benchmarks/results/RESULTS.md). Metodologia: [docs/BENCHMARK.md](docs/BENCHMARK.md).

| Cenário | A. modelo único | B. regras fixas | C. adaptativo | C+ com detecção | Cascata | Oráculo |
|---|---|---|---|---|---|---|
| estável | 0,569 | **0,894** | 0,891 | 0,891 | 0,867 | 0,894 |
| degradação abrupta | 0,559 | 0,718 | 0,766 | 0,781 | **0,788** | 0,803 |
| degradação gradual | 0,567 | 0,765 | 0,790 | 0,802 | **0,805** | 0,817 |
| queda e recuperação | 0,564 | 0,803 | 0,802 | 0,812 | **0,824** | 0,849 |
| falhas técnicas 10% | 0,538 | **0,853** | 0,840 | 0,841 | 0,816 | 0,853 |
| orçamento limitado | 0,139 | **0,698** | 0,676 | 0,676 | 0,444 | 0,698 |
| feedback ruidoso | 0,565 | 0,722 | 0,761 | 0,766 | **0,789** | 0,810 |

O que os dados sustentam, sempre no ambiente simulado:

* **C+ supera as regras fixas quando o desempenho dos especialistas muda.** Diferenças significativas (p ajustado ≈ 0,02): degradação abrupta +0,064, gradual +0,038, feedback ruidoso +0,044. Na queda seguida de recuperação a vantagem (+0,008) **não é significativa** desde a v0.3. O detector ficou mais cauteloso com especialistas ruidosos: os alarmes falsos caíram de até 10,9 para no máximo 0,29 por 1000 observações. Esta é uma troca documentada em [DETECTOR.md](benchmarks/results/DETECTOR.md).
* Ele **perde levemente** em ambiente estável, com falhas técnicas e com orçamento restrito. As regras partem do melhor mapeamento verdadeiro.
* **A cascata com verificador empata ou supera o C+** nos cenários de mudança, mas perde nos demais.
* Reaquecer o roteador a partir da memória rende **+0,041** de utilidade (p = 0,002).
* **Não há vantagem geral demonstrada.** Também não há comparação com RouteLLM ou com o FrugalGPT original.

Para reproduzir, rode `maestro-bench --seeds 10 --extras --out /tmp/r`. As métricas devem coincidir com as versionadas, exceto `routing_overhead_us`, que é tempo de relógio real.

**Analisadores do MAVE** ([benchmarks/results/MAVE_BENCH.md](benchmarks/results/MAVE_BENCH.md), projetos sintéticos,
mediana de 3, 4 CPUs, Python 3.13): o modelo arquitetural Python processa 3000 arquivos em 0,82 s com pico de 15,7 MiB
(eram 2,23 s e 172,9 MiB antes da otimização, com resultado idêntico).

## 11. Limitações conhecidas

* **Especialistas simulados.** O benchmark mede algoritmos de roteamento, não a qualidade de modelos de IA.
* **Adaptadores de LLM não validados** com provedores reais. Em 2026-11-29, nenhuma credencial de provedor está cadastrada
  nos segredos da CI do repositório, então nenhuma chamada real foi feita.
* **Gabarito no benchmark.** O roteador aprende com uma avaliação que conhece a resposta. Em produção, use `learn_from="verifier"`; o cenário `noisy_feedback` mede esse caso com um verificador 90% preciso.
* **Timeout efetivo só com `IsolatedSpecialist`.** Especialistas comuns rodam no processo do núcleo; o timeout por thread não os interrompe. O isolamento custa ~90 µs por chamada (medido) e exige entradas e saídas serializáveis em JSON.
* **Limites de memória e CPU** do isolamento só funcionam no Linux/POSIX; no Windows são ignorados (com evento registrado).
* **Windows/macOS (spawn):** scripts que criam `IsolatedSpecialist` precisam do bloco `if __name__ == "__main__":`.
* **Threads e desempenho:** o núcleo é seguro para várias threads, mas com especialistas Python puros (CPU) a vazão com 8 threads (≈6 000 tarefas/s) é menor que com 1 (≈25 000), por causa do GIL. Threads ajudam quando os especialistas esperam (rede, processo isolado).
* **Durabilidade da memória:** com o padrão `durable=False`, uma queda do processo não perde dados, mas uma queda de energia ou do sistema operacional pode perder as últimas transações (nunca corromper). Use `ExperienceStore(..., durable=True)` para gravação síncrona completa.
* **Detector Page-Hinkley:** 0,16 alarme falso por 1000 observações com p = 0,95, mas 4,9/1000 com p = 0,80.
* **Escala pequena:** 4 especialistas e 6 categorias no benchmark.
* **MAVE:** analisadores fora de Python são textuais (sem AST); correções automáticas só por ferramentas determinísticas
  (ruff) — falhas de lógica são diagnosticadas como hipótese, não corrigidas; uma aprovação cobre até 50 arquivos por proposta.
* **Idiomas da interface:** inglês e português do Brasil. Texto livre produzido pelo motor que não esteja no dicionário
  (por exemplo, a saída bruta de uma ferramenta) aparece como foi produzido. Testado só no Chromium; ainda sem teste com
  leitor de tela real (NVDA/VoiceOver), Firefox ou Safari.
* **Documentação:** as portas de entrada estão em inglês (lista exata em [docs/en/README.md](docs/en/README.md)); os
  demais documentos técnicos estão só em português.
* **Sem licença** ainda (seção 16).

Lista completa: [docs/HIPOTESES.md](docs/HIPOTESES.md) e [docs/AUDITORIA.md](docs/AUDITORIA.md).

## 12. Segurança

* Nenhuma credencial no repositório. A [auditoria](docs/AUDITORIA_SEGURANCA.md) cobriu todo o histórico com Gitleaks, TruffleHog sem verificação ativa, detect-secrets e varredura própria. A CI repete o Gitleaks a cada push.
* Segredos só por variáveis de ambiente; erros persistidos e logs passam por mascaramento automático ([redact.py](src/maestro/redact.py)).
* Comunicação com processos isolados em **JSON, nunca pickle**: um especialista comprometido não consegue executar código no núcleo pela desserialização.
* O MAVE nunca escreve em repositórios remotos, nunca implanta, nunca edita testes para fazê-los passar e só aplica uma
  correção acima do limite configurado depois de uma aprovação humana explícita, restrita aos arquivos da proposta.
* Pré-commit opcional: `pip install pre-commit && pre-commit install`.
* **Vulnerabilidades:** relate em privado via *Security → Report a vulnerability*, nunca em issue pública. Política: [SECURITY.md](SECURITY.md).

## 13. Reportar bugs e contribuir

* **Bug:** abra uma *issue* com o modelo "Relatar bug". Informe comandos exatos, a saída, o sistema operacional, a versão do Python e o commit. Remova segredos da saída.
* **Proposta:** use o modelo "Propor funcionalidade", com critério objetivo de aceitação.
* **Pull Request:** siga [CONTRIBUTING.md](CONTRIBUTING.md) e o modelo de PR. Nada é incorporado sem revisão humana e CI verde. **Enquanto não houver licença, PRs de código não podem ser incorporados.**
* Issues e PRs podem ser escritos em inglês ou português.
* Conduta: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## 14. Roadmap

Próximos passos ([ROADMAP.md](ROADMAP.md)):

1. Validar os adaptadores com modelos reais e um conjunto público de tarefas.
2. Comparar com RouteLLM.
3. Pool de processos isolados por especialista e modo assíncrono.
4. Decompor tarefas compostas.
5. Recuperar a sensibilidade do detector em cenários de recuperação sem voltar a gerar alarmes falsos.
6. Integrar um verificador ao roteador adaptativo.
7. Reutilizar a arquitetura numa segunda aplicação.

Histórico de versões: [CHANGELOG.md](CHANGELOG.md).

## 15. Documentação

| Documento | Conteúdo |
|---|---|
| [docs/pt-BR/README.md](docs/pt-BR/README.md) | índice completo da documentação em português |
| [docs/en/README.md](docs/en/README.md) | índice da documentação em inglês e situação das traduções |
| [docs/GLOSSARY.md](docs/GLOSSARY.md) | terminologia bilíngue |
| [docs/MAVE.md](docs/MAVE.md) | validação autônoma: capacidades, estados, auditorias, benchmarks, limites |
| [docs/INSTALACAO.md](docs/INSTALACAO.md) | instalação por sistema operacional |
| [docs/CONFIGURACAO.md](docs/CONFIGURACAO.md) | variáveis de ambiente e credenciais |
| [docs/EXECUCAO.md](docs/EXECUCAO.md) | biblioteca, benchmark, demonstração local |
| [docs/API.md](docs/API.md) | API pública e exemplos com LLM |
| [docs/TESTES.md](docs/TESTES.md) | categorias de teste, critérios, real × simulado × mock |
| [docs/ARQUITETURA.md](docs/ARQUITETURA.md) | componentes, contratos, decisões de projeto |
| [docs/MODELOS_MATEMATICOS.md](docs/MODELOS_MATEMATICOS.md) | seleção, desconto, detecção de mudança, estatística |
| [docs/BENCHMARK.md](docs/BENCHMARK.md) | metodologia e limitações do experimento |
| [docs/HIPOTESES.md](docs/HIPOTESES.md) | o que foi sustentado, refutado ou está em aberto |
| [docs/TRABALHOS_RELACIONADOS.md](docs/TRABALHOS_RELACIONADOS.md) | literatura e onde pode estar a contribuição |
| [docs/AUDITORIA.md](docs/AUDITORIA.md) | auditoria técnica e defeitos corrigidos |
| [docs/AUDITORIA_SEGURANCA.md](docs/AUDITORIA_SEGURANCA.md) | auditoria de credenciais |
| [docs/AUDITORIA_ENGENHARIA.md](docs/AUDITORIA_ENGENHARIA.md) | auditoria de engenharia (P0–P4) e dívidas técnicas |
| [docs/PRIVACIDADE.md](docs/PRIVACIDADE.md) | metadados pessoais no histórico |
| [docs/SOLUCAO_DE_PROBLEMAS.md](docs/SOLUCAO_DE_PROBLEMAS.md) | erros comuns |
| [docs/FAQ.md](docs/FAQ.md) | perguntas frequentes |
| [docs/DOCUMENTO_MESTRE.md](docs/DOCUMENTO_MESTRE.md) | visão e diretrizes originais |
| [docs/IMPLANTACAO.md](docs/IMPLANTACAO.md) | arquitetura da demonstração antiga em Pyodide (não hospedada) |
| [PUBLIC_DEMO.md](PUBLIC_DEMO.md) | segurança da vitrine e opções de hospedagem |
| [DEMO_GUIDE.md](DEMO_GUIDE.md) | os 7 cenários e o que é real ou controlado |
| [benchmarks/results/WEB_LOAD.md](benchmarks/results/WEB_LOAD.md) | carga medida na API da vitrine |

## 16. Licença

**Ainda não definida.** O código está visível, mas, juridicamente, **todos os direitos estão reservados** ao autor até a escolha da licença. As alternativas (MIT, Apache-2.0, GPL, AGPL, proprietária) e suas consequências estão em [docs/LICENCA.md](docs/LICENCA.md).

---

Maestro é uma das primeiras demonstrações públicas da **TAKIMISHI**, que mantém outros projetos de pesquisa e desenvolvimento não descritos aqui.
