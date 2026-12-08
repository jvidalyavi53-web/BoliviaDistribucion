"""Orquestador de tareas del proyecto BoliviaDistribucion.

Uso: python scripts/bd.py <comando> [opciones]
  generar-env            crea .env con claves aleatorias (si no existe)
  arriba                 levanta los 6 nodos, el configurador y el recuperador 2PC
  abajo                  detiene y elimina contenedores (conserva los datos)
  limpiar                elimina contenedores Y volumenes (borra todos los datos)
  datos                  genera y carga las 52.000 ventas
  restablecer            limpiar + arriba + datos (estado inicial para una demostracion)
  pruebas-completas      restablecer y correr TODAS las pruebas en orden (regenera la evidencia)
  verificar              puerta de calidad de la Fase 2
  estado                 salud de los 6 nodos (estado_nodo())
  caida <n> [--modo m]   simula la caida del nodo n: stop | pause | red
  recuperar [n]          recupera el nodo n (o todos los caidos)
  transparencia          pruebas de transparencia y consultas globales (Fase 3)
  pruebas-2pc            pruebas del protocolo 2PC y de sus fallos (Fase 3)
  pruebas-autonomia      caidas de Beni y Oruro con el resto operando (Fase 3)
  pruebas-replicacion    retardo y convergencia de la replica del catalogo (Fase 3)
  estres                 prueba de carga concurrente (Fase 3)
  pruebas-api            pruebas de integracion de la API (Fase 4)
  pruebas-permisos       matriz de permisos: 21 usuarios con su propia clave x 17 acciones (Fase 4)
"""
from __future__ import annotations

import argparse
import json
import secrets
import string
import subprocess
import sys
import time

from comun import NODOS, RAIZ, compose, conectar, docker, valor

PY = sys.executable
RED = "bd_red_wan"


def cmd_generar_env(_):
    destino = RAIZ / ".env"
    if destino.exists():
        print(".env ya existe; no se modifica.")
        return 0
    alfabeto = string.ascii_letters + string.digits
    lineas = []
    for linea in (RAIZ / ".env.example").read_text(encoding="utf-8").splitlines():
        if "=" in linea and not linea.startswith("#"):
            k, v = linea.split("=", 1)
            if k.startswith(("PG_ADMIN_PASSWORD", "CLAVE_", "JWT_SECRETO")):
                v = "".join(secrets.choice(alfabeto) for _ in range(40 if k == "JWT_SECRETO" else 24))
            linea = f"{k}={v}"
        lineas.append(linea)
    destino.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(".env creado con claves aleatorias (no se sube al repositorio).")
    return 0


def esperar_nodos(timeout: int = 180) -> bool:
    inicio = time.time()
    while time.time() - inicio < timeout:
        listos = 0
        for n in NODOS:
            try:
                with conectar(n, timeout=2) as c:
                    c.execute("SELECT 1")
                listos += 1
            except Exception:
                pass
        if listos == len(NODOS):
            return True
        time.sleep(2)
    return False


def cmd_arriba(_):
    inicio = time.time()
    compose("up", "-d")
    ok = esperar_nodos()
    print(f"Cluster {'listo' if ok else 'NO listo'} en {time.time() - inicio:.1f} s")
    return 0 if ok else 1


def cmd_abajo(_):
    compose("--profile", "linea-base", "down")
    return 0


def cmd_limpiar(_):
    # incluye la linea base centralizada (perfil linea-base) y su volumen
    compose("--profile", "linea-base", "down", "-v")
    return 0


def correr(script: str, *args: str) -> int:
    return subprocess.call([PY, str(RAIZ / "scripts" / script), *args])


def cmd_restablecer(_):
    cmd_limpiar(None)
    if cmd_arriba(None) != 0:
        return 1
    return correr("cargar_datos.py")


SECUENCIA_PRUEBAS = ["verificar.py", "pruebas_transparencia.py", "pruebas_2pc.py", "pruebas_autonomia.py",
                     "pruebas_replicacion.py", "pruebas_api.py", "pruebas_permisos.py", "estres.py"]


def cmd_pruebas_completas(_):
    inicio = time.time()
    resultados = [("restablecer (limpiar + arriba + datos)", cmd_restablecer(None))]
    # usuarios de la API con su clave propia (si ya existen no se cambia ninguna)
    resultados.append(("usuarios de la API", subprocess.run([PY, str(RAIZ / "api" / "crear_usuarios.py")]).returncode))
    for script in SECUENCIA_PRUEBAS:
        resultados.append((script, correr(script)))
    print()
    print("Resumen de la secuencia completa de pruebas")
    for nombre, rc in resultados:
        print(f"  {'OK   ' if rc == 0 else 'FALLA'} {nombre}")
    print(f"Duracion total: {(time.time() - inicio) / 60:.1f} min")
    return 0 if all(rc == 0 for _, rc in resultados) else 1


def estado_nodos() -> list[dict]:
    salida = []
    for n, info in NODOS.items():
        try:
            with conectar(n, timeout=2) as c:
                e = valor(c, "SELECT estado_nodo()")
            salida.append({"nodo": n, "sede": info["nombre"], "disponible": True, **e})
        except Exception as ex:
            salida.append({"nodo": n, "sede": info["nombre"], "disponible": False,
                           "error": str(ex).splitlines()[0] if str(ex) else type(ex).__name__})
    return salida


