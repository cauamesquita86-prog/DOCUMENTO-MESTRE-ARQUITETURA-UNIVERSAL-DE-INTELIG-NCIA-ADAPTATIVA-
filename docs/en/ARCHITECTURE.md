# Architecture

**Language:** English · [Português (Brasil)](../../ARCHITECTURE.md)

An overview for newcomers. Contracts, decisions and discarded alternatives (Portuguese): [docs/ARQUITETURA.md](../ARQUITETURA.md);
mathematics of routing and change detection (Portuguese): [docs/MODELOS_MATEMATICOS.md](../MODELOS_MATEMATICOS.md).
The multi-model platform and MAVE: [PLATFORM.md](PLATFORM.md) and [MAVE.md](MAVE.md).

```mermaid
flowchart LR
  T[Task] --> C[Coordinator<br/>attempts · budget · lock]
  C --> R[Router<br/>adaptive / rules / cascade]
  C --> B[Circuit breaker<br/>per specialist]
  C --> P[Specialists<br/>in-process or isolated]
  P -->|JSON over a pipe| W[(Child process<br/>spawn · timeout · restart)]
  C --> E[Evaluator / verifier]
  E --> R
  C --> M[(SQLite memory<br/>WAL · hash chain)]
  M --> G[PolicyGate<br/>validation and rollback]
```

| Layer | Module | What it does |
|---|---|---|
| Core | `coordinator.py` | picks candidates, asks the router for a decision, runs with timeout and retry, reserves budget atomically, records decisions; thread-safe |
| Routing | `routing.py` | discounted Thompson sampling with hierarchical sharing; Page-Hinkley detector; fixed rules; cascade |
| Resilience | `resilience.py` | circuit breaker (closed → open → half-open) |
| Isolation | `isolation.py` | each specialist in its own process; the timeout terminates the process (SIGTERM → SIGKILL); budgeted restart; memory/CPU limits on POSIX |
| Memory | `memory.py` | episodes with a hash chain, policy snapshots, backup, migration |
| Policy | `policy.py` | a new policy replaces the stable one only after a statistical test |
| Observability | `observability.py`, `redact.py` | JSON logs with secret masking |
| Showcase | `showcase.py`, `server.py`, `web/` | 7 real scenarios, protected local HTTP API, web interface |
| Platform | `platform/` | accounts, encrypted keys (BYOK), orchestration modes, routing, plans, workflows, memory, MAVE |
| Interface languages | `web/i18n.js` | centralized English/Portuguese dictionary for the platform interface (presentation only) |

## The showcase

```
browser ──HTTP (same origin)──► server.py (http.server, stdlib)
                                  ├─ /api/scenario → showcase.py → IsolatedSpecialist (real processes)
                                  ├─ /api/task     → the SESSION's Coordinator (its own router + memory)
                                  └─ /api/metrics  → the SESSION's state
```

Showcase security (Portuguese): [PUBLIC_DEMO.md](../../PUBLIC_DEMO.md).
