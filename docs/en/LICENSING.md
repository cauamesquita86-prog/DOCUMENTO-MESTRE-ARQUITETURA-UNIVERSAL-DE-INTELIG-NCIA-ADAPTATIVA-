# Choosing a license (decision pending from the owner)

**Language:** English · [Português (Brasil)](../LICENCA.md)

> This is a translation of the Portuguese analysis. **No license has been chosen or published.** This is not legal
> advice; for the final decision, an intellectual property lawyer is recommended.

Situation: the repository is public and **has no license**. Legally, this means "all rights reserved". Anyone can view
the code, but has no permission to use, copy, modify or redistribute it. There is also no legal basis for accepting
external contributions.

**Current blocker:** without a license there should be no "ready to use" release and no acceptance of external
contributions (see [RELEASE.md](../../RELEASE.md), Portuguese). The rest of the development does not depend on this decision.

## Comparison

| License | Commercial use by third parties | Obligation when modifying/redistributing | Competing SaaS with the code | Patents | Fit with TAKIMISHI's goal |
|---|---|---|---|---|---|
| **MIT** | free | keep the copyright notice | free | silent | maximum adoption; no commercial protection |
| **Apache-2.0** | free | notice, NOTICE file, state changes | free | explicit grant and retaliation | maximum adoption, with patent protection; corporate standard |
| **GPL-3.0** | free | redistributions must open the code | allowed **without** opening the code (SaaS is not distribution) | explicit grant | little protection for a web product |
| **AGPL-3.0** | free | open the code, **including when used over a network** | a competitor must publish its modifications | explicit grant | protects against closed SaaS; deters some companies; allows dual licensing |
| **Proprietary / source-available** (e.g. BSL 1.1, PolyForm Noncommercial) | forbidden or restricted | defined by you | forbidden | defined by you | maximum protection; not "open source" by the OSI definition; reduces external contribution |

## Common business models

1. **Apache-2.0 + hosted product/services:** reputation is the showcase; revenue comes from operations.
2. **AGPL-3.0 + dual commercial license:** whoever does not want to open their code pays. Requires every contributor to
   assign rights (CLA).
3. **Open core:** an Apache-2.0 core and proprietary enterprise modules.
4. **Source-available with future conversion** (BSL): commercially closed for N years, then open.

## Points to decide

* Is the main goal **technical reputation and adoption** (Apache-2.0) or **preventing commercial exploitation by
  third parties** (AGPL or proprietary)?
* Each TAKIMISHI project may have its own license. Maestro's choice does not bind the others.
* Dependencies: the core has none; the platform uses `cryptography` (Apache-2.0 **or** BSD-3-Clause), compatible with
  every option; when redistributing packages that include it, keep its notices. The Pyodide (MPL-2.0) of the old demo
  is loaded from the CDN and is not redistributed. Details (Portuguese): [DEPENDENCIAS.md](../DEPENDENCIAS.md).
* **MAESTRO is now software installed by the user** (not a hosted service). The AGPL's network clause only matters
  for whoever hosts a modified MAESTRO for third parties; for those who install and use it locally, AGPL and GPL behave similarly.

## Analysis and recommendation (2026-11-28)

| Criterion | MIT | Apache-2.0 | GPL-3.0 | AGPL-3.0 | Proprietary / BSL |
|---|---|---|---|---|---|
| Who holds the copyright | author (always) | author | author | author | author |
| Commercial use by third parties | yes | yes | yes | yes | no / with a time limit |
| Redistribution | free, with notice | free, with notice and NOTICE | open code mandatory | open code mandatory | forbidden or restricted |
| Derivative works | any license | any license | GPL | AGPL | defined by you |
| Attribution | copyright notice | notice + NOTICE + changes | notice + source | notice + source | — |
| Patents | silence (risk) | grant + retaliation | grant | grant | defined by you |
| Protects against closed competing SaaS | no | no | **no** | **yes** | yes |
| Selling commercial licenses later | hard (already free) | hard | possible (dual license) | **possible (dual license)** | yes |
| Attracts contribution and corporate adoption | maximum | maximum | medium | low to medium | low |

**Facts relevant to Maestro:**

* **A permissive license is irreversible for the versions already published under it.** Whoever downloaded under MIT
  or Apache keeps those rights forever.
* **AGPL and proprietary licenses can be relaxed later.** The opposite path is not possible.
* The owner is currently the only human author of the decisions, and the code was produced in AI sessions at the
  owner's request. This simplifies a dual license, but **it is not legal advice**: ownership of AI-generated code must
  be confirmed with a lawyer.

**Technical recommendation (2026-11-28):**

* If the main goal is a **technical showcase + future commercial exploitation**, the most conservative option is
  **AGPL-3.0 with a dual commercial license**. It preserves the possibility of selling licenses and prevents closed
  competing SaaS.
* Another option is to keep **all rights reserved** (current situation) until there is commercial clarity.
* If the goal is **maximum adoption**, choose **Apache-2.0**, knowing that competitors will be able to use it commercially.
* **Avoid MIT**: it brings no patent protection, a disadvantage compared to Apache-2.0 with no gain.

To accept external contributions under any non-permissive option, adopt a CLA (contributor license agreement).

## Update (2026-11-29) — in light of the stated goal

Goal stated by the owner: **keep the intellectual property and strategic control**, distribute through GitHub for
evaluation, and **generate revenue from companies** (licenses, deployment, support). With this goal, the realistic
options narrow down to three:

| | A. All rights reserved + evaluation license | B. Source-available (PolyForm Noncommercial 1.0 or BSL 1.1) + commercial license | C. AGPL-3.0 + commercial license (dual) |
|---|---|---|---|
| Public distribution of the code | yes (read-only; use needs written permission) | yes, with standardized terms | yes, open source (OSI) |
| Use by individuals/evaluators | only with a signed or accepted evaluation license | free for **non-commercial** use (PolyForm) or non-production use (BSL, according to its "Additional Use Grant") | free |
| Commercial use by companies | only paid/authorized | **only with a commercial license** | allowed; if they modify it and offer it over a network, they must open the code |
| Modification and redistribution | forbidden without authorization | allowed within the terms (no commercial use) | allowed, keeping the AGPL |
| IP protection and control | **maximum** | **high** | medium (anyone can use it commercially without paying, if they comply with the AGPL) |
| Separate commercial licensing | yes | yes (it is the model) | yes (for those who do not want to comply with the AGPL) |
| Developer adoption and trust | low (legal friction to try it) | medium (clear, well-known terms; not "open source") | high |
| External contributions | no | only with a CLA | only with a CLA (to keep the dual license) |
| Dependency compatibility | `cryptography` (Apache-2.0/BSD) allows all three; keep its notices | same | same |
| Reversibility | can be relaxed later | can be relaxed later (BSL becomes open on its change date) | publishing under AGPL is irreversible for the published versions |

**Reasoned recommendation (the decision is yours):** for the stated goal, option **B — PolyForm Noncommercial 1.0.0
with a separate commercial license** strikes the best balance: evaluators and developers can try it without asking for
permission (which the current phase requires), companies that use it commercially need a contract (revenue and
control), and the IP stays with the holder. **BSL 1.1** is an equivalent alternative if you want to allow
non-production use and promise future openness (a change date, e.g. 4 years). Option **A** maximizes control, but
hinders precisely the independent validation that is the next step. Option **C** favors adoption, but allows free
commercial use.

Before deciding: (1) confirm with a lawyer the ownership of AI-produced code and the exact text of the commercial
license; (2) every option requires adding a `LICENSE` file at the root, a notice in the README and headers in the
packages; (3) no license has been changed or chosen.
