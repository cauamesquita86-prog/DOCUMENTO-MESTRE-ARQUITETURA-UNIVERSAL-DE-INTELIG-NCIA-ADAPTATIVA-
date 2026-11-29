# MAVE — MAESTRO's Autonomous Validation Engine

**Language:** English · [Português (Brasil)](../MAVE.md)

You choose a project, describe what you want validated and MAVE does the rest: it discovers the architecture, plans,
runs, verifies independently, fixes what you authorized, re-runs the tests and delivers an evidence-based report.
Interface: **Validation** (phone or computer). Command line: `python scripts/mave_run.py`.

## MAVE 2.0 (2026-11-29)

| Capability | How it works | Honest limit |
|---|---|---|
| **Architecture model** (`mave_arch.py`) | Python import graph built from the AST; each dependency keeps its `file:line`; distinguishes deferred imports (inside a function) from load-time imports; cycles (Tarjan), direct/transitive dependents, tests that exercise each module, external dependencies, entry points, change risk | Python and static imports only for this model; calls and dynamic imports are not seen |
| **Causal diagnosis** (`mave_diag.py`) | extracts failures from the **complete** output; groups failures with the same signature as a probable common cause; links them to the component through the model; each problem has evidence, alternatives, confidence, fix risks and how to prove it | everything starts as a **HYPOTHESIS**; without an explanatory message → **INCONCLUSIVE**; heuristic, no AI |
| **Explained plan** | requirement, level of proof, acceptance criterion, dependencies, authorizations and risk per step; **uncertainty is declared** when the goal is not recognized | interpretation is still vocabulary-based (Portuguese and English) |
| **Proportional and reversible fix** | target = only the flagged files, **minus** tests, **minus** files already changed by someone else, **minus** files no test exercises; above `max_fix_files` it becomes a **proposal AWAITING AUTHORIZATION** with an impact analysis; after the fix: re-verification + regression; if the regression fails → **only the fix's own files are rolled back** | fixes only through a deterministic tool; logic bugs are diagnosed, not fixed |
| **Independent verification of the fix** | `verify_fix` compares before × after × regression: APPROVED · PARTIALLY VALIDATED · REJECTED → ROLLED BACK · INCONCLUSIVE · AWAITING AUTHORIZATION · NOT EXECUTED | — |
| **Lint according to the project** | with the project's configuration, its own rules; **without** configuration, only real-error rules (`E9,F63,F7,F82`), not style | — |
| **Reproducible environment** | checks the declared dependencies; with the **install dependencies** permission, installs them in an isolated virtual environment (never into the system Python); records a fingerprint (`pip freeze`) | requirements.txt/pyproject; other ecosystems are detected (2.1) but not installed |
| **Technical memory** (database v5) | per project: hypotheses (recurrence counted; ≥3 → "recurring pattern", never "confirmed"), fixes confirmed **in this** project, rejected strategies; shown as context; can be invalidated from the interface | never applied automatically nor carried to another project |
| **Traceability** | version = commit **+ uncommitted changes** (with a hash); permissions used; MAVE version; leaves no `__pycache__` in the project | — |
| **Permissions** | read · run · fix (with a file limit) · internet · install · budget — independent | remote write, commit, PR and deployment: **not implemented** (unavailable) |

### MAVE 2.2 — dashboard, explicit decision on proposals, accessibility and benchmark (2026-11-29)

| Capability | How it works | Honest limit |
|---|---|---|
| **Dashboard** (`GET /api/mave/overview`, "Dashboard" section) | per project: latest run, version and results; totals of checks, hypotheses and fixes; **proposals awaiting a decision**; decisions made; alerts (failed run, report that failed the independent check, failed check, provider connection with a problem); integrations, separating the official endpoint from a custom endpoint (the simulator does **not** count as real) | only aggregates what is recorded; estimates nothing |
| **Approve / reject a proposal** (`POST /api/mave/runs/<id>/fixes/<n>/decide`) | an explicit action, with confirmation: **approve** starts a new run in which the fix may touch **only the proposal's files** (anything the tool changes outside them is undone), with re-verification, regression and selective rollback; **reject** changes nothing and records "rejected strategy — human decision" in memory. Each proposal is decided **once**; one account cannot decide another account's proposals; everything goes to the audit log. The API decision values are `aprovar` (approve) and `rejeitar` (reject) | an approval covers the proposal's file list (up to 50) |
| **Accessibility** | axe-core 4.10 (WCAG 2 A/AA) with no violations on the sign-in screen, the empty application and the filled dashboard + report, on desktop and mobile; fixed: long scrollable outputs did not receive keyboard focus (`scrollable-region-focusable`); approval tested **by keyboard** at 390, 820 and 1440 px | no real screen reader (NVDA/VoiceOver) tested; Firefox and Safari not tested |
| **Bilingual interface** (`web/i18n.js`) | every label, message, dialog, status and engine-generated check title shown in the interface is available in English and Brazilian Portuguese; stored data and API values stay unchanged | free-form text that is not in the dictionary (e.g. raw tool output) is shown as produced |