def cmd_estado(args):
    est = estado_nodos()
    if args.json:
        print(json.dumps(est, indent=2, ensure_ascii=False, default=str))
        return 0
    print(f"{'Nodo':5} {'Sede':11} {'Estado':14} {'Ventas':>7} {'Prep.2PC':>8} {'Tr.pend':>7} {'Cred.pend':>9}  Huella catalogo")
    for e in est:
        if e["disponible"]:
            cnt = e.get("conteos", {})
            print(f"N{e['nodo']:<4} {e['sede']:11} {'DISPONIBLE':14} {cnt.get('ventas', ''):>7} "
                  f"{e.get('preparadas', 0):>8} {e.get('traspasos_pendientes', 0):>7} "
                  f"{e.get('ventas_credito_pendientes', 0):>9}  {e.get('huella_catalogo', '')[:12]}")
        else:
            print(f"N{e['nodo']:<4} {e['sede']:11} {'NO DISPONIBLE':14} {e['error']}")
    return 0


def estado_contenedor(n: int) -> dict:
    r = docker("inspect", f"bd_nodo{n}", "--format",
               "{{.State.Status}}|{{.State.Paused}}|{{json .NetworkSettings.Networks}}", check=False)
    if r.returncode != 0:
        return {"status": "inexistente", "pausado": False, "en_red": False}
    status, pausado, redes = r.stdout.strip().split("|", 2)
    return {"status": status, "pausado": pausado == "true", "en_red": RED in redes}


def caida(n: int, modo: str) -> None:
    if modo == "stop":
        docker("stop", "-t", "5", f"bd_nodo{n}")
    elif modo == "pause":
        docker("pause", f"bd_nodo{n}")
    elif modo == "red":
        docker("network", "disconnect", RED, f"bd_nodo{n}")
    else:
        raise ValueError(modo)


def recuperar(n: int) -> list[str]:
    hecho = []
    e = estado_contenedor(n)
    if e["pausado"]:
        docker("unpause", f"bd_nodo{n}")
        hecho.append("reanudado")
    elif e["status"] in ("exited", "created"):
        docker("start", f"bd_nodo{n}")
        hecho.append("iniciado")
    if not e["en_red"]:
        docker("network", "connect", "--ip", f"172.30.0.1{n}", "--alias", f"nodo{n}", RED, f"bd_nodo{n}")
        hecho.append("reconectado a la red")
    return hecho


def cmd_caida(args):
    caida(args.nodo, args.modo)
    print(f"Nodo {args.nodo} ({NODOS[args.nodo]['nombre']}) fuera de servicio (modo {args.modo}).")
    return 0


def cmd_recuperar(args):
    nodos = [args.nodo] if args.nodo else list(NODOS)
    for n in nodos:
        hecho = recuperar(n)
        if hecho:
            print(f"Nodo {n}: {', '.join(hecho)}")
    ok = esperar_nodos(120)
    print("Todos los nodos disponibles." if ok else "Hay nodos que aun no responden.")
    return 0 if ok else 1


def main() -> int:
    p = argparse.ArgumentParser(description="Tareas de BoliviaDistribucion")
    sub = p.add_subparsers(dest="comando", required=True)
    for nombre in ("generar-env", "arriba", "abajo", "limpiar", "datos", "restablecer", "pruebas-completas",
                   "verificar", "transparencia",
                   "pruebas-2pc", "pruebas-autonomia", "pruebas-replicacion", "estres", "pruebas-api",
                   "pruebas-permisos"):
        sub.add_parser(nombre)
    s = sub.add_parser("estado")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("caida")
    s.add_argument("nodo", type=int, choices=list(NODOS))
    s.add_argument("--modo", choices=["stop", "pause", "red"], default="stop")
    s = sub.add_parser("recuperar")
    s.add_argument("nodo", type=int, nargs="?", choices=list(NODOS))
    a = p.parse_args()

    acciones = {
        "generar-env": cmd_generar_env, "arriba": cmd_arriba, "abajo": cmd_abajo, "limpiar": cmd_limpiar,
        "estado": cmd_estado, "caida": cmd_caida, "recuperar": cmd_recuperar, "restablecer": cmd_restablecer,
        "pruebas-completas": cmd_pruebas_completas,
        "datos": lambda _: correr("cargar_datos.py"),
        "verificar": lambda _: correr("verificar.py"),
        "transparencia": lambda _: correr("pruebas_transparencia.py"),
        "pruebas-2pc": lambda _: correr("pruebas_2pc.py"),
        "pruebas-autonomia": lambda _: correr("pruebas_autonomia.py"),
        "pruebas-replicacion": lambda _: correr("pruebas_replicacion.py"),
        "estres": lambda _: correr("estres.py"),
        "pruebas-api": lambda _: correr("pruebas_api.py"),
        "pruebas-permisos": lambda _: correr("pruebas_permisos.py"),
    }
    return acciones[a.comando](a)


if __name__ == "__main__":
    sys.exit(main())
