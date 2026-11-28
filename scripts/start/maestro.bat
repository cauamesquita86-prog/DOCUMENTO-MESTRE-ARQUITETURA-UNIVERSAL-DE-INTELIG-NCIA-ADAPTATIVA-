@echo off
rem Primeira vez: cria o ambiente, instala e abre o MAESTRO no navegador. Depois: só abre.
rem Uso: clique duas vezes, ou rode scripts\start\maestro.bat a partir da pasta do projeto.
cd /d "%~dp0\..\.."
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv || python -m venv .venv || (echo Instale o Python 3.10+ de python.org & pause & exit /b 1)
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install -e ".[platform]"
)
.venv\Scripts\python -m maestro doctor || exit /b 1
if defined MAESTRO_START_CHECK_ONLY exit /b 0
.venv\Scripts\python -m maestro platform --open %*
