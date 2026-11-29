# MAESTRO documentation — English

**Language:** English · [Português (Brasil)](../pt-BR/README.md)

MAESTRO has **one code base** and bilingual documentation. The entry points below are maintained in English and in
Brazilian Portuguese with the same technical content; the remaining documents are, for now, in Portuguese only. The
table lists exactly which ones, so nothing is presented as translated when it is not. Terminology:
[GLOSSARY.md](../GLOSSARY.md).

## Available in English

| Document | Portuguese counterpart | What it covers |
|---|---|---|
| [README](../../README.md) | [README.pt-BR](../../README.pt-BR.md) | overview, capabilities and status, architecture, tests, benchmarks, limitations, security, roadmap, license |
| [INSTALL.md](INSTALL.md) | [INSTALL.md](../../INSTALL.md) | installation, data location, update, backup, uninstall |
| [QUICKSTART.md](QUICKSTART.md) | [QUICKSTART.md](../../QUICKSTART.md) | 2-minute start without keys |
| [FIRST_USE.md](FIRST_USE.md) | [PRIMEIRO_USO.md](../PRIMEIRO_USO.md) | first use of the platform, step by step |
| [ARCHITECTURE.md](ARCHITECTURE.md) | [ARCHITECTURE.md](../../ARCHITECTURE.md) | core architecture overview |
| [PLATFORM.md](PLATFORM.md) | [PLATAFORMA.md](../PLATAFORMA.md) | platform architecture, data model, HTTP API, security, validation |
| [MAVE.md](MAVE.md) | [MAVE.md](../MAVE.md) | autonomous validation: capabilities, statuses, audits, benchmarks, limits |
| [PROVIDERS.md](PROVIDERS.md) | [PROVIDERS.md](../../PROVIDERS.md) | AI providers, protocols, real-validation status |
| [ROADMAP.md](ROADMAP.md) | [ROADMAP.md](../../ROADMAP.md) | technical roadmap |
| [LICENSING.md](LICENSING.md) | [LICENCA.md](../LICENCA.md) | license options and recommendation (decision pending) |
| [SECURITY.md](../../SECURITY.md) | same file (bilingual) | security policy and threat model |
| [CONTRIBUTING.md](../../CONTRIBUTING.md) | same file (bilingual) | how to contribute |
| [CODE_OF_CONDUCT.md](../../CODE_OF_CONDUCT.md) | same file (bilingual) | code of conduct |
| [GLOSSARY.md](../GLOSSARY.md) | same file (bilingual) | terminology |

GitHub templates (issues and pull requests) are bilingual.

## Portuguese only, for now

Detailed technical documents: [docs/pt-BR/README.md](../pt-BR/README.md) lists all of them (API, detailed architecture,
mathematical models, benchmark methodology, hypotheses, audits, tests, configuration, execution, workflows, teams,
memory, costs, Azure, mobile operation, independent evaluation, commercial material, changelog). Their technical
content is summarized in the English README and in the documents above; code, commands and identifiers inside them are
language-neutral.

Priority for the next translations (proposal): `docs/API.md`, `docs/TESTES.md`, `docs/AZURE_INTEGRATION.md`,
`docs/BENCHMARK.md`, `docs/MODELOS_MATEMATICOS.md`, `SECURITY` audits, `CHANGELOG.md`.

## Interface

The platform interface is bilingual (English / Brazilian Portuguese). On the first visit it follows the browser
language (Portuguese for `pt-*`, English otherwise); the **Idioma / Language** selector in the header switches it at
any time and the choice is remembered in the browser. The translation layer (`src/maestro/web/i18n.js`) only changes
what is displayed: identifiers, API values, stored statuses and data are not translated. Server error messages are
produced in Portuguese (API contract) and translated for display when they are known.

## GitHub repository presentation (proposal)

Not applied — changing the public repository settings is the owner's decision.

* **Description (EN):** "MAESTRO — adaptive coordination of AI models and tools, with autonomous, evidence-based
  validation of software projects (MAVE). Local, bilingual (EN/PT-BR)."
* **Descrição (PT):** "MAESTRO — coordenação adaptativa de modelos de IA e ferramentas, com validação autônoma e baseada
  em evidências de projetos de software (MAVE). Local, bilíngue (EN/PT-BR)."
* **Topics:** `ai-orchestration`, `multi-model`, `llm-routing`, `thompson-sampling`, `software-validation`,
  `static-analysis`, `python`, `byok`, `i18n`.
