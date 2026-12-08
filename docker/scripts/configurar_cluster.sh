#!/bin/bash
# Configuracion que necesita a varios nodos en linea a la vez:
# suscripciones del catalogo (N2..N6) a la publicacion del Nodo 1.
# Idempotente: si la suscripcion ya existe no hace nada.
set -euo pipefail

for n in 2 3 4 5 6; do
  existe=$(psql -h "nodo$n" -d "nodo$n" -tAc "SELECT count(*) FROM pg_subscription WHERE subname = 'sub_catalogo_n$n'")
  if [ "$existe" = "0" ]; then
    echo "Creando suscripcion sub_catalogo_n$n en nodo$n"
    psql -v ON_ERROR_STOP=1 -h "nodo$n" -d "nodo$n" -c \
      "CREATE SUBSCRIPTION sub_catalogo_n$n
         CONNECTION 'host=nodo1 hostaddr=172.30.0.11 port=5432 dbname=nodo1 user=repl_user password=${CLAVE_REPL} application_name=sub_catalogo_n$n connect_timeout=5'
         PUBLICATION pub_catalogo
         WITH (copy_data = true)"
  else
    echo "Suscripcion sub_catalogo_n$n ya existe"
  fi
done
echo "Configuracion del cluster terminada"
