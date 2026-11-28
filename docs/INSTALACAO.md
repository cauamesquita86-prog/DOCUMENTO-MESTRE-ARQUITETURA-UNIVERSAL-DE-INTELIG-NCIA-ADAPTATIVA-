# Instalação

Requisitos:

* Python **3.10 ou superior**;
* Git;
* nenhuma dependência de execução. As de desenvolvimento (pytest, pytest-cov, ruff) são instaladas com o extra `dev`.

## Linux e macOS

```bash
git clone https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-.git maestro
cd maestro
git checkout claude/adaptive-intelligence-architecture-u7zuhm   # enquanto o código não estiver na branch main
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
pytest
```

## Windows (PowerShell)

```powershell
git clone https://github.com/cauamesquita86-prog/DOCUMENTO-MESTRE-ARQUITETURA-UNIVERSAL-DE-INTELIG-NCIA-ADAPTATIVA-.git maestro
cd maestro
git checkout claude/adaptive-intelligence-architecture-u7zuhm
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
pytest
```

Se o PowerShell bloquear a ativação do ambiente, rode `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, ou use `.venv\Scripts\activate.bat` no `cmd`.

## Sem Git

Baixe o ZIP da branch no GitHub (*Code → Download ZIP*), extraia e siga a partir de `python -m venv`.

## Verificação

```bash
python examples/quickstart.py
```

A saída esperada mostra 200 tarefas, acurácia próxima de 0,98 e a integridade da memória `True`. Veja o [README](../README.md#2-primeiros-passos).

## Compatibilidade

A compatibilidade é verificada pela CI no GitHub (job `test`, matriz Linux/Windows/macOS × Python 3.10 e 3.13). O resultado da última execução fica em *Actions*. Nenhuma outra plataforma é declarada compatível.
