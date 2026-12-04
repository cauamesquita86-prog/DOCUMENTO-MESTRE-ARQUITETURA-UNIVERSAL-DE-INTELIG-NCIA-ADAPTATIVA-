# MAESTRO Platform — multi-model orchestration (v0.8)

**Language:** English · [Português (Brasil)](../PLATAFORMA.md)

Status: **a working MVP with SIMULATED providers; integration with real providers implemented but NOT validated**
(no real API key in this environment). See §6 Validation. Later additions (MAVE, dashboard, bilingual interface) are
described in [MAVE.md](MAVE.md).

## 1. Starting audit (v0.5.0, `fca0fbd`)

| Existed | Did not exist (gap for the product) |
|---|---|
| Core (`Coordinator`), adaptive routers, circuit breaker, process isolation, hash-chained memory | Users, authentication, sessions |
| OpenAI-compatible and Anthropic adapters (key through an environment variable; never validated with a real provider) | Per-user credential vault (BYOK), Gemini, DeepSeek, xAI |
| Local showcase with 7 scenarios | Model registry, multi-model execution, comparison, consolidation, teams, budget |

Decision: **reuse** the repository. The platform is a subpackage (`maestro.platform`) that reuses the secure server
infrastructure (`maestro.server`) and secret redaction (`maestro.redact`). The adaptive routing core (benchmark) stays
intact; connecting it to the automatic selection of real models is the next phase (§10).

## 2. Architecture

```mermaid
flowchart LR
  UI[Web interface<br/>platform.html + i18n.js] -->|HTTPS same origin, HttpOnly cookie| API[app.py<br/>auth · CSRF · rate limit]
  API --> ORQ[orchestrator.py<br/>modes · budget · comparison]
  ORQ --> V[vault.py<br/>Fernet; master key outside the database]
  ORQ --> ST[(store.py · SQLite<br/>users · sessions · credentials · runs · calls · teams · prices · budgets · audit)]
  ORQ --> PV[providers.py]
  PV -->|official API| OA[OpenAI] & AN[Anthropic] & GE[Gemini] & DS[DeepSeek] & XA[xAI]
  PV -.->|only with --simulator| SIM[simulator.py<br/>LOCAL SIMULATOR]
```

| Requested layer | Implementation | Status |
|---|---|---|
| Core (interpret, coordinate, consolidate, costs, logging) | `orchestrator.Platform`, `services.Maestro` | implemented, with decomposition through plans |
| Provider Manager | `providers.py` (3 protocol families, 5 providers) | implemented; real use **not validated** |
| Model Registry | `Platform.models` | list from the provider's API + user-entered price + observed latency/failures; everything else = unknown |
| Intelligent Router | `router.py` + `auto` mode | implemented (see docs/EQUIPES.md, Portuguese) |
| Orchestration | `single`, `parallel`, `sequential`, `review`, `consolidate`, `team` modes | implemented |
| Teams | `save_team`/`team` (roles, instructions, sequential or parallel flow, consolidator) | implemented |
| Shared memory | `memory.py`, projects | implemented (lexical search) |
| Evaluation | deterministic comparison (difflib + numbers) and model-based consolidation with mandatory sections | partial: no per-category tests/rules |
| Costs | tokens reported by the provider × registered price; budget per run/day/month; confirmation when the price is unknown | implemented |
| Automation/workflows with conditions | `workflows.py` | implemented (synchronous, no scheduling) |
| Commercial plans/billing | — | **not implemented** (on purpose; see §7) |

## 3. Data model (SQLite)

`users(id, email, pw=scrypt, plan)` · `sessions(token_hash=sha256, user_id, expires)` ·
`credentials(user_id, provider, label, secret=Fernet, hint, base_url, status, models)` ·
`prices(user_id, provider, model, in_per_1m, out_per_1m, source)` · `budgets(user_id, per_run, daily, monthly, confirm_unknown_cost)` ·
`runs(user_id, mode, prompt, status, result, cost_est, cost_known, tokens)` · `calls(run_id, user_id, step, provider, model, status, error, latency, tokens, cost_est)` ·
`teams(user_id, name, spec)` · `audit(user_id, action, detail)`. Every data query filters by `user_id`.

**Permanent identity (schema v6):** every table with `id INTEGER PRIMARY KEY` uses `AUTOINCREMENT` — a deleted id is
never reused. Saved references (team steps and consolidator, workflow step targets) store `credential_id` **and**
`provider`; a run refuses the reference if the connection now belongs to another provider.

## 4. HTTP contracts

| Method and route | Function |
|---|---|
| `POST /api/auth/register · login · logout` | account and session (`maestro_auth` cookie, HttpOnly, SameSite=Strict) |
| `GET /api/meta` | version, supported providers, whether the simulator is active |
| `GET/POST /api/credentials`, `POST /api/credentials/{id}/test · delete` | BYOK connections (the key is never returned) |
| `GET /api/models`, `POST /api/prices` | catalog and user-entered prices |
| `POST /api/run` | `{mode, prompt, targets:[{credential_id, model, role?, instructions?}], consolidator?, team_id?, max_tokens, confirm_unknown_cost}` |
| `GET /api/runs`, `GET /api/runs/{id}` | history |
| `GET/POST /api/teams`, `POST /api/teams/{id}/delete` | teams |
| `GET /api/usage`, `POST /api/budget` | usage and limits |

Every POST requires `X-Maestro-Request: 1` + JSON; an `Origin` from another site → 403. Errors:
`{ok:false, error, request_id}`. **The `error` text is in Portuguese** (an API contract kept for compatibility); the
platform interface translates known messages for display. The `Platform` module can be used directly by other
products (e.g. narrative engineering) without the HTTP layer.

