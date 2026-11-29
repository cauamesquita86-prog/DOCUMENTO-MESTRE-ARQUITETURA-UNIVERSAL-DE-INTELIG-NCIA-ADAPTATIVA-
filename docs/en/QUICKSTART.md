# Quickstart — 2 minutes

**Language:** English · [Português (Brasil)](../../QUICKSTART.md)

Requirements: Python 3.10 or newer and Git. No API key, account or paid service.

```bash
git clone https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-.git maestro
cd maestro
python -m venv .venv
source .venv/bin/activate          # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install -e .
python -m maestro doctor           # checks the environment
python -m maestro scenario all     # the 7 demonstration scenarios, in the terminal
python -m maestro serve            # interactive showcase: open http://127.0.0.1:8000/
```

To run the tests: `pip install -e ".[dev]" && pytest -q`.

Next steps: [DEMO_GUIDE.md](../../DEMO_GUIDE.md) (Portuguese) explains what to look for in each scenario;
[examples/quickstart.py](../../examples/quickstart.py) shows library usage. The multi-model platform and MAVE:
[FIRST_USE.md](FIRST_USE.md) and [MAVE.md](MAVE.md).
