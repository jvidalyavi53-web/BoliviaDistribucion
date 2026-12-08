#!/bin/bash
# Servicio bd_recuperador: detector de fallos por latidos + recuperador 2PC.
#
# 1) Detector (cada LATIDO_SEG): sondea los 6 nodos EN PARALELO con pg_isready -t 3
#    (libpq bloqueante: el limite de 3 s se cumple incluso si el nodo esta congelado)
#    y publica en cada nodo vivo el vector de disponibilidad: CALL registrar_latido('{...}').
#    Las funciones tolerantes, el 2PC y recuperar_2pc() consultan esa vista local antes
#    de abrir conexiones dblink/postgres_fdw (que en PG 16 no aplican connect_timeout).
# 2) Recuperador (cada INTERVALO_SEG): CALL recuperar_2pc() en cada nodo vivo, en paralelo
#    y con limite propio, para que un nodo lento no retrase a los demas.
#
# Toda llamada a psql va dentro de `timeout`: psql no limita la espera del lado cliente y un
# servidor congelado no puede aplicar su propio statement_timeout.
# Conexion por IP fija (172.30.0.1N), sin DNS. Codigos: 124 = limite vencido, 2 = sin conexion.

LATIDO="${LATIDO_SEG:-2}"
INTERVALO="${INTERVALO_SEG:-5}"
ESTADO=/tmp/nodos_vivos
export PGCONNECT_TIMEOUT=3

marca() { date '+%F %T'; }

sondear() {
  local n
  for n in 1 2 3 4 5 6; do
    ( pg_isready -q -h "172.30.0.1$n" -p 5432 -t 3 && echo "$n" ) &
  done
  wait
}

detector() {
  local anterior="" vivos lista n pids
  while true; do
    vivos=$(sondear | sort -n | tr '\n' ' ')
    vivos="${vivos% }"
    lista="{${vivos// /,}}"
    pids=()
    for n in $vivos; do
      timeout 5 psql -h "172.30.0.1$n" -d "nodo$n" -tAXq -c "CALL registrar_latido('$lista')" >/dev/null 2>&1 &
      pids+=($!)
    done
    [ ${#pids[@]} -gt 0 ] && wait "${pids[@]}"
    echo "$vivos" > "$ESTADO.tmp" && mv "$ESTADO.tmp" "$ESTADO"
    if [ "$vivos" != "$anterior" ]; then
      echo "$(marca) detector: nodos disponibles [$vivos]"
      anterior="$vivos"
    fi
    sleep "$LATIDO"
  done
}

recuperar() {
  local n=$1 salida rc
  salida=$(PGOPTIONS='-c statement_timeout=60000' timeout 70 \
           psql -h "172.30.0.1$n" -d "nodo$n" -tAX -v ON_ERROR_STOP=1 -c "CALL recuperar_2pc()" 2>&1)
  rc=$?
  if [ $rc -eq 124 ]; then
    echo "$(marca) nodo$n: recuperar_2pc excedio 70 s (nodo congelado durante el ciclo)"
  elif [ $rc -eq 2 ]; then
    echo "$(marca) nodo$n no disponible"
  elif [ $rc -ne 0 ]; then
    echo "$(marca) nodo$n ERROR: $(echo "$salida" | head -3 | tr '\n' ' ')"
  elif [ "$salida" != "sin pendientes" ]; then
    echo "$(marca) nodo$n: $salida"
  fi
}

echo "Detector de fallos (cada ${LATIDO} s) y recuperador 2PC (cada ${INTERVALO} s) iniciados"
detector &
sleep "$LATIDO"
while true; do
  vivos=$(cat "$ESTADO" 2>/dev/null)
  pids=()
  for n in $vivos; do
    recuperar "$n" &
    pids+=($!)
  done
  [ ${#pids[@]} -gt 0 ] && wait "${pids[@]}"
  sleep "$INTERVALO"
done
