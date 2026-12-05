# Maestro — Adaptive Coordination Core

**Language:** English · [Português (Brasil)](README.pt-BR.md)

[![CI](https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue)
![Runtime dependencies](https://img.shields.io/badge/runtime%20dependencies-none-brightgreen)
![License](https://img.shields.io/badge/license-pending-lightgrey)

A Python library that coordinates **specialists**: models, tools or services that know how to solve certain kinds of
task. For each task, Maestro:

* decides who should solve it, based on observed performance, statistical uncertainty, cost and latency;
* runs it with a circuit breaker and, when configured, a timeout and a budget; specialists can run **in isolated
  processes**, with a timeout that actually terminates the process;
* evaluates the result and learns from it;
* when a memory store is configured, records every decision with integrity verification.

The project also provides a validation gate (`PolicyGate`): with it, a learned policy only replaces the stable one
after a statistical test on a separate set. Using the gate is optional and explicit; the core never triggers it on its own.

> **Version 0.9.0, an experimental but testable project.** A TAKIMISHI initiative.
> The code is tested on Linux, Windows and macOS by CI. The experimental results come from **simulated specialists**,
> and integration with real AI models **has not been validated yet**. Read [Limitations](#11-known-limitations) before
> drawing conclusions.

## Multi-model platform (v0.9)

```bash
# Windows: double-click scripts\start\maestro.bat · macOS: double-click scripts/start/maestro.command · Linux:
sh scripts/start/maestro.sh                # installs on first run and opens http://127.0.0.1:8100/
maestro-platform --simulator --open        # no keys: SIMULATED providers, labeled on screen
```

It runs **on your own computer** (there is no hosted service). Connect providers (OpenAI, Anthropic, Gemini, DeepSeek,
xAI and **Microsoft Azure OpenAI / AI Foundry** — [docs/AZURE_INTEGRATION.md](docs/AZURE_INTEGRATION.md), in Portuguese)
with your own API key (encrypted locally) and use several models together: single, parallel with comparison,
sequential, cross-review, consolidation, teams, **live answers with cancellation**, **explainable automatic routing**,
**plans** (task breakdown), **workflows** with human approval and **per-project memory**. It includes 2FA, backup and
restore. **The interface is available in English and Brazilian Portuguese** (language selector in the header; the
choice is remembered).

**Honest status:** integration with real providers is implemented and tested against protocol simulators; validation
with real calls has not been completed yet ([docs/en/PROVIDERS.md](docs/en/PROVIDERS.md#status-of-validation-with-real-providers)).
**First use, step by step (Windows/macOS/Linux): [docs/en/FIRST_USE.md](docs/en/FIRST_USE.md)** ·
**Autonomous project validation (MAVE): [docs/en/MAVE.md](docs/en/MAVE.md)** ·
Installation: [docs/en/INSTALL.md](docs/en/INSTALL.md) · Providers: [docs/en/PROVIDERS.md](docs/en/PROVIDERS.md) ·
Platform architecture and API: [docs/en/PLATFORM.md](docs/en/PLATFORM.md) · Glossary: [docs/GLOSSARY.md](docs/GLOSSARY.md) ·
All English documentation and its translation status: [docs/en/README.md](docs/en/README.md).

![Platform](docs/figures/plataforma.png)

## Validate a project from the dashboard (MAVE) — step by step

```bash
pip install -e ".[platform]"                                   # or: sh scripts/start/maestro.sh
MAESTRO_MAVE_LOCAL_ROOTS="$HOME/projects" maestro-platform --open   # allows only this folder for local analysis
```

1. Create an account on the start screen (it stays on your computer only).
2. Under **Autonomous Validation (MAVE)** → **New project**: name, source (`local:/path/to/project`, `maestro` or a Git
   repository) and permissions (run code, fix with a file limit, internet, install dependencies).
3. Describe the goal (e.g. "quality and tests") and click **Start validation**. The screen follows the run to the end
   and opens the report: plan, evidence, architecture (Python and, by textual reading, JS/TS/Go/Rust/Java/C#),
   dependency ecosystems, diagnoses (always **HYPOTHESIS** or **INCONCLUSIVE**) and fixes with their diff.
4. On the **Dashboard**: the status of each project, alerts and **proposals awaiting your decision**. "View diff and
   impact" opens the report; **Approve** applies the fix only to the proposal's files, in a new run with regression
   tests and automatic rollback; **Reject** changes nothing and is recorded.
5. **Technical memory**: what MAVE learned about each project, with a button to invalidate records.

There is no published MAESTRO website: the platform runs locally. Details and limits: [docs/en/MAVE.md](docs/en/MAVE.md).

## Try it in 2 minutes

```bash
git clone https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-.git maestro && cd maestro
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e .
python -m maestro scenario all                   # 7 real scenarios in the terminal
python -m maestro serve                          # interactive showcase at http://127.0.0.1:8000/
```

No API key, account or external dependency. The showcase shows the **real** core coordinating specialists in **real
processes**: explained routing, parallel execution, failure, a timeout that kills the process, circuit breaker, restart
and a memory that detects tampering. The specialists are **deterministic or simulated**: no language model is used.
Guide: [DEMO_GUIDE.md](DEMO_GUIDE.md) (Portuguese) · Showcase security and hosting: [PUBLIC_DEMO.md](PUBLIC_DEMO.md) (Portuguese).

![Maestro showcase](docs/figures/vitrine.png)

Start with: [Quickstart](docs/en/QUICKSTART.md) · [Architecture](docs/en/ARCHITECTURE.md) · [Install](docs/en/INSTALL.md) ·
[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Roadmap](docs/en/ROADMAP.md)

---

## Contents

1. [What Maestro does (and does not do)](#1-what-maestro-does-and-does-not-do)
2. [Getting started](#2-getting-started)
3. [Architecture](#3-architecture)
4. [Repository layout](#4-repository-layout)
5. [Requirements and compatibility](#5-requirements-and-compatibility)
6. [Installation](#6-installation)
7. [Configuration](#7-configuration)
8. [Usage](#8-usage)
9. [Tests](#9-tests)
10. [Benchmark: measured results](#10-benchmark-measured-results)
11. [Known limitations](#11-known-limitations)
12. [Security](#12-security)
13. [Reporting bugs and contributing](#13-reporting-bugs-and-contributing)
14. [Roadmap](#14-roadmap)
15. [Documentation](#15-documentation)
16. [License](#16-license)

---

## 1. What Maestro does (and does not do)

Every capability has an explicit classification:

| Capability | Status | Where |
|---|---|---|
| Coordinator core: candidate discovery, routing, isolated execution, evaluation, retry | IMPLEMENTED and tested | [`coordinator.py`](src/maestro/coordinator.py) |
| Timeout, circuit breaker, budget (with observed cost and atomic reservation), per-task cost and latency limits | IMPLEMENTED and tested | [`resilience.py`](src/maestro/resilience.py), [`coordinator.py`](src/maestro/coordinator.py) |
| **Process isolation for specialists**: effective timeout (terminate → kill), bounded restart, heartbeat, JSON messages, memory/CPU limits (POSIX) | IMPLEMENTED and tested with real processes | [`isolation.py`](src/maestro/isolation.py) |
| **Thread-safe core** (same instance) | IMPLEMENTED and tested (2–100 threads) | [`coordinator.py`](src/maestro/coordinator.py) |
| Structured (JSON) logs with secret masking; core `status()` | IMPLEMENTED and tested | [`observability.py`](src/maestro/observability.py) |
| CLI: `python -m maestro demo`, `doctor`, `scenario`, `serve`, `bench` | IMPLEMENTED and tested | [`__main__.py`](src/maestro/__main__.py) |
| **Local interactive showcase**: 7 real scenarios, protected HTTP API, web interface | IMPLEMENTED and tested (API, security, Chromium desktop/mobile); **not hosted** | [`showcase.py`](src/maestro/showcase.py), [`server.py`](src/maestro/server.py), [PUBLIC_DEMO](PUBLIC_DEMO.md) |
| Production verifier separate from the answer key (retry and learning without a known correct answer) | IMPLEMENTED and tested | [`coordinator.py`](src/maestro/coordinator.py) |
| Adaptive routing: discounted Thompson sampling, hierarchical sharing, cost and latency penalties | IMPLEMENTED, tested and **experimentally validated** (simulation) | [`routing.py`](src/maestro/routing.py) |
| Performance change detection (Page-Hinkley scaled by each specialist's variance) | IMPLEMENTED, tested and **experimentally validated** (simulation) | [`routing.py`](src/maestro/routing.py), [evaluation](benchmarks/results/DETECTOR.md) |
| Baseline strategies: single model, fixed rules, FrugalGPT-style cascade | IMPLEMENTED and tested | [`routing.py`](src/maestro/routing.py), [`benchmark.py`](src/maestro/benchmark.py) |
| Persistent SQLite memory: schema migration, tamper-evident hash chain, namespaces, backup, expiry, concurrency | IMPLEMENTED and tested | [`memory.py`](src/maestro/memory.py) |
| Policy validation gate with rollback | IMPLEMENTED and tested | [`policy.py`](src/maestro/policy.py) |
| Durable work queue (SQLite, one host): leases with fencing, idempotent keys, dead-letter, external effects run at most once (`queue.effect`); delivery is at-least-once, **not** exactly-once execution | IMPLEMENTED and tested (real process kills) | [`workqueue.py`](src/maestro/workqueue.py) |
| Multi-tenant isolation (tenant = account), complete export and deletion with no residual data | IMPLEMENTED and tested over HTTP (all ID routes, concurrency, restart) | [`platform/services.py`](src/maestro/platform/services.py), [`tests/test_tenant_isolation.py`](tests/test_tenant_isolation.py) |
| Cost state on every provider call (`confirmed`, `possibly_billed`, `not_executed`); a call that may have been billed is never recorded as zero and never retried | IMPLEMENTED and tested (no real provider call) | [`platform/orchestrator.py`](src/maestro/platform/orchestrator.py), [`platform/providers.py`](src/maestro/platform/providers.py) |
| Health endpoints `/metrics`, `/api/live`, `/api/ready` | IMPLEMENTED and tested (`/metrics` was unreachable before 2026-12-05) | [`server.py`](src/maestro/server.py) |
| Real exact tools (arithmetic, sorting, text, logic) with input limits | IMPLEMENTED and tested | [`specialists.py`](src/maestro/specialists.py) |
| Adapters for OpenAI-format and Anthropic APIs | PARTIAL: tested only against a local server that mimics the protocols | [`adapters.py`](src/maestro/adapters.py) |
| Epistemic knowledge base (fact, hypothesis, inference) and interventional alarm test | EXPERIMENTAL: minimal scope | [`knowledge.py`](src/maestro/knowledge.py) |
| Secret masking in errors and logs; configuration validation | IMPLEMENTED and tested | [`redact.py`](src/maestro/redact.py), [`config.py`](src/maestro/config.py) |
| **MAVE — autonomous project validation**: architecture model (Python AST; textual reading for JS/TS/Go/Rust/Java/C#), dependency ecosystems, causal diagnosis as hypotheses, proportional and reversible fixes, explicit human approval, technical memory, dashboard | IMPLEMENTED and tested locally and in CI (no AI model involved) | [`platform/mave*.py`](src/maestro/platform/), [docs/en/MAVE.md](docs/en/MAVE.md) |
| Bilingual platform interface (English / Brazilian Portuguese) | IMPLEMENTED and tested (Chromium; phone, tablet, desktop) | [`web/i18n.js`](src/maestro/web/i18n.js) |
| Old in-browser demo (Pyodide, no process isolation) | EXPERIMENTAL: local only, not hosted | [`site/`](site/), [`scripts/serve_site.py`](scripts/serve_site.py) |
| Use with real AI models | PLANNED; not validated for lack of credentials | [Roadmap](docs/en/ROADMAP.md) |
| Breaking goals into subtasks (core library) | PLANNED | [Roadmap](docs/en/ROADMAP.md) |
| Structural causal graphs and probabilistic inference | PLANNED | [Roadmap](docs/en/ROADMAP.md) |
| Comparison with RouteLLM and with the original FrugalGPT | PLANNED | [docs/TRABALHOS_RELACIONADOS.md](docs/TRABALHOS_RELACIONADOS.md) (Portuguese) |

**Maestro is not an AI model**, the core does not interpret natural language, and it is not a hosted web service. It is
a library (with an optional local web showcase and a local multi-model platform) that you call from your code.

## 2. Getting started

Linux/macOS. On Windows, see [section 6](#6-installation).

```bash
git clone https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-.git maestro
cd maestro
python3 -m venv .venv && source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
python -m maestro doctor      # checks the environment
python -m maestro demo        # real demo: isolated processes, real failures, router decisions
python examples/quickstart.py
pytest
```

`python -m maestro demo` puts four specialists in isolated processes. One is exact, one is slow, one **hangs** (the
timeout really terminates the process) and one **dies** every 3 calls (it is restarted automatically). The demo shows
the router's decisions, the state of each process and the integrity of the memory.

Real output of `python examples/quickstart.py` (Linux, Python 3.13; the labels come from the example and are in Portuguese):

```
tarefas: 200  acurácia: 0.985  custo médio: 0.470
escolhas nas últimas 50 tarefas: exato=44 instavel=6
integridade da memória: {'sqlite': True, 'chain': True, 'first_bad_row': None, 'schema_version': 2}
  exato     qualidade média=0.99 incerteza=0.014 utilidade esperada=0.960
  instavel  qualidade média=0.86 incerteza=0.110 utilidade esperada=0.853
```

The example makes two specialists compete: an exact tool and a function that is wrong on purpose. The router learns to
prefer the correct one, and the memory confirms its own integrity ("tarefas" = tasks, "acurácia" = accuracy, "custo
médio" = mean cost). Measured `pytest` result on 2026-11-29 (Linux, Python 3.13, with Playwright and Chromium):
`987 passed, 8 skipped`. Without Playwright, the browser tests are skipped; on Windows/macOS some POSIX-specific tests
are skipped as well (in CI, Windows/Python 3.13: `945 passed, 15 skipped`, measured on PR #21). Part of the count are
generated cases from the property-based and fuzz tests, not individually written tests.

## 3. Architecture

```
             ┌──────────────────────────── Coordinator ─────────────────────────────┐
  Task ────► │ 1. candidates: declared domain, available, circuit closed,           │
             │    within max_cost / max_latency                                      │
             │ 2. Router.select(task, candidates) ──► (chosen, scores)               │
             │ 3. Specialist.solve(task) with timeout  [exception ≠ core crash]     │
             │ 4. Evaluator (answer key, measures)  ·  Verifier (production, decides)│
             │ 5. Router.update(...)  →  online learning                             │
             │ 6. ExperienceStore (SQLite, hash chain) + audit log (JSONL)           │
             │ 7. technical failure with attempts and budget left? back to step 2    │
             └───────────────────────────────────────────────────────────────┬──────┘
                                                                             ▼
                                                                          Outcome
  PolicyGate: validates a new router state on a separate set → promote or reject (rollback)
```

| Module | Responsibility | Input → Output |
|---|---|---|
| [`types.py`](src/maestro/types.py) | `Task`, `Outcome`, `Decision`, `Evaluation` | — |
| [`specialists.py`](src/maestro/specialists.py) | `Specialist` interface; `ToolSpecialist` (real), `SimulatedSpecialist` (benchmark), `FunctionSpecialist` | `Task` → `SpecialistOutput` |
| [`adapters.py`](src/maestro/adapters.py) | `LLMSpecialist` + HTTP backends (OpenAI-compatible, Anthropic), standard library only | `Task` → prompt → typed answer |
| [`routing.py`](src/maestro/routing.py) | `FixedRouter`, `RuleBasedRouter`, `AdaptiveRouter`, `CascadeRouter`, `PageHinkley` | candidates → choice + scores |
| [`coordinator.py`](src/maestro/coordinator.py) | Core: orchestrates everything above | `Task` → `Outcome` |
| [`evaluation.py`](src/maestro/evaluation.py) | Evaluator, metrics, 95% CI, permutation test, Holm correction | `Outcome`s → metrics |
| [`memory.py`](src/maestro/memory.py) | `ExperienceStore`: episodes, events, snapshots, policy audit | — |
| [`policy.py`](src/maestro/policy.py) | `PolicyGate` | candidate router → promote/reject |
| [`knowledge.py`](src/maestro/knowledge.py) | `KnowledgeBase` with epistemic states | — |
| [`resilience.py`](src/maestro/resilience.py) | `run_with_timeout` (thread; does not interrupt), `CircuitBreaker` | — |
| [`isolation.py`](src/maestro/isolation.py) | `IsolatedSpecialist`: specialist in its own process, effective timeout, restart | `Task` → JSON → child process → JSON |
| [`faults.py`](src/maestro/faults.py) | Specialists with **injected** faults (hang, die, exhaust memory) for tests and demo | — |
| [`observability.py`](src/maestro/observability.py), [`__main__.py`](src/maestro/__main__.py) | JSON logs; `demo`/`doctor`/`bench` CLI | — |
| [`redact.py`](src/maestro/redact.py), [`config.py`](src/maestro/config.py) | Secret masking; configuration validation | — |
| [`tasks.py`](src/maestro/tasks.py) | Task generator with an independent answer key | — |
| [`benchmark.py`](src/maestro/benchmark.py) | The Intelligence Routing Challenge (`maestro-bench` CLI) | seeds → `RESULTS.md`/JSON |
| [`demo.py`](src/maestro/demo.py) | JSON API of the local demo | — |
| [`platform/`](src/maestro/platform/) | Local multi-model platform (accounts, encrypted keys, orchestration modes, routing, plans, workflows, memory) and MAVE (`mave.py`, `mave_arch.py`, `mave_langs.py`, `mave_eco.py`, `mave_diag.py`) | HTTP API → JSON |
| [`web/`](src/maestro/web/) | Platform and showcase interfaces; `i18n.js` holds the centralized English/Portuguese dictionary | — |

Details: [docs/en/ARCHITECTURE.md](docs/en/ARCHITECTURE.md) and, in Portuguese, [docs/ARQUITETURA.md](docs/ARQUITETURA.md).
The mathematics of selection is in [docs/MODELOS_MATEMATICOS.md](docs/MODELOS_MATEMATICOS.md) (Portuguese).

**Supported languages for MAVE's architecture analysis:** Python (AST, with file:line evidence for each dependency);
JavaScript, TypeScript, Go, Rust, Java and C# (textual, per-language patterns; imports with computed paths are reported
as unresolved, never as confirmed dependencies). **Dependency ecosystems detected:** npm, pnpm, Yarn, pip, Poetry, uv,
Maven, Gradle, Cargo, Go modules and NuGet (manifest/lockfile consistency checks that can be verified by reading files;
version resolution and non-Python vulnerability audits require each ecosystem's own tools and are reported as "not verified").

## 4. Repository layout

```
.
├── src/maestro/            # library (core without runtime dependencies) and platform/ (web platform and MAVE)
├── tests/                  # 36 pytest test files + conftest.py (categories)
│   └── e2e/                # browser test (optional)
├── examples/quickstart.py  # first contact, no network or credentials
├── benchmarks/results/     # versioned benchmark results (RESULTS.md, results.json, summary.json, MAVE_BENCH.md)
├── docs/                   # technical documentation (Portuguese); docs/en/ (English); docs/GLOSSARY.md (bilingual)
├── scripts/                # perf.py, evaluate_detector.py, bench_mave.py, mutation_check.py, local demo
├── site/                   # source of the local demo (HTML/CSS/JS)
├── public/                 # demo generated by scripts/build_site.py (verified in CI)
├── .github/                # CI, issue and PR templates
├── pyproject.toml          # package, [dev], [e2e] and [platform] extras, ruff, pytest markers
├── .env.example            # variable names (no values)
├── .gitleaks.toml, .pre-commit-config.yaml   # secret scanning
├── CHANGELOG.md, ROADMAP.md, CONTRIBUTING.md, CODE_OF_CONDUCT.md, SECURITY.md
└── vercel.json             # only the source of the security headers applied by the local server
```

## 5. Requirements and compatibility

* **Python 3.10, 3.11, 3.12 or 3.13.**
* **No runtime dependencies** for the core. Standard library only, including `sqlite3`. The platform adds `cryptography` (`[platform]` extra).
* **Development** (`dev` extra): `pytest`, `pytest-cov`, `ruff`. **Browser** (`e2e` extra, optional): `playwright`.
* **Systems verified by CI** ([workflow](.github/workflows/ci.yml)):
  * Linux (Ubuntu) with Python 3.10 to 3.13;
  * Windows and macOS with Python 3.10 and 3.13.
* Other platforms are not declared compatible.

## 6. Installation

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

Without Git: *Code → Download ZIP* on the repository page. Full guide: [docs/en/INSTALL.md](docs/en/INSTALL.md).
Common problems (Portuguese): [docs/SOLUCAO_DE_PROBLEMAS.md](docs/SOLUCAO_DE_PROBLEMAS.md).

## 7. Configuration

**Nothing needs to be configured** to run the examples, tests and benchmark.

Environment variables are only needed for the LLM adapters or to pin the memory database:

```bash
cp .env.example .env      # Windows: copy .env.example .env
```

| Variable | Use |
|---|---|
| `MAESTRO_ENV` | `development` (default), `staging`, `production` |
| `MAESTRO_DB_PATH` | SQLite path (required outside `development`) |
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` | only if you use these providers |

`.env` is ignored by Git, and a test guarantees it. To validate the configuration without exposing values:

```python
from maestro.config import load_config
print(load_config().describe())
```

Details (Portuguese): [docs/CONFIGURACAO.md](docs/CONFIGURACAO.md).

## 8. Usage

**In your application.** This is the code that `examples/quickstart.py` itself exercises:

```python
from maestro import AdaptiveRouter, Coordinator, ExperienceStore, Task, ToolSpecialist

with ExperienceStore("maestro.sqlite3", namespace="my-app") as memory:
    core = Coordinator([ToolSpecialist()], AdaptiveRouter(change_detection=True), memory=memory,
                       max_attempts=2, default_timeout=10, budget=100.0)
    r = core.run(Task("t1", "math.arith", "17 * 23", expected=391))
    print(r.specialist, r.value, r.success, r.error_kind)   # exact_tools 391 True None
    print(memory.check_integrity())
```

**With a language model.** For example, a local OpenAI-compatible server, without a key:

```python
from maestro.adapters import LLMSpecialist, OpenAICompatibleBackend
llm = LLMSpecialist("local", ("math", "logic"),
                    OpenAICompatibleBackend(model="your-model", base_url="http://localhost:8080/v1", api_key_env=None))
```

> This integration is tested only against a fake server. See [docs/API.md](docs/API.md) (Portuguese).

**Benchmark:**

```bash
maestro-bench --seeds 10 --extras --out results   # full experiment, ≈ 1 min
maestro-bench --seeds 3 --scenarios drift         # a single scenario
```

**MAVE analyzer benchmark** (synthetic projects with a fixed seed; time, CPU, memory, dashboard concurrency):

```bash
python scripts/bench_mave.py                      # writes benchmarks/results/MAVE_BENCH.md
```

**Local in-browser demo** (optional, needs internet to download Pyodide from the CDN):

```bash
python scripts/build_site.py && python scripts/serve_site.py --port 8000   # http://127.0.0.1:8000/
```

More in [docs/EXECUCAO.md](docs/EXECUCAO.md) (Portuguese).

## 9. Tests

| Category | Command | What it checks |
|---|---|---|
| All | `pytest` | measured on 2026-12-05: `1361 passed, 9 skipped` (≈ 5 min, Linux, with Chromium) |
| Isolation | `pytest -m isolation` | real processes: exception, death, infinite loop, hang, ignored SIGTERM, memory, restart, broken pipe, invalid message, parallelism |
| Concurrency | `pytest -m concurrency` | 2/10/50/100 threads on the same instance; contended budget; snapshots during operation; stress |
| Recovery | `pytest -m recovery` | process killed (SIGKILL) during writes; corrupted file and page; backup restore |
| Experience | `pytest -m ux` | `doctor`, `demo`, invalid arguments, JSON logs |
| Unit | `pytest -m unit` | isolated modules |
| Integration | `pytest -m integration` | core + memory + policies; adapters against a local HTTP server; README example |
| Security | `pytest -m security` | input limits, malicious snapshots, secret masking, ignored `.env`, malicious inputs |
| Regression | `pytest -m regression` | defects found in the audits |
| Performance | `pytest -m performance -s` | core and memory throughput (loose thresholds) |
| Benchmark | `pytest -m benchmark` | reproducibility and the oracle as an upper bound |
| Browser | `pytest -m e2e` | optional; requires Playwright (and local Pyodide for the old demo); includes the English/Portuguese interface tests |
| Mutation | `python scripts/mutation_check.py` | critical controls: 84/84 mutants detected (2026-12-05) |
| Coverage | `pytest --cov=maestro` | CI requires ≥ 80%; 83% measured (Windows, Python 3.13, 2026-11-29) |
| Static | `ruff check src tests scripts examples` | — |

What is **real**, **simulated** and **mocked** in each category, with prerequisites, procedure and pass criteria
(Portuguese): [docs/TESTES.md](docs/TESTES.md).

## 10. Benchmark: measured results

*The Intelligence Routing Challenge*:

* 11 scenarios, 6 strategies, 10 seeds;
* 95% confidence interval;
* paired permutation test with Holm correction.

**Simulated specialists.** Utility per task = `correct − 0.05·cost − 0.1·latency`. Full tables:
[benchmarks/results/RESULTS.md](benchmarks/results/RESULTS.md). Methodology (Portuguese): [docs/BENCHMARK.md](docs/BENCHMARK.md).

| Scenario | A. single model | B. fixed rules | C. adaptive | C+ with detection | Cascade | Oracle |
|---|---|---|---|---|---|---|
| stable | 0.569 | **0.894** | 0.891 | 0.891 | 0.867 | 0.894 |
| abrupt degradation | 0.559 | 0.718 | 0.766 | 0.781 | **0.788** | 0.803 |
| gradual degradation | 0.567 | 0.765 | 0.790 | 0.802 | **0.805** | 0.817 |
| drop and recovery | 0.564 | 0.803 | 0.802 | 0.812 | **0.824** | 0.849 |
| 10% technical failures | 0.538 | **0.853** | 0.840 | 0.841 | 0.816 | 0.853 |
| limited budget | 0.139 | **0.698** | 0.676 | 0.676 | 0.444 | 0.698 |
| noisy feedback | 0.565 | 0.722 | 0.761 | 0.766 | **0.789** | 0.810 |

What the data supports, always in the simulated environment:

* **C+ beats the fixed rules when the specialists' performance changes.** Significant differences (adjusted p ≈ 0.02):
  abrupt degradation +0.064, gradual +0.038, noisy feedback +0.044. In drop-then-recovery the advantage (+0.008) **is
  not significant** since v0.3. The detector became more cautious with noisy specialists: false alarms fell from up to
  10.9 to at most 0.29 per 1000 observations. This is a documented trade-off in [DETECTOR.md](benchmarks/results/DETECTOR.md).
* It **loses slightly** in the stable environment, with technical failures and with a restricted budget. The rules
  start from the true best mapping.
* **The cascade with a verifier ties or beats C+** in the change scenarios, but loses in the others.
* Warm-starting the router from memory yields **+0.041** utility (p = 0.002).
* **No general advantage has been demonstrated.** There is also no comparison with RouteLLM or the original FrugalGPT.

To reproduce, run `maestro-bench --seeds 10 --extras --out /tmp/r`. The metrics must match the versioned ones, except
`routing_overhead_us`, which is real wall-clock time.

**MAVE analyzers** ([benchmarks/results/MAVE_BENCH.md](benchmarks/results/MAVE_BENCH.md), synthetic projects, median of
3, 4 CPUs, Python 3.13): the Python architecture model handles 3000 files in 0.82 s with a 15.7 MiB peak (it was 2.23 s
and 172.9 MiB before the optimization, with an identical result).

## 11. Known limitations

* **Simulated specialists.** The benchmark measures routing algorithms, not the quality of AI models.
* **LLM adapters not validated** with real providers. As of 2026-11-29, no provider credential is configured in the
  repository's CI secrets, so no real call has been made.
* **Answer key in the benchmark.** The router learns from an evaluation that knows the answer. In production, use
  `learn_from="verifier"`; the `noisy_feedback` scenario measures this case with a 90%-accurate verifier.
* **Effective timeout only with `IsolatedSpecialist`.** Regular specialists run in the core's process; the per-thread
  timeout does not interrupt them. Isolation costs ~90 µs per call (measured) and requires JSON-serializable inputs and outputs.
* **Memory and CPU limits** of the isolation only work on Linux/POSIX; on Windows they are ignored (with a logged event).
* **Windows/macOS (spawn):** scripts that create an `IsolatedSpecialist` need the `if __name__ == "__main__":` guard.
* **Threads and performance:** the core is thread-safe, but with pure-Python (CPU-bound) specialists the throughput
  with 8 threads (≈6,000 tasks/s) is lower than with 1 (≈25,000), because of the GIL. Threads help when specialists
  wait (network, isolated process).
* **Memory durability:** with the default `durable=False`, a process crash loses no data, but a power or operating
  system failure may lose the last transactions (never corrupt them). Use `ExperienceStore(..., durable=True)` for
  fully synchronous writes.
* **Page-Hinkley detector:** 0.16 false alarms per 1000 observations with p = 0.95, but 4.9/1000 with p = 0.80.
* **Small scale:** 4 specialists and 6 categories in the benchmark.
* **Single host:** the platform, memory and queue use local SQLite; there is no PostgreSQL backend and no horizontal scaling.
* **Policy-aware verifier attack:** a judge that knows the release rule gets ~128 lies accepted per 1000 audits under every implemented policy (simulation, 100 seeds). The CUSUM detector is off by default; `MAESTRO_CUSUM_KILL=1` turns it off immediately.
* **MAVE:** non-Python analyzers are textual (no AST); automatic fixes only through deterministic tools (ruff) — logic
  bugs are diagnosed as hypotheses, not fixed; an approval covers up to 50 files per proposal.
* **Interface languages:** English and Brazilian Portuguese. Free-form text produced by the engine that is not in the
  dictionary (for example, a tool's raw output) is shown as produced. Tested only in Chromium; no real screen reader
  (NVDA/VoiceOver), Firefox or Safari testing yet.
* **Documentation:** the main entry points are in English (see [docs/en/README.md](docs/en/README.md) for the exact
  list); the remaining technical documents are in Portuguese only.
* **No license** yet (section 16).

Full list (Portuguese): [docs/HIPOTESES.md](docs/HIPOTESES.md) and [docs/AUDITORIA.md](docs/AUDITORIA.md).

## 12. Security

* No credentials in the repository. The [audit](docs/AUDITORIA_SEGURANCA.md) covered the whole history with Gitleaks,
  TruffleHog without active verification, detect-secrets and a custom scan. CI repeats Gitleaks on every push.
* Secrets only through environment variables; persisted errors and logs go through automatic masking ([redact.py](src/maestro/redact.py)).
* Communication with isolated processes uses **JSON, never pickle**: a compromised specialist cannot execute code in
  the core through deserialization.
* MAVE never writes to remote repositories, never deploys, never edits tests to make them pass, and applies a fix
  outside the configured limit only after an explicit human approval restricted to the proposal's files.
* Optional pre-commit: `pip install pre-commit && pre-commit install`.
* **Vulnerabilities:** report privately via *Security → Report a vulnerability*, never in a public issue. Policy: [SECURITY.md](SECURITY.md).

## 13. Reporting bugs and contributing

* **Bug:** open an *issue* with the "Bug report" template. Include the exact commands, the output, the operating
  system, the Python version and the commit. Remove secrets from the output.
* **Proposal:** use the "Feature request" template, with an objective acceptance criterion.
* **Pull Request:** follow [CONTRIBUTING.md](CONTRIBUTING.md) and the PR template. Nothing is merged without human
  review and green CI. **While there is no license, code PRs cannot be merged.**
* Issues and PRs may be written in English or Portuguese.
* Conduct: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## 14. Roadmap

Next steps ([docs/en/ROADMAP.md](docs/en/ROADMAP.md)):

1. Validate the adapters with real models and a public task set.
2. Compare with RouteLLM.
3. A pool of isolated processes per specialist and an asynchronous mode.
4. Break down composite tasks.
5. Recover the detector's sensitivity in recovery scenarios without bringing back false alarms.
6. Integrate a verifier into the adaptive router.
7. Reuse the architecture in a second application.

Version history (Portuguese): [CHANGELOG.md](CHANGELOG.md).

## 15. Documentation

| Document | Content | Language |
|---|---|---|
| [docs/en/README.md](docs/en/README.md) | index of the English documentation and translation status | English |
| [docs/en/INSTALL.md](docs/en/INSTALL.md) · [docs/en/FIRST_USE.md](docs/en/FIRST_USE.md) | installation, first use of the platform | English |
| [docs/en/ARCHITECTURE.md](docs/en/ARCHITECTURE.md) · [docs/en/PLATFORM.md](docs/en/PLATFORM.md) | core architecture; platform architecture, API and security | English |
| [docs/en/MAVE.md](docs/en/MAVE.md) | autonomous validation: capabilities, states, audits, benchmarks, limits | English |
| [docs/en/PROVIDERS.md](docs/en/PROVIDERS.md) | AI providers, protocols, validation status | English |
| [docs/en/LICENSING.md](docs/en/LICENSING.md) | license options and recommendation (decision pending) | English |
| [docs/GLOSSARY.md](docs/GLOSSARY.md) | bilingual terminology | English / Portuguese |
| [docs/INSTALACAO.md](docs/INSTALACAO.md) · [docs/CONFIGURACAO.md](docs/CONFIGURACAO.md) · [docs/EXECUCAO.md](docs/EXECUCAO.md) | detailed installation, configuration, execution | Portuguese |
| [docs/API.md](docs/API.md) · [docs/TESTES.md](docs/TESTES.md) · [docs/ARQUITETURA.md](docs/ARQUITETURA.md) | public API, test categories, detailed architecture | Portuguese |
| [docs/MODELOS_MATEMATICOS.md](docs/MODELOS_MATEMATICOS.md) · [docs/BENCHMARK.md](docs/BENCHMARK.md) · [docs/HIPOTESES.md](docs/HIPOTESES.md) | mathematics, benchmark methodology, hypotheses | Portuguese |
| [docs/AUDITORIA.md](docs/AUDITORIA.md) · [docs/AUDITORIA_SEGURANCA.md](docs/AUDITORIA_SEGURANCA.md) · [docs/AUDITORIA_ENGENHARIA.md](docs/AUDITORIA_ENGENHARIA.md) | technical, credential and engineering audits | Portuguese |
| [docs/pt-BR/README.md](docs/pt-BR/README.md) | index of the full Portuguese documentation | Portuguese |
| [docs/maturidade/DOCUMENTO_EXECUTIVO.md](docs/maturidade/DOCUMENTO_EXECUTIVO.md) · [RELATORIO_FASE_FINAL.md](docs/maturidade/RELATORIO_FASE_FINAL.md) · [DEMONSTRACAO_B2B.md](docs/maturidade/DEMONSTRACAO_B2B.md) | executive summary (what is validated, simulated, blocked); final-phase report; B2B demo with 10 synthetic companies, including the 6 where Maestro loses to fixed rules | Portuguese |

## 16. License

**Not defined yet.** The code is visible but, legally, **all rights are reserved** by the author until a license is
chosen. The alternatives (MIT, Apache-2.0, GPL, AGPL, proprietary) and their consequences:
[docs/en/LICENSING.md](docs/en/LICENSING.md) (English) · [docs/LICENCA.md](docs/LICENCA.md) (Portuguese).

---

Maestro is one of the first public demonstrations of **TAKIMISHI**, which maintains other research and development
projects not described here.
