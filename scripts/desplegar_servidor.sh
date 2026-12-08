#!/usr/bin/env bash
# Despliega BoliviaDistribucion en un servidor Ubuntu 24.04 (x86-64 o ARM64).
# Se ejecuta EN el servidor, dentro de la carpeta del proyecto ya copiada:
#
#   bash scripts/desplegar_servidor.sh <dominio_api> <url_web>
#   ej.: bash scripts/desplegar_servidor.sh api.129-80-1-2.sslip.io https://boliviadistribucion.vercel.app
#
# Pasos: puertos 80/443 en el firewall del sistema, Docker Engine desde el repositorio oficial,
# .env con claves aleatorias (solo la primera vez), cluster + API + Caddy (docker/compose.prod.yml),
# carga de las 52.000 ventas (solo la primera vez), verificacion y prueba por HTTPS.
# Se puede repetir: cada paso comprueba lo que ya esta hecho.
set -euo pipefail

DOMINIO_API="${1:?Falta el dominio de la API (ej. api.1-2-3-4.sslip.io)}"
URL_WEB="${2:?Falta la URL de la web (ej. https://proyecto.vercel.app)}"
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
cd "$RAIZ"

paso() { printf '\n== %s ==\n' "$*"; }

paso "Firewall del sistema: puertos 80 y 443"
cambio=0
for puerto in 80 443; do
  if ! sudo iptables -C INPUT -p tcp --dport "$puerto" -j ACCEPT 2>/dev/null; then
    sudo iptables -I INPUT -p tcp --dport "$puerto" -j ACCEPT
    cambio=1
  fi
done
if [ "$cambio" = 1 ] && command -v netfilter-persistent >/dev/null; then
  sudo netfilter-persistent save
fi

paso "Docker Engine"
# Sin preguntas y esperando el bloqueo de apt (en el primer arranque corren actualizaciones automaticas)
APT=(sudo env DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a apt-get -o DPkg::Lock::Timeout=900)
if ! command -v docker >/dev/null; then
  "${APT[@]}" update -y
  "${APT[@]}" install -y ca-certificates curl
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  sudo chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  "${APT[@]}" update -y
  "${APT[@]}" install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
sudo docker compose version

paso "Archivo .env"
if [ ! -f .env ]; then
  # Mismas reglas que scripts/bd.py generar-env, sin dependencias externas
  python3 - <<'PY'
import secrets, string
from pathlib import Path
alfabeto = string.ascii_letters + string.digits
lineas = []
for linea in Path(".env.example").read_text(encoding="utf-8").splitlines():
    if "=" in linea and not linea.startswith("#"):
        k, v = linea.split("=", 1)
        if k.startswith(("PG_ADMIN_PASSWORD", "CLAVE_", "JWT_SECRETO")):
            v = "".join(secrets.choice(alfabeto) for _ in range(40 if k == "JWT_SECRETO" else 24))
        linea = f"{k}={v}"
    lineas.append(linea)
Path(".env").write_text("\n".join(lineas) + "\n", encoding="utf-8")
PY
  chmod 600 .env
  echo ".env creado con claves aleatorias"
fi
# El dominio y el origen de la web se actualizan en cada ejecucion. CLAVE_DEMO (clave comun de
# versiones anteriores) se elimina: cada usuario tiene ahora su propia clave.
sed -i '/^DOMINIO_API=/d;/^API_ORIGENES_CORS=/d;/^MODO_DEMO=/d;/^CLAVE_DEMO=/d' .env
printf 'DOMINIO_API=%s\nAPI_ORIGENES_CORS=%s\nMODO_DEMO=false\n' "$DOMINIO_API" "$URL_WEB" >> .env

paso "Cluster de 6 nodos, API y Caddy"
sudo docker compose -f docker/compose.yml -f docker/compose.prod.yml --env-file .env up -d --build

# Contenedor temporal de la imagen de la API en la red del cluster, con el proyecto montado.
# Las evidencias quedan en .entregables/ dentro del proyecto (ignorada por git).
EJECUTAR=(sudo docker run --rm --network bd_red_wan -u "$(id -u):$(id -g)" -e HOME=/tmp
          -e BD_PATRON_NODO='nodo{n}:5432' -e BD_ENTREGABLES=/repo/.entregables
          -v "$RAIZ:/repo" -w /repo boliviadistribucion-api)

if [ ! -f .datos_cargados ]; then
  paso "Carga de las 52.000 ventas"
  "${EJECUTAR[@]}" python scripts/cargar_datos.py
  touch .datos_cargados
fi

paso "Verificacion de la fragmentacion"
"${EJECUTAR[@]}" python scripts/verificar.py

paso "Usuarios de la API (una clave distinta por usuario)"
# La API los crea al iniciar en su volumen (solo la primera vez); aqui se espera a que existan y se
# copia la lista para el administrador
for _ in $(seq 1 30); do
  sudo docker exec bd_api test -s /srv/datos/credenciales.json && break
  sleep 2
done
sudo docker exec bd_api cat /srv/datos/credenciales.json > "$HOME/credenciales-boliviadistribucion.json"
chmod 600 "$HOME/credenciales-boliviadistribucion.json"
echo "Claves de los 21 usuarios en $HOME/credenciales-boliviadistribucion.json (entregar a cada persona)"

paso "Prueba por HTTPS (el certificado puede tardar un par de minutos)"
for _ in $(seq 1 36); do
  if curl -fsS "https://$DOMINIO_API/api/ping"; then
    printf '\nAPI publicada en https://%s\n' "$DOMINIO_API"
    exit 0
  fi
  sleep 5
done
echo "La API no respondio por HTTPS; revisar: sudo docker logs bd_caddy" >&2
exit 1
