# BoliviaDistribución - Sistema de base de datos distribuida de 6 nodos

Proyecto de la materia Bases de Datos II (INF212), UAGRM - FICCT, docente Ing. Jorge Ramirez.
Empresa ficticia de logística con sedes en los 9 departamentos de Bolivia que migra de un servidor
central a un sistema de gestión de bases de datos distribuidas (SGBDD) con PostgreSQL 16.

- **Fragmentación horizontal** de VENTAS, ALMACENES y CLIENTES por departamento; **derivada** de
  DETALLE_VENTA e INVENTARIO; **vertical** de CLIENTES (contacto en cada sede, crédito solo en La Paz).
- **Replicación total** del catálogo de productos desde La Paz (publicación/suscripción).
- **Transparencia**: `SELECT * FROM ventas_nacionales` desde cualquier nodo, con poda de fragmentos.
- **2PC explícito** para traspasos entre almacenes de distintas sedes y para ventas a crédito,
  con recuperador de transacciones en duda y detector de fallos por latidos.
- **Autonomía local**: con un nodo caído, los otros cinco siguen vendiendo; las consultas nacionales
  devuelven un resultado parcial marcado o se niegan, nunca ocultan la falta de datos.
- API FastAPI (patrón MVC) y aplicación web Next.js con roles.

El informe final (Word y PDF), sus figuras y las salidas de las pruebas son entregables y no se
guardan en el repositorio. Los scripts de pruebas escriben sus resultados en
`../BoliviaDistribucion-entregables/resultados/` (otra carpeta con la variable `BD_ENTREGABLES`) y
toda cifra del informe sale de esas corridas reales.

## Topología

| Nodo | Sede | Departamentos | Contenedor | Puerto del host | IP en la red Docker |
|---|---|---|---|---|---|
| N1 | La Paz (central, maestro del catálogo, datos financieros) | LP | bd_nodo1 | 5441 | 172.30.0.11 |
| N2 | Santa Cruz | SC | bd_nodo2 | 5442 | 172.30.0.12 |
| N3 | Cochabamba | CB | bd_nodo3 | 5443 | 172.30.0.13 |
| N4 | Tarija (sub-nodo Sur) | TJ, CH | bd_nodo4 | 5444 | 172.30.0.14 |
| N5 | Oruro (sub-nodo Occidente) | OR, PO | bd_nodo5 | 5445 | 172.30.0.15 |
| N6 | Beni (sub-nodo Oriente) | BE, PA | bd_nodo6 | 5446 | 172.30.0.16 |

Servicios auxiliares: `bd_configurador` (crea las suscripciones del catálogo), `bd_recuperador`
(detector de fallos y recuperador 2PC) y `bd_central` (línea base centralizada, solo para la prueba
de estrés; puerto 5440, perfil `linea-base`).

## Requisitos

- Docker Desktop con WSL 2 (o Docker Engine en Linux) y Docker Compose v2.24 o superior.
- Python 3.12 y Node.js 24 (versiones con las que se probó).
- En Windows sin `make`, use `.\bd.ps1 <comando>` en lugar de `make <comando>`.

## Puesta en marcha (entorno local)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r api/requirements.txt
.\bd.ps1 generar-env        # crea .env con claves aleatorias (nunca se sube a git)
.\bd.ps1 arriba             # levanta los 6 nodos, el configurador y el recuperador
.\bd.ps1 datos              # genera y carga las 52.000 ventas (semilla 2026)
.\bd.ps1 verificar          # completitud, disyunción, reconstrucción y replicación
.\bd.ps1 estado             # nodos, detector de fallos y huella del catálogo
```

API y web (dos terminales, o la configuración "API + Web" de VS Code):

```powershell
.\.venv\Scripts\python.exe api/crear_usuarios.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir api --port 8000
```

```powershell
cd web; npm install; npm run dev
```

La web queda en http://localhost:3000 y la documentación interactiva de la API en
http://localhost:8000/api/docs. Usuarios: `admin`, `gerente`, `auditor`, `jefe.<depto>` y
`vendedor.<depto>` (`lp`, `sc`, `cb`, `tj`, `ch`, `or`, `po`, `be`, `pa`). Cada uno tiene su propia
clave aleatoria: `api/crear_usuarios.py` las deja en `api/credenciales.json` (fuera del
repositorio) y `--regenerar [usuario]` crea claves nuevas.

## Comandos

| Comando | Qué hace |
|---|---|
| `arriba` / `abajo` / `limpiar` | Levantar, detener, o detener y borrar volúmenes |
| `datos` / `restablecer` | Cargar datos; `restablecer` = limpiar + arriba + datos |
| `verificar` | Pruebas de fragmentación y replicación |
| `transparencia` | Consultas globales, JOIN distribuido, poda de particiones |
| `pruebas-2pc` | Traspasos 2PC con fallos inyectados, concurrencia y crédito |
| `pruebas-autonomia` | Caídas de Beni (detenido y congelado) y aislamiento de red de Oruro |
| `pruebas-replicacion` | Retardo y convergencia del catálogo |
| `estres` | Distribuido (6 nodos) frente a centralizado (1 nodo) |
| `pruebas-api` | 26 pruebas de integración de la API contra el clúster real |
| `pruebas-permisos` | Matriz de permisos: los 21 usuarios, cada uno con su clave, por 17 acciones reales |
| `pruebas-completas` | Todo lo anterior en orden; reescribe los resultados de los entregables |
| `caida <n> --modo stop\|pause\|red` / `recuperar [n]` | Simular y revertir fallos |

## Estructura

```
api/          API FastAPI: modelos, controladores, servicios, nucleo y pruebas
web/          aplicación Next.js (App Router)
sql/          esquema versionado: roles, tablas locales, replicación, FDW, vistas globales, 2PC
docker/       compose.yml (local), compose.prod.yml y Caddyfile (producción), scripts del clúster
scripts/      bd.py (tareas), generador y carga de datos, pruebas que escriben los resultados
```

## Despliegue en línea

Publicado el 2026-12-08:

| Pieza | Dirección |
|---|---|
| Web (Vercel) | https://boliviadistribucion.vercel.app |
| API, 6 nodos y Caddy (Oracle Cloud, São Paulo) | https://api.147-15-12-217.sslip.io |

En producción los nodos no publican puertos, la API corre en su contenedor con un usuario sin
privilegios y Caddy es la única entrada (HTTPS). El servidor se prepara desde cero con:

```
bash scripts/desplegar_servidor.sh <dominio_api> <url_web>
```

La web se publica en Vercel con `NEXT_PUBLIC_API_URL` apuntando a la API. La guía completa es
el anexo H del informe y la evidencia del despliegue, `resultados/fase5/` de los entregables.

## Licencia

Código propio bajo licencia MIT (`LICENSE`). Software de terceros y créditos en el anexo L del
informe. Hecho en Bolivia - UAGRM FICCT.
