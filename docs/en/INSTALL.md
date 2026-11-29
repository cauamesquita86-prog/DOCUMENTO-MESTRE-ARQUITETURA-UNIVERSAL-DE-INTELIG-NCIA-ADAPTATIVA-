# Installation

**Language:** English · [Português (Brasil)](../../INSTALL.md)

Step by step per operating system (Linux, macOS, Windows, without Git), in Portuguese: [docs/INSTALACAO.md](../INSTALACAO.md).
First use of the platform, in English: [FIRST_USE.md](FIRST_USE.md).

## The simplest way

Download the project (the **Code → Download ZIP** button on GitHub, or `git clone`), enter the folder and run:

* **Windows:** double-click `scripts\start\maestro.bat`
* **Linux/macOS:** `sh scripts/start/maestro.sh`

The first time, it creates an isolated environment (`.venv`), installs, checks the environment and opens the browser at
`http://127.0.0.1:8100/`. After that, it just opens. Requires Python 3.10+ installed. The interface opens in English or
Brazilian Portuguese according to your browser; switch any time with the selector in the header.

## From GitHub, in 4 commands

```bash
git clone https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-.git maestro
cd maestro
python -m venv .venv && . .venv/bin/activate        # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install -e ".[platform]"
python -m maestro doctor                            # checks the environment
maestro-platform --open                             # or: python -m maestro platform
```

Requirements: Python 3.10+ (tested in CI on Linux, Windows and macOS with 3.10–3.13).

| Use | Command |
|---|---|
| Core/library and showcase only | `pip install -e .` (no external dependency) |
| Multi-model platform | `pip install -e ".[platform]"` (adds `cryptography`) |
| Development and tests | `pip install -e ".[dev]"` |
| Browser tests | `pip install -e ".[dev,e2e]" && python -m playwright install chromium` |
| Container (showcase) | `docker build -t maestro-vitrine .` |

## Where the data lives

`~/.maestro-platform/` (change it with `--data`): `platform.sqlite3` (accounts, **encrypted** keys, history) and
`master.key` (master key, permission 0600). **Without the master key the API keys cannot be decrypted.**

## Updating

```bash
python -m maestro platform-admin backup --dest ~/maestro-backup.sqlite3   # before updating
git pull && pip install -e ".[platform]"
python -m maestro platform                                                 # the database schema migrates by itself
```

## Backup, restore, password

```bash
python -m maestro platform-admin backup  --dest file.sqlite3       # consistent copy (keep master.key separately)
python -m maestro platform-admin restore --src  file.sqlite3       # with the platform STOPPED; the current database is preserved
python -m maestro platform-admin reset-password --email you@example.com   # local recovery (there is no email)
python -m maestro platform-admin check                             # integrity of the database and of the master key
```

## Uninstalling

```bash
pip uninstall maestro-adaptativo
rm -rf ~/.maestro-platform     # DELETES accounts, encrypted keys and history — back up first if you want to keep them
```
