#!/usr/bin/env bash
# Captura la evidencia del despliegue en linea (salidas reales, sin editar). Se ejecuta desde la
# laptop con la llave SSH del servidor; no inicia sesion en la web ni en la API.
#   bash scripts/evidencia_despliegue.sh <ip> <dominio_api> <url_web> > ../BoliviaDistribucion-entregables/resultados/fase5/01_despliegue_en_linea.txt
set -u
IP="${1:-147.15.12.217}"
API="https://${2:-api.147-15-12-217.sslip.io}"
WEB="${3:-https://boliviadistribucion.vercel.app}"
SSH=(ssh -i "$HOME/.ssh/boliviadistribucion" "ubuntu@$IP")

titulo() { printf '\n%s\n%s\n' "$1" "------------------------------------------------------------------------------"; }

echo "Despliegue en linea de BoliviaDistribucion - evidencia"
echo "Capturado (UTC): $(date -u '+%Y-%m-%d %H:%M:%S')"
echo "Servidor: Oracle Cloud, region sa-saopaulo-1, IP publica $IP"
echo "API: $API"
echo "Web: $WEB"

titulo "1. Servidor (por SSH con llave)"
"${SSH[@]}" 'echo "Arquitectura: $(uname -m)"; . /etc/os-release; echo "Sistema: $PRETTY_NAME"; echo "vCPU: $(nproc)"; free -h | head -2; df -h / | tail -1; sudo docker version --format "Docker Engine {{.Server.Version}}"; sudo docker compose version'

titulo "2. Contenedores en el servidor"
"${SSH[@]}" 'sudo docker ps --format "table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"'

titulo "3. Datos cargados (consulta en el nodo 1, La Paz)"
"${SSH[@]}" "sudo docker exec bd_nodo1 psql -U admin_nodo -d nodo1 -c \"SELECT departamento_id, count(*) AS ventas FROM ventas_nacionales GROUP BY 1 ORDER BY 1\" -c \"SELECT count(*) AS total_ventas FROM ventas_nacionales\""

titulo "4. Verificacion de la fragmentacion ejecutada en el servidor (resumen)"
# .entregables/ es la ubicacion actual; informe/ la de los despliegues anteriores a 2026-12-08
"${SSH[@]}" 'f=$(ls ~/boliviadistribucion/{.entregables,informe}/resultados/fase2/02_verificacion_fragmentacion.txt 2>/dev/null | head -1); grep -E "^\s*\[(OK|FALLA)\]|^RESULTADO" "$f" | sed "s/ -> .*//"'

titulo "5. API desde internet"
echo "GET $API/api/ping"
curl -s "$API/api/ping"; echo
echo "GET $API/api/salud sin token -> codigo HTTP $(curl -s -o /dev/null -w '%{http_code}' "$API/api/salud") (requiere autenticacion)"
echo "GET http://${API#https://}/api/ping (HTTP) -> codigo $(curl -s -o /dev/null -w '%{http_code}' "http://${API#https://}/api/ping") (Caddy redirige a HTTPS)"
echo "Cabeceras de seguridad:"
curl -s -D - -o /dev/null "$API/api/ping" | grep -iE "^(strict-transport-security|x-content-type-options|referrer-policy|server):" | tr -d '\r'

titulo "6. Certificado HTTPS"
echo | openssl s_client -connect "$IP:443" -servername "${API#https://}" 2>/dev/null | openssl x509 -noout -subject -issuer -dates

titulo "7. CORS: solo la web publicada puede llamar a la API desde el navegador"
for origen in "$WEB" "https://otro-sitio.example"; do
  permitido=$(curl -s -D - -o /dev/null -X OPTIONS "$API/api/auth/login" -H "Origin: $origen" -H "Access-Control-Request-Method: POST" -H "Access-Control-Request-Headers: content-type" | grep -i "^access-control-allow-origin:" | tr -d '\r')
  echo "Origen $origen -> ${permitido:-sin Access-Control-Allow-Origin (rechazado)}"
done

titulo "8. Puertos expuestos (desde internet, espera de 5 s por puerto)"
for p in 22 80 443 5432 5441 8000; do
  if timeout 5 bash -c "exec 3<>/dev/tcp/$IP/$p" 2>/dev/null; then echo "puerto $p: abierto"; else echo "puerto $p: cerrado o filtrado"; fi
done

titulo "9. Web en Vercel"
for ruta in / /login; do echo "GET $WEB$ruta -> codigo $(curl -s -o /dev/null -w '%{http_code}' "$WEB$ruta")"; done
encontrado=""
for c in $(curl -s "$WEB/login" | grep -o 'src="/_next/[^"]*\.js"' | sed 's/src="//;s/"//' | sort -u); do
  curl -s "$WEB$c" | grep -q "${API#https://}" && encontrado="$c"
done
if [ -n "$encontrado" ]; then echo "URL de la API compilada en la web: si (en $encontrado)"; else echo "URL de la API compilada en la web: no encontrada"; fi

titulo "10. Usuarios de la API en el servidor (sin mostrar claves)"
"${SSH[@]}" 'sudo docker exec bd_api python -c "
import json, bcrypt
u = json.load(open(\"/srv/datos/usuarios.json\")); c = json.load(open(\"/srv/datos/credenciales.json\"))
print(\"Usuarios:\", len(u), \"| hashes bcrypt distintos:\", len(set(x[\"hash\"] for x in u)), \"| claves distintas:\", len(set(c.values())))
print(\"Cada hash corresponde a la clave de su usuario:\", all(bcrypt.checkpw(c[x[\"usuario\"]].encode(), x[\"hash\"].encode()) for x in u))
"; grep -c "^CLAVE_DEMO=" ~/boliviadistribucion/.env | sed "s/^/Lineas CLAVE_DEMO (clave comun) en el .env del servidor: /"; sudo docker volume ls --format "{{.Name}}" | grep api_datos | sed "s/^/Volumen persistente de usuarios: /"'
