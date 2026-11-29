@echo off
rem Primeira vez: cria o ambiente, instala e abre o MAESTRO no navegador. Depois: so abre.
rem Uso: clique duas vezes, ou rode scripts\start\maestro.bat a partir da pasta do projeto.
rem Sem chaves ainda? scripts\start\maestro.bat --simulator
cd /d "%~dp0\..\.."
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv || python -m venv .venv || (echo Instale o Python 3.10+ de python.org e marque "Add python.exe to PATH". & (if not defined MAESTRO_START_CHECK_ONLY pause) & exit /b 1)
  .venv\Scripts\python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" || (echo Python 3.10+ necessario. Apague a pasta .venv, instale um Python mais novo e rode de novo. & (if not defined MAESTRO_START_CHECK_ONLY pause) & exit /b 1)
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install -e ".[platform]" || (echo Falha ao instalar dependencias. Verifique a internet e rode de novo. & (if not defined MAESTRO_START_CHECK_ONLY pause) & exit /b 1)
)
.venv\Scripts\python -m maestro doctor || (echo O diagnostico encontrou problemas acima. & (if not defined MAESTRO_START_CHECK_ONLY pause) & exit /b 1)
if defined MAESTRO_START_CHECK_ONLY exit /b 0
.venv\Scripts\python -m maestro platform --open %*
if errorlevel 1 pause
