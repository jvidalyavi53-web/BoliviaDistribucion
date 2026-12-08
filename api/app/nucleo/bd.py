"""Conexiones a los nodos. La API se conecta SIEMPRE con app_rw (nunca superusuario),
con timeouts cortos, y abre una conexion por operacion: si un nodo cae, solo fallan
las operaciones que lo necesitan.

Antes de conectarse a un nodo la API consulta la vista del detector de fallos
(funcion nodos_caidos() de cualquier nodo disponible, guardada 2 s en memoria):
un nodo marcado caido se informa al instante (HTTP 503) sin esperar el timeout."""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from typing import Callable, Iterator, TypeVar

import psycopg
from psycopg.abc import Params, QueryNoTemplate
from psycopg.rows import DictRow, dict_row

from .config import config
from .topologia import NODOS

T = TypeVar("T")
VIGENCIA_VISTA_SEG = 2.0

# Conexion cuyas filas son diccionarios (columna -> valor)
Conexion = psycopg.Connection[DictRow]


class NodoNoDisponible(Exception):
    def __init__(self, nodo: int):
        super().__init__(f"Nodo {nodo} no disponible")
        self.nodo = nodo


class ConsultaGlobalNoDisponible(Exception):
    """Una consulta estricta necesita los 6 nodos y alguno esta caido."""

    def __init__(self, caidos: set[int]):
        super().__init__(f"Nodos no disponibles: {sorted(caidos)}")
        self.caidos = caidos


def _abrir(nodo: int) -> Conexion:
    host, puerto = config.host_puerto(nodo)
    return Conexion.connect(host=host, port=puerto, dbname=f"nodo{nodo}", user="app_rw",
                            password=config.clave_app_rw, connect_timeout=3, autocommit=True,
                            row_factory=dict_row, application_name="api_bolivia",
                            options="-c statement_timeout=30000")


def fila(c: Conexion, consulta: QueryNoTemplate, params: Params | None = None) -> DictRow:
    """Ejecuta una consulta que siempre devuelve una fila (count, funciones, CALL)."""
    resultado = c.execute(consulta, params).fetchone()
    if resultado is None:
        raise LookupError("La consulta no devolvio ninguna fila")
    return resultado


_vista = {"momento": 0.0, "caidos": set()}
_vista_lock = threading.Lock()


def nodos_caidos(forzar: bool = False) -> set[int]:
    """Nodos que el detector de fallos marco caidos (leido de un nodo disponible)."""
    with _vista_lock:
        if not forzar and time.monotonic() - _vista["momento"] < VIGENCIA_VISTA_SEG:
            return set(_vista["caidos"])
        previos = set(_vista["caidos"])
    caidos: set[int] | None = None
    # se pregunta primero a los nodos que se creen vivos
    for n in sorted(NODOS, key=lambda k: (k in previos, k)):
        try:
            with _abrir(n) as c:
                caidos = set(fila(c, "SELECT nodos_caidos() AS c")["c"])
            break
        except psycopg.Error:
            continue
    if caidos is None:
        caidos = set(NODOS)
    with _vista_lock:
        _vista["momento"] = time.monotonic()
        _vista["caidos"] = caidos
    return set(caidos)


@contextmanager
def conexion(nodo: int, rol_gerencia: bool = False, verificar: bool = True) -> Iterator[Conexion]:
    if verificar and nodo in nodos_caidos():
        raise NodoNoDisponible(nodo)
    try:
        conn = _abrir(nodo)
    except psycopg.OperationalError as e:
        raise NodoNoDisponible(nodo) from e
    try:
        if rol_gerencia:
            conn.execute("SET ROLE rol_gerencia")
        yield conn
    except psycopg.OperationalError as e:
        if conn.broken or conn.closed:
            raise NodoNoDisponible(nodo) from e
        raise
    finally:
        conn.close()


def primer_nodo_disponible(preferidos: list[int]) -> int:
    caidos = nodos_caidos()
    for n in preferidos + [k for k in NODOS if k not in preferidos]:
        if n not in caidos:
            return n
    raise NodoNoDisponible(preferidos[0])


def en_paralelo(funcion: Callable[[int], T], nodos: list[int]) -> dict[int, T | Exception]:
    """Ejecuta funcion(nodo) en paralelo; un nodo lento o caido no retrasa a los demas."""
    with ThreadPoolExecutor(max_workers=max(1, len(nodos))) as ex:
        futuros = {n: ex.submit(funcion, n) for n in nodos}
    salida: dict[int, T | Exception] = {}
    for n, f in futuros.items():
        try:
            salida[n] = f.result()
        except Exception as e:  # se informa por nodo
            salida[n] = e
    return salida
