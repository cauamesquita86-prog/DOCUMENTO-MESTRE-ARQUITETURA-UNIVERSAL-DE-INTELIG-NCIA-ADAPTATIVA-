#!/usr/bin/env sh
# Primeira vez: cria o ambiente, instala e abre o MAESTRO no navegador. Depois: só abre.
# Uso: sh scripts/start/maestro.sh        (a partir da pasta do projeto)
set -e
cd "$(dirname "$0")/../.."
PY="${PYTHON:-python3}"
if [ ! -x .venv/bin/python ]; then
  "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else "Python 3.10+ necessário")'
  "$PY" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/python -m pip install -e ".[platform]"
fi
.venv/bin/python -m maestro doctor
[ -n "$MAESTRO_START_CHECK_ONLY" ] && exit 0   # usado pela CI: instala e diagnostica sem abrir o servidor
exec .venv/bin/python -m maestro platform --open "$@"
