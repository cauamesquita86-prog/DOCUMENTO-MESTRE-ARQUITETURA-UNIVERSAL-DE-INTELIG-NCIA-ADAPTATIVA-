# First use of MAESTRO (no architecture knowledge needed)

**Language:** English · [Português (Brasil)](../PRIMEIRO_USO.md)

Estimated time: 10 minutes. Everything runs **on your computer**; nothing is hosted by third parties.

## 1. Prerequisites

| System | You need |
|---|---|
| Windows 10/11 | Python 3.10+ from python.org (check **"Add python.exe to PATH"** during installation) |
| macOS 12+ | Python 3.10+ (python.org or `brew install python`) |
| Linux | `python3` 3.10+ and `python3-venv` (Debian/Ubuntu: `sudo apt install python3-venv`) |

Internet is only needed for the first installation (dependencies) and, afterwards, to talk to the AI providers.

## 2. Download

The **Code → Download ZIP** button on GitHub (and unzip it), or `git clone <repository address>`.

## 3. Start

| System | How |
|---|---|
| Windows | double-click `scripts\start\maestro.bat` |
| macOS | double-click `scripts/start/maestro.command` (the first time: right-click → **Open**) |
| Linux | `sh scripts/start/maestro.sh` |

The first time, the script creates an isolated environment (`.venv`), installs, runs the diagnostics (`maestro doctor`)
and opens the browser at `http://127.0.0.1:8100/`. After that, it just opens.

**Language:** the interface follows your browser's language on the first visit (Portuguese for `pt-*`, English
otherwise). Change it any time with the **Idioma / Language** selector in the header; the choice is remembered.

**No keys yet?** Add `--simulator` (e.g. `sh scripts/start/maestro.sh --simulator`). The answers are fake and labeled
**SIMULATOR/SIMULATED** on screen: they are only for exploring the interface.

## 4. Account and first sign-in

Create the account (email + a password of 10+ characters). The account exists **only on this machine**. Optional:
enable 2FA under *Account and security*.

## 5. Connect providers (BYOK — your own key)

Under **Connections**: choose the provider, paste the **API key** and click **Connect and test**. Chat subscriptions
(ChatGPT Plus, Claude Pro, Gemini Advanced) do **not** grant API access. The key is encrypted on disk and never sent
back to the browser; only its last 4 characters are shown. Detailed, safe procedure (Portuguese):
[VALIDACAO_REAL.md](../VALIDACAO_REAL.md).

## 6. Prices (to see costs)

MAESTRO **does not invent prices**. Under **Models**, enter the price per 1M tokens from your contract. Without a price,
the run asks for confirmation ("Run anyway") and the cost shows as *unknown*.

## 7. Run

In the **Orchestrator**: choose the mode, select the models, write the task and click **Run**.

| Mode | Models | Purpose |
|---|---|---|
| Single | 1 | one answer |
| Parallel | 2–6 | the same task side by side + automatic comparison (no AI) |
| Consolidation | 2–6 + consolidator | a synthesis that lists agreements and **disagreements** |
| Cross-review | 2–6 | one critiques the other |
| Sequential | 1–6 | each step receives the previous one |
| Automatic | — | the router chooses according to the strategy (cost, latency, quality, reliability) |

Answers arrive live; **Cancel run** interrupts. Rate them with 👍/👎: this feeds the router.

## 8. Costs, history, workflows, validation

* **Usage and budget:** spend per model and limits per run/day/month (the run is refused before exceeding them).
* **History:** all runs; **Open** shows the full result.
* **Workflows:** **Load example** → **Save workflow** → **Run**. Steps with human approval wait for you.
* **Autonomous Validation (MAVE):** register a project, describe what to validate and follow the report; decide pending
  fix proposals on the dashboard. See [MAVE.md](MAVE.md).

## 9. Stop and restart

Stop with **Ctrl+C** in the terminal window (the program says so when it starts). Accounts, encrypted keys and history
live in `~/.maestro-platform` (Windows: `C:\Users\<you>\.maestro-platform`). Keep the `master.key` file together with
your backups: without it the keys cannot be decrypted.

## 10. If something goes wrong

`python -m maestro doctor` (diagnostics) · [TROUBLESHOOTING.md](../../TROUBLESHOOTING.md) (Portuguese) ·
`python -m maestro platform-admin report` produces a report **without secrets** for asking for help.
