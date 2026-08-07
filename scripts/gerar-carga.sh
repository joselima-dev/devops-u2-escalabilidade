#!/usr/bin/env bash
# Gera carga de CPU na aplicacao para o HPA (Passo 2) reagir.
# Uso: ./gerar-carga.sh <url-base> <duracao-em-segundos>
# Exemplo: ./gerar-carga.sh http://localhost:8080 90

set -euo pipefail

URL="${1:-http://localhost:8080}"
DURACAO="${2:-90}"

echo "Gerando carga contra ${URL}/carga por ${DURACAO}s (ctrl+c para parar antes)."
fim=$((SECONDS + DURACAO))
while [ $SECONDS -lt $fim ]; do
  for _ in 1 2 3 4 5 6 7 8; do
    curl -s -o /dev/null "${URL}/carga?n=300000" &
  done
  wait
done
echo "Carga finalizada."
