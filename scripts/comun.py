"""Utilidades compartidas por los scripts del proyecto BoliviaDistribucion.

Topologia, lectura del .env, conexiones a cada nodo y registro de evidencias.
"""
from __future__ import annotations

import datetime as dt
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import psycopg

RAIZ = Path(__file__).resolve().parent.parent
# Las evidencias de las pruebas son entregables del informe y no se guardan en el repositorio:
# por defecto van a la carpeta hermana BoliviaDistribucion-entregables (o a BD_ENTREGABLES).
ENTREGABLES = Path(os.environ.get("BD_ENTREGABLES") or RAIZ.parent / "BoliviaDistribucion-entregables")
DIR_EVIDENCIAS = ENTREGABLES / "resultados"
COMPOSE = ["docker", "compose", "-f", str(RAIZ / "docker" / "compose.yml"), "--env-file", str(RAIZ / ".env")]

# (codigo, numero, nombre, capital, nodo)
DEPARTAMENTOS = [
    ("LP", 1, "La Paz", "La Paz", 1),
    ("SC", 2, "Santa Cruz", "Santa Cruz de la Sierra", 2),
    ("CB", 3, "Cochabamba", "Cochabamba", 3),
    ("TJ", 4, "Tarija", "Tarija", 4),
    ("CH", 5, "Chuquisaca", "Sucre", 4),
    ("OR", 6, "Oruro", "Oruro", 5),
    ("PO", 7, "Potosi", "Potosi", 5),
    ("BE", 8, "Beni", "Trinidad", 6),
    ("PA", 9, "Pando", "Cobija", 6),
]
NUM_DEPTO = {d[0]: d[1] for d in DEPARTAMENTOS}
NODO_DEPTO = {d[0]: d[4] for d in DEPARTAMENTOS}

NODOS = {
    1: {"nombre": "La Paz", "puerto": 5441, "deptos": ["LP"]},
    2: {"nombre": "Santa Cruz", "puerto": 5442, "deptos": ["SC"]},
    3: {"nombre": "Cochabamba", "puerto": 5443, "deptos": ["CB"]},
    4: {"nombre": "Tarija", "puerto": 5444, "deptos": ["TJ", "CH"]},
    5: {"nombre": "Oruro", "puerto": 5445, "deptos": ["OR", "PO"]},
    6: {"nombre": "Beni", "puerto": 5446, "deptos": ["BE", "PA"]},
}
for _n, _d in NODOS.items():
    _d["base"] = f"nodo{_n}"
    _d["contenedor"] = f"bd_nodo{_n}"


def cargar_env() -> dict[str, str]:
    """Lee .env (clave=valor) sin dependencias externas."""
    valores: dict[str, str] = {}
    ruta = RAIZ / ".env"
    if not ruta.exists():
        sys.exit("No existe .env. Ejecute: python scripts/bd.py generar-env")
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#") and "=" in linea:
            k, v = linea.split("=", 1)
            valores[k.strip()] = v.strip()
    return valores


_ENV: dict[str, str] | None = None


def env() -> dict[str, str]:
    global _ENV
    if _ENV is None:
        _ENV = cargar_env()
    return _ENV


CLAVES_USUARIO = {
    "admin_nodo": "PG_ADMIN_PASSWORD",
    "app_rw": "CLAVE_APP_RW",
    "fdw_lector": "CLAVE_FDW_LECTOR",
    "app_2pc": "CLAVE_APP_2PC",
}


def conectar(nodo: int, usuario: str = "admin_nodo", autocommit: bool = True,
             timeout: int = 3, **kwargs) -> psycopg.Connection:
    """Conexion directa a un nodo: desde el host por los puertos 5441..5446 o, si se define
    BD_PATRON_NODO (por ejemplo "nodo{n}:5432", igual que la API), dentro de la red Docker."""
    patron = os.environ.get("BD_PATRON_NODO")
    if patron:
        host, puerto = patron.format(n=nodo).rsplit(":", 1)
    else:
        host, puerto = os.environ.get("BD_HOST", "localhost"), NODOS[nodo]["puerto"]
    return psycopg.connect(
        host=host,
        port=int(puerto),
        dbname=NODOS[nodo]["base"],
        user=usuario,
        password=env()[CLAVES_USUARIO[usuario]],
        connect_timeout=timeout,
        autocommit=autocommit,
        application_name="scripts_bolivia",
        **kwargs,
    )


def fila(conn: psycopg.Connection, consulta: Any, params: Any = None) -> tuple[Any, ...]:
    """Ejecuta una consulta que siempre devuelve una fila (count, funciones, CALL)."""
    resultado = conn.execute(consulta, params).fetchone()
    if resultado is None:
        raise LookupError("La consulta no devolvio ninguna fila")
    return resultado


def valor(conn: psycopg.Connection, consulta: Any, params: Any = None) -> Any:
    """Primer valor de una consulta que siempre devuelve una fila."""
    return fila(conn, consulta, params)[0]


def docker(*args: str, check: bool = True, capturar: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], check=check, text=True,
                          capture_output=capturar, encoding="utf-8", errors="replace")


def compose(*args: str, check: bool = True, capturar: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run([*COMPOSE, *args], check=check, text=True,
                          capture_output=capturar, encoding="utf-8", errors="replace")


def ahora() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Evidencia:
    """Acumula lineas en pantalla y las guarda en <entregables>/resultados/<fase>/<nombre>.txt"""

    def __init__(self, fase: str, nombre: str, titulo: str):
        self.ruta = DIR_EVIDENCIAS / fase / f"{nombre}.txt"
        self.lineas: list[str] = []
        self.ok = True
        self.p("=" * 78)
        self.p(titulo)
        self.p(f"Fecha de ejecucion: {ahora()}")
        self.p("=" * 78)

    def p(self, texto: str = "") -> None:
        print(texto, flush=True)
        self.lineas.append(texto)

    def check(self, condicion: bool, descripcion: str) -> bool:
        self.p(f"  [{'OK' if condicion else 'FALLA'}] {descripcion}")
        if not condicion:
            self.ok = False
        return condicion

    def tabla(self, columnas: list[str], filas: list[tuple]) -> None:
        cols = [str(c) for c in columnas]
        datos = [["" if v is None else str(v) for v in f] for f in filas]
        anchos = [max(len(c), *(len(f[i]) for f in datos)) if datos else len(c) for i, c in enumerate(cols)]
        self.p("  " + " | ".join(c.ljust(anchos[i]) for i, c in enumerate(cols)))
        self.p("  " + "-+-".join("-" * a for a in anchos))
        for f in datos:
            self.p("  " + " | ".join(v.ljust(anchos[i]) for i, v in enumerate(f)))

    def guardar(self) -> Path:
        self.p("-" * 78)
        self.p(f"RESULTADO: {'TODAS LAS VERIFICACIONES PASARON' if self.ok else 'HAY VERIFICACIONES FALLIDAS'}")
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta.write_text("\n".join(self.lineas) + "\n", encoding="utf-8")
        print(f"Evidencia guardada en {self.ruta.relative_to(RAIZ)}")
        return self.ruta