**Reproducible benchmark** (`python scripts/bench_mave.py`, synthetic projects with a fixed seed; result in
[`benchmarks/results/MAVE_BENCH.md`](../../benchmarks/results/MAVE_BENCH.md)). Bottleneck found and fixed in the Python
model: the syntax trees of all files were kept in memory until the end of the scan. Now only the import statements are kept.

| Python model, synthetic project | before: time / peak memory | after: time / peak memory |
|---|---|---|
| 50 files | 0.019 s / 2.9 MiB | 0.017 s / 0.35 MiB |
| 500 files | 0.192 s / 28.5 MiB | 0.150 s / 2.3 MiB |
| 3000 files | 2.23 s / 172.9 MiB | 0.82 s / 15.7 MiB |

Same machine (4 CPUs, Python 3.13), median of 3. The old code (from `main`) and the new one produce an **identical**
result on MAESTRO and on TRADW (A/B comparison on the same tree). The dashboard with 200 runs answers in ~2 ms; 8
concurrent readers × 20 reads finished without errors (median latency 25 ms, p95 50 ms). The benchmark measures time
without `tracemalloc` and memory in a separate run: with the tracer enabled, the time is inflated several times over.

### MAVE 2.1 — other languages and ecosystems (2026-11-29)

| Capability | How it works | Honest limit |
|---|---|---|
| **Other languages** (`mave_langs.py`) | analyzers registered by file extension: JavaScript/TypeScript (`import`, `export … from`, `require`, `import()`), Go (`go.mod` + packages), Rust (`mod`, `use crate::`), Java (`import`, by package path), C# (`using` × declared `namespace`). Each dependency keeps its `file:line`, its kind (**static** or **dynamic**) and its basis (**textual**). Imports with a computed path (`import(variable)`, `require(expr)`, `Class.forName`) go to **unresolved**, never to the graph. Cycles only consider static edges | **textual** reading, not AST: reflection, dependency injection, aliases (tsconfig `paths`, bundler) and generated code are not seen |
| **Ecosystems** (`mave_eco.py`) | detects npm, pnpm, Yarn, pip, Poetry, uv, Maven, Gradle, Cargo, Go and NuGet through manifests and lockfiles; reports inconsistencies **verifiable by reading**: lockfiles of different managers at the same time, `packageManager` different from the lockfile, a declared dependency missing from `package-lock.json`, dependencies without a lockfile, `go.mod` without `go.sum`, a Rust binary without `Cargo.lock`, Poetry without `poetry.lock`, `requirements.txt` without versions | actual version resolution and vulnerabilities outside Python require each ecosystem's own tools (and internet): they are listed under `not_verified` in the report |
| **Python model performance** | a single pass over each file's statements (before: repeated AST traversals) and a reverse map computed once | the remaining cost is the parsing itself (`ast.parse`) |

Measurement (median of 3, same machine, no cache): Python model of **MAESTRO 0.79 s → 0.30 s**; of **TRADW** (613
modules, read-only) **6.44 s → 3.50 s**. Edges, deferred imports, external dependencies and the summary were
**identical** before and after on both projects. Only difference: the evidence of 2 edges is now the **first line** of
the file that creates the dependency (before, it depended on the traversal order).

Automatic **logic** fixing remains **intentionally not implemented**: causal diagnosis already produces hypotheses,
reproduction and the proof needed, but generating the patch would require an AI model (a real provider, currently
blocked). When it exists, it will enter the same validated flow: proportional target → diff → regression →
`verify_fix` → selective rollback.

### The audit that led to 2.0 (corrections of earlier claims)

* **"95 findings" on TRADW was wrong.** MAVE counted lines of the *truncated* evidence; `ruff` (0.16, without project
  configuration) reports **1369**. The count now comes from the tool's own summary.
* **The earlier fix on TRADW was disproportionate:** 311 files rewritten (import sorting, unused imports, annotations)
  — mostly style, including in `competicao/*`, which the 122 tests do not exercise; the "passed regression" did not
  cover those files. With 2.0 (real-error rules), TRADW has **0 real errors** and **no** fix is applied.
* **933 × 932:** measurements taken at **different times** (tests were added in between), published side by side. On
  the same commit (`e2a20cd`), the regular suite and the suite run by MAVE gave **934 passed, 8 skipped** — identical.
* The earlier self-validation recorded version `31f2793` with uncommitted changes — the version now says so.

## Flow

