# Technical roadmap

**Language:** English · [Português (Brasil)](../../ROADMAP.md)

An item is only done with a specification, implementation, tests and an objective acceptance criterion. Source
findings (Portuguese): [docs/AUDITORIA_ENGENHARIA.md](../AUDITORIA_ENGENHARIA.md).

## Done
- [x] v0.1: core, three strategies, memory, benchmark with 4 scenarios
- [x] v0.2: audit and fixes; resilience; adapters; memory v2; policy gate; epistemic knowledge; benchmark with 11 scenarios; CI on 3 operating systems
- [x] Engineering audit of 2026-11-28: F1–F8 fixed
- [x] v0.3: process isolation with an effective timeout; thread-safe core; variance-scaled detector; persistence recovery; JSON logs; `demo`/`doctor` CLI

## Phase 1 — Stability and reliability
- [x] Reduce Page-Hinkley false alarms for noisy specialists (v0.3: worst case 0.29/1000)
- [ ] Recover sensitivity in recovery and noisy-feedback scenarios without reintroducing false alarms (e.g. a separate improvement detector)
- [ ] Property-based tests for routers and for the hash chain
- [ ] Long-running tests (10⁶ tasks) for memory and thread leaks
- [ ] Publish per-module coverage in the README through CI

## Phase 2 — Architectural evolution
- [x] Subprocess specialist executor with real interruption (v0.3, `IsolatedSpecialist`)
- [x] Concurrency-safe `Coordinator` (v0.3)
- [ ] Asynchronous executor (`asyncio`)
- [ ] System sandbox for isolated specialists (dedicated user/container)
- [ ] Breaking composite tasks into subtasks
- [ ] A verifier integrated into the adaptive router, combining the strengths of the cascade (hypothesis H11)

## Phase 3 — Real integrations (require credentials or a local model; owner authorization)
- [ ] Validate the OpenAI-compatible and Anthropic adapters with real providers and with a local model
- [ ] A public task set (subsets of GSM8K/HumanEval) with evaluators
- [ ] Comparison with RouteLLM and with a FrugalGPT cascade on the same tasks

## Phase 4 — Performance and scalability
- [ ] Batched writes to memory, preserving the hash chain
- [ ] Benchmark with dozens of specialists and hundreds of categories
- [ ] A pool of isolated processes per specialist (today: 1 call per instance)

## Phase 5 — Production maturity
- [ ] Exportable metrics (OpenTelemetry) and an operations dashboard
- [ ] Semantic versioning with a compatibility policy for snapshots and schema
- [ ] Publication on PyPI (depends on the license)
- [ ] Reuse the architecture in a second, distinct application, as evidence of universality

## Pending owner decisions
- [ ] License ([LICENSING.md](LICENSING.md))
- [ ] Repository description and topics on GitHub (a bilingual proposal is in [docs/en/README.md](README.md#github-repository-presentation-proposal))
- [ ] Email privacy (Portuguese: [docs/PRIVACIDADE.md](../PRIVACIDADE.md))
