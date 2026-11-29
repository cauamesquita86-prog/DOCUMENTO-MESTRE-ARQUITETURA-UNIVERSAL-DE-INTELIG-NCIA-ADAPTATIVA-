#!/usr/bin/env bash
# Inicia o MAESTRO em segundo plano num GitHub Codespace (ou em qualquer servidor Linux) e sai.
# Chamado automaticamente pelo .devcontainer a cada início do Codespace. Seguro para chamar de novo.
#   MAESTRO_DATA=/outra/pasta   (padrão: /workspaces/.maestro-platform — persiste entre paradas do Codespace)
#   MAESTRO_SIMULATOR=1         (habilita o simulador local, rotulado na tela)
set -eu
cd "$(dirname "$0")/../.."
DATA="${MAESTRO_DATA:-/workspaces/.maestro-platform}"
PORT="${MAESTRO_PORT:-8100}"
PY="${PYTHON:-python3}"
mkdir -p "$DATA" && chmod 700 "$DATA"
LOG="$DATA/servidor.log"
if [ -f "$LOG" ] && [ "$(wc -c <"$LOG")" -gt 5000000 ]; then mv "$LOG" "$LOG.1"; fi  # rotação simples (5 MB)
if curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then
  echo "MAESTRO já está rodando na porta $PORT."; exit 0
fi
"$PY" -c "import cryptography" 2>/dev/null || "$PY" -m pip install -q -e ".[platform]"
set -- --port "$PORT" --data "$DATA"
if [ -n "${CODESPACE_NAME:-}" ]; then
  # o Codespaces publica a porta em https://<codespace>-<porta>.<domínio> (privada: exige login no GitHub)
  set -- "$@" --allowed-host "${CODESPACE_NAME}-${PORT}.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}" --secure-cookie
fi
[ "${MAESTRO_SIMULATOR:-0}" = "1" ] && set -- "$@" --simulator
nohup "$PY" -m maestro platform "$@" >>"$LOG" 2>&1 &
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then
    echo "MAESTRO rodando (porta $PORT, dados em $DATA, registro em $LOG)."
    [ -n "${CODESPACE_NAME:-}" ] && echo "Abra: https://${CODESPACE_NAME}-${PORT}.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}/"
    exit 0
  fi
  sleep 1
done
echo "O MAESTRO não respondeu em 60 s. Últimas linhas do registro:"; tail -n 20 "$LOG"; exit 1
