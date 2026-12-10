"""Crea los usuarios del sistema, cada uno con su PROPIA clave aleatoria.

Archivos que escribe (ninguno se sube al repositorio):
  usuarios.json      usuario, rol, departamento y hash bcrypt de la clave (lo lee la API)
  credenciales.json  usuario -> clave en texto, para entregar a cada persona (permisos 600)

Por defecto los dos van en api/; en el contenedor, en el volumen /srv/datos (variables
API_USUARIOS y API_CREDENCIALES). Si los usuarios ya existen no se tocan: reiniciar la API no
cambia ninguna clave. Para generar claves nuevas:
  python api/crear_usuarios.py --regenerar            todas
  python api/crear_usuarios.py --regenerar jefe.sc    solo las indicadas

Usuarios (nombres descriptivos del cargo, no de personas reales):
  admin                 administrador
  gerente               gerente nacional (consultas nacionales y datos financieros)
  auditor               auditor (solo lectura nacional y financiera)
  jefe.<depto>          jefe de sucursal de cada departamento (ej. jefe.sc)
  vendedor.<depto>      vendedor de cada departamento (ej. vendedor.be)
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
from pathlib import Path

import bcrypt
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[1]
load_dotenv(RAIZ / ".env")
DEPTOS = [("LP", 1, "La Paz"), ("SC", 2, "Santa Cruz"), ("CB", 3, "Cochabamba"), ("TJ", 4, "Tarija"),
          ("CH", 5, "Chuquisaca"), ("OR", 6, "Oruro"), ("PO", 7, "Potosí"), ("BE", 8, "Beni"), ("PA", 9, "Pando")]
# Sin caracteres que se confunden al leerlos o dictarlos (0/O, 1/l/I)
ALFABETO = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def plantilla() -> list[dict]:
    usuarios = [
        {"usuario": "admin", "nombre": "Administrador del sistema", "rol": "admin", "departamento": None, "id_empleado": 0},
        {"usuario": "gerente", "nombre": "Gerencia nacional", "rol": "gerente_nacional", "departamento": None, "id_empleado": 0},
        {"usuario": "auditor", "nombre": "Auditoría", "rol": "auditor", "departamento": None, "id_empleado": 0},
    ]
    for cod, num, nombre in DEPTOS:
        usuarios.append({"usuario": f"jefe.{cod.lower()}", "nombre": f"Jefe de sucursal {nombre}",
                         "rol": "jefe_sucursal", "departamento": cod, "id_empleado": num * 1000 + 1})
        usuarios.append({"usuario": f"vendedor.{cod.lower()}", "nombre": f"Vendedor {nombre}",
                         "rol": "vendedor", "departamento": cod, "id_empleado": num * 1000 + 2})
    return usuarios


def clave_aleatoria() -> str:
    """Tres grupos de 4 caracteres (ej. Xk7p-Qm3r-Ty9w): unos 69 bits, facil de copiar o dictar."""
    return "-".join("".join(secrets.choice(ALFABETO) for _ in range(4)) for _ in range(3))


def escribir_privado(ruta: Path, contenido: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(contenido.encode("utf-8"))
    try:
        os.chmod(ruta, 0o600)
    except OSError:
        pass  # en Windows los permisos POSIX no aplican


def main() -> int:
    p = argparse.ArgumentParser(description="Crea los usuarios con una clave aleatoria distinta para cada uno")
    p.add_argument("--regenerar", nargs="*", metavar="USUARIO",
                   help="genera claves nuevas: para todos (sin nombres) o solo para los usuarios indicados")
    a = p.parse_args()

    destino = Path(os.environ.get("API_USUARIOS", str(RAIZ / "api" / "usuarios.json")))
    archivo_claves = Path(os.environ.get("API_CREDENCIALES", str(destino.with_name("credenciales.json"))))
    existentes = {u["usuario"]: u for u in json.loads(destino.read_text(encoding="utf-8"))} if destino.exists() else {}
    claves = json.loads(archivo_claves.read_text(encoding="utf-8")) if archivo_claves.exists() else {}

    nombres = [u["usuario"] for u in plantilla()]
    if a.regenerar is None:
        renovar = [n for n in nombres if n not in existentes]
    else:
        desconocidos = sorted(set(a.regenerar) - set(nombres))
        if desconocidos:
            print(f"Usuarios inexistentes: {', '.join(desconocidos)}")
            return 1
        renovar = a.regenerar or nombres
    if not renovar:
        # Sin claves nuevas: solo se sincronizan los datos visibles (nombre, rol, sede) con la plantilla,
        # conservando cada hash. Asi una correccion de un nombre llega tambien a usuarios ya creados.
        actualizados = [{**u, "hash": existentes[u["usuario"]]["hash"]} for u in plantilla()]
        cambios = [u["usuario"] for u in actualizados
                   if {k: v for k, v in existentes[u["usuario"]].items() if k != "hash"} != {k: v for k, v in u.items() if k != "hash"}]
        if cambios:
            escribir_privado(destino, json.dumps(actualizados, indent=2, ensure_ascii=False) + "\n")
        print(f"Los {len(nombres)} usuarios ya existen en {destino}; no se cambio ninguna clave"
              + (f"; datos visibles actualizados: {', '.join(cambios)}" if cambios else "")
              + " (use --regenerar para generar claves nuevas)")
        return 0

    usuarios = []
    for u in plantilla():
        if u["usuario"] in renovar:
            clave = clave_aleatoria()
            claves[u["usuario"]] = clave
            u["hash"] = bcrypt.hashpw(clave.encode(), bcrypt.gensalt(rounds=12)).decode()
        else:
            u["hash"] = existentes[u["usuario"]]["hash"]
        usuarios.append(u)

    escribir_privado(destino, json.dumps(usuarios, indent=2, ensure_ascii=False) + "\n")
    escribir_privado(archivo_claves, json.dumps({n: claves[n] for n in nombres if n in claves}, indent=2) + "\n")
    print(f"{len(renovar)} clave(s) nueva(s) de {len(nombres)} usuarios. Hashes en {destino}; "
          f"claves en {archivo_claves} (entregar a cada persona y no subir al repositorio)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
