# Quickstart — 2 minutos

**Idioma:** [English](docs/en/QUICKSTART.md) · Português (Brasil)

Requisitos: Python 3.10 ou mais novo e Git. Nenhuma chave de API, conta ou serviço pago.

```bash
git clone https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-.git maestro
cd maestro
python -m venv .venv
source .venv/bin/activate          # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install -e .
python -m maestro doctor           # confere o ambiente
python -m maestro scenario all     # os 7 cenários demonstrativos, no terminal
python -m maestro serve            # vitrine interativa: abra http://127.0.0.1:8000/
```

Para rodar os testes: `pip install -e ".[dev]" && pytest -q`.

Próximos passos: [DEMO_GUIDE.md](DEMO_GUIDE.md) explica o que observar em cada cenário;
[examples/quickstart.py](examples/quickstart.py) mostra o uso como biblioteca.
