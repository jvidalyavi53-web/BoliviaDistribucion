#!/bin/bash
# Se ejecuta una sola vez, cuando el volumen del nodo esta vacio.
# Aplica los scripts versionados de /sql con la identidad del nodo (NODO_ID).
set -euo pipefail

echo "Inicializando nodo ${NODO_ID} (base ${POSTGRES_DB})"
psql -v ON_ERROR_STOP=1 \
     --username "$POSTGRES_USER" \
     --dbname "$POSTGRES_DB" \
     -v id_nodo="${NODO_ID}" \
     -f /sql/00_inicializar_nodo.sql
echo "Nodo ${NODO_ID} inicializado"