1. **Project** — source: `maestro` (MAESTRO itself), an `https://` repository URL (github.com, gitlab.com,
   bitbucket.org; private → the project's `GIT_TOKEN` credential) or `local:<folder>` (only folders allowed by the
   administrator in `MAESTRO_MAVE_LOCAL_ROOTS`). Per-project authorizations: **run code**, **fix**, **internet**,
   **budget** (US$ 0–20) for paid tests.
2. **Goal** in natural language ("validate everything", "tests and security", "real providers"…, in English or
   Portuguese) → areas: structure, tests, quality, security, dependencies, performance, API/web, providers.
3. **Discovery** (read-only): languages, frameworks, databases, tests and runner, routes, environment variables used,
   CI, Docker, `maestro-validate.json` (optional: `start`, `health`, `routes` to test the service).
4. **Plan**: checks with their level of proof, required credentials/authorizations, estimated cost and dependencies.
5. **Isolated execution**: a clean environment (the project does NOT see MAESTRO's keys; only the credentials
   associated with it), time limits per check and in total, CPU limit, cancellation, one run per project (no duplicates).
6. **Independent verification** (`Verifier`): the final status is recomputed only from the raw evidence (output and exit
   code) — the executor does not approve. E.g. exit code 0 with "2 failed" in the output → FAILED; everything skipped → INCOMPLETE.
7. **Authorized fix**: a deterministic tool (e.g. `ruff --fix`), one attempt per check (no loop), **never in test
   files** (reverted if touched, including `teste_*.py`/`testes/`), diff with a recorded hash, **nothing pushed to the
   remote repository**. Afterwards: the check is repeated and the **regression** (test suite) runs.
8. **Report**: plan, results, evidence (command, exit code, start and end of the output, SHA-256, duration, commit),
   fixes, regressions, spend, pending items and the report's hash; re-checked by `verify_report` (hash, approval without
   evidence, "real" with the wrong level, evidence that does not support the approval).

## Levels of proof and statuses

Levels: 1. static analysis · 2. local test · 3. simulated test · 4. real integration · 5. operational validation.
Statuses (as shown in English; stored values are the Portuguese originals in parentheses): PASSED WITH REAL EVIDENCE
(`APROVADO COM EVIDÊNCIA REAL`) · PASSED IN SIMULATION (`APROVADO EM SIMULAÇÃO`) · PASSED IN LOCAL TEST
(`APROVADO EM TESTE LOCAL`) · FAILED (`REPROVADO`) · INCOMPLETE (`INCOMPLETO`) · AWAITING CREDENTIAL
(`AGUARDANDO CREDENCIAL`) · AWAITING AUTHORIZATION (`AGUARDANDO AUTORIZAÇÃO`) · BLOCKED BY EXTERNAL DEPENDENCY
(`BLOQUEADO POR DEPENDÊNCIA EXTERNA`) · NOT TESTED (`NÃO TESTADO`).
There is no overall score: each item shows its own status. Simulation never becomes "real" (an automated test enforces it).

## Credentials

Register once under **Validation → Credential**: encrypted in the vault, never displayed, masked in the evidence,
injected only into the projects it belongs to (or all of them, if you choose), with "last used" and **Revoke**. Tests
with MAESTRO's real providers use the connections from the Connections tab (including Azure, automatic or manual) and
the project's budget.

## Costs and limits

Per-project budget (default US$ 0 = nothing paid runs; the real test shows as AWAITING AUTHORIZATION). Maximum time per
check and per run; limited CPU; financial projects: only local/simulated tests — MAVE does not perform market
operations and does not send orders.

## Evidence for this version (2026-11-29)

* **MAESTRO self-validation** (`benchmarks/results/MAVE_MAESTRO.md`, Portuguese): 11 checks passed (static, 932 local
  tests at the time, browser interface, lifecycle, 57/57 simulated scenarios), real providers AWAITING AUTHORIZATION,
  independent check ok. Three defects in MAVE itself were found this way and fixed with tests.
* **External project TRADW** (private repository; report not published here): see ESTADO_OPERACIONAL_MAESTRO.md (Portuguese).

## Limitations

* Goal interpretation by keywords (deterministic), not by AI.
* Automatic fixes only for problems a deterministic tool solves (lint); logic bugs are diagnosed with evidence, not
  fixed automatically.
* An external project's web service is only tested if declared in `maestro-validate.json`; an external project's real
  integration must also be declared.
* Project dependencies: with the **install dependencies** permission, MAVE installs them in an isolated virtual
  environment (Python: `requirements.txt`/`pyproject`); without it, they must already be installed. Other ecosystems are
  detected and checked by reading (MAVE 2.1), not installed.
* Does not push fixes to the repository (PR) — that would require a token with write access; they stay as a diff in the report.