## 5. Security

* **Keys:** Fernet; master key in `MAESTRO_MASTER_KEY` or `master.key` (0600, refused if too permissive); ciphertext
  bound to its owner; only the last 4 characters are displayed; `redact` with the literal value in every error.
* **Passwords:** scrypt (n=2¹⁴, r=8, p=1) with salt; constant-time comparison; the same message for a non-existent user.
* **Isolation:** every route filters by `user_id`; another user's resource gets the same answer as a non-existent one.
* **SSRF:** custom API endpoint off by default (`--allow-custom-base-url` only for local use).
* **Prompt injection:** model answers are passed on between `<<<DADO …>>>` markers (internal markers neutralized)
  with an instruction not to follow them; the platform runs no tools, so an answer cannot trigger actions, reveal
  keys (which are never in the prompt) or change permissions.
* **Abuse:** 10 sign-in attempts/min per client, 20 runs/min, body ≤ 64 KiB, connection cap.
* **Language selector:** the interface's translation layer only changes what is displayed; it is served from the same
  origin under the existing `default-src 'self'` Content Security Policy and adds no external script.
* **Out of the MVP scope at the time:** password recovery, 2FA, email verification, automated backup, configurable
  retention (2FA, backup and retention were added later; see [INSTALL.md](INSTALL.md)).

## 6. Validation

| Type | Where | Result |
|---|---|---|
| SIMULATED: protocols of the 5 providers, 401/429/timeout errors, vault, isolation, CSRF, brute force, SSRF, 6 modes, budget, injection | `tests/test_platform.py` | passed |
| SIMULATED: end-to-end interface (sign-up → 2 connections → parallel run → team), desktop and mobile | `tests/test_platform_ui.py` | passed |
| Interface in English and Portuguese (coverage, switching, persistence, accessibility, layout) | `tests/test_i18n.py` | passed |
| **REAL**: `test_live_<provider>` | requires `MAESTRO_LIVE_<PROVIDER>_KEY` | **not executed** (no keys) |

**The MVP's central criterion ("two real providers connected and queried") = BLOCKED for lack of keys.**
To validate: `MAESTRO_LIVE_OPENAI_KEY=... MAESTRO_LIVE_ANTHROPIC_KEY=... pytest tests/test_platform.py -k live`, or
from the interface (`python -m maestro platform`), connecting the keys and running in parallel mode.

## 7. Commercial model (proposal, not implemented)

With BYOK, the AI cost belongs to the user; the platform's cost is hosting, database and support. Possible plans:
Free (2 connections, single/parallel modes, short history), Premium (teams, consolidation, long history),
Professional (workflows, advanced cost limits, API), Studio (organizations, roles and permissions).
Nothing "unlimited" before measuring the infrastructure cost per active user. Real billing only after: an external
security audit, reliable usage measurement, terms of use and a privacy policy.

## 8. Routes added in v0.7

`GET /api/route?strategy=` · `POST /api/ratings` · `POST /api/model-prefs` · `POST /api/credentials/{id}/rotate` ·
`GET/POST /api/plans`, `POST /api/plans/{id}/execute` · `GET/POST /api/workflows`, `POST /api/workflows/{id}/run|duplicate|delete` ·
`GET /api/workflow-runs[/{id}]`, `POST /api/workflow-runs/{id}/approve|reject|cancel` · `GET/POST /api/projects`,
`GET/POST /api/projects/{id}/memories`, `POST /api/projects/{id}/delete`, `POST /api/memories/{id}/delete` ·
`POST /api/account/password|totp/begin|totp/enable|totp/disable|logout-all|delete`, `GET /api/account/export`.
`POST /api/run` accepts `mode: "auto"` (`auto: {strategy, weights?, n, then, tag?, min_context?, diverse?}`) and
`mode: "plan"`, plus `project_id`, `use_memory`, `remember`.

## 9. Added in v0.8

`POST /api/jobs` (same body as `/api/run`, in the background with streaming), `GET /api/jobs`, `GET /api/jobs/{id}`
(partial text per call), `POST /api/jobs/{id}/cancel`; `POST /api/plans/{id}/execute` and `/api/workflows/{id}/run`
accept `background: true`; `POST /api/workflow-runs/{id}/resume`. MAVE routes: see [MAVE.md](MAVE.md).

Decisions evaluated and **not** implemented in this version:

* **Semantic memory (embeddings):** it would require a local embeddings model (a heavy dependency) or calls to a
  provider (cost and sending data to third parties, and it could not be validated here without keys). The search
  remains lexical; the interface is already isolated (`memory.retrieve`) so the algorithm can be swapped later.
* **Organizations/multi-user with roles:** MAESTRO is installed per person; separate accounts on the same installation
  are already isolated. Organizations would require a shared server, which contradicts the local-product decision.
  The data model filters everything by `user_id`, which allows adding an `org_id` in the future without a rewrite.
* **Workflow scheduling:** out of scope; resume and background execution cover long runs.
* **Password recovery by email:** not implemented; local recovery through the terminal (`platform-admin reset-password`)
  is safe for installed software (whoever has terminal access already controls the data).

## 10. Next phases (earlier list)

1. Real validation with keys (current blocker).
2. Automatic selection: feed the existing `AdaptiveRouter` with the `calls` metrics (evaluated quality, latency, cost)
   and expose cost/speed/quality modes.
3. Breaking tasks into subtasks and workflows with conditions and approvals.
4. Memory across runs with user control and provenance.
5. Password recovery, 2FA, backups, retention; then organizations and plans.
6. Publication in a persistent container (the current `Dockerfile` serves the showcase; the platform needs a volume for
   `--data` and `MAESTRO_MASTER_KEY` from a secrets manager).
