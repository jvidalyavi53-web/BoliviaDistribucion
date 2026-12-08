"""Consultas nacionales sobre las relaciones globales (transparencia de localizacion).

Politica ante caidas:
  - Reporte de ventas por departamento: si el detector de fallos ve los 6 nodos se usa la
    vista global estricta; si falta alguno se usa resumen_ventas_tolerante(), que marca
    explicitamente los departamentos sin datos (resultado PARCIAL, nunca silencioso).
  - Stock nacional: es estricto (no tiene sentido un total parcial); con un nodo caido se
    responde 503 indicando que nodo falta.
Cualquier nodo puede resolver una consulta global (todos tienen las particiones foraneas);
se prefiere La Paz y, si no responde, otro nodo."""
from __future__ import annotations

from typing import LiteralString

import psycopg

from ..nucleo.bd import Conexion, ConsultaGlobalNoDisponible, conexion, nodos_caidos, primer_nodo_disponible
from ..nucleo.topologia import NODOS

LIMITE_GLOBAL_MS = 15000


def _preparar(c: Conexion) -> None:
    c.execute("SELECT set_config('statement_timeout', %s, false)", (str(LIMITE_GLOBAL_MS),))


def reporte_ventas() -> dict:
    caidos = nodos_caidos()
    nodo = primer_nodo_disponible([1])
    with conexion(nodo) as c:
        _preparar(c)
        if not caidos:
            try:
                filas = c.execute("SELECT * FROM reporte_ventas_departamento").fetchall()
                return {"parcial": False, "nodo_consultado": nodo, "nodos_no_disponibles": [], "departamentos": filas}
            except psycopg.OperationalError:
                caidos = nodos_caidos(forzar=True)  # un nodo cayo entre la verificacion y la consulta
        filas = c.execute("SELECT * FROM resumen_ventas_tolerante()").fetchall()
    sin_datos = sorted({f["id_nodo"] for f in filas if f["estado"] != "DISPONIBLE"})
    return {"parcial": True, "nodo_consultado": nodo,
            "nodos_no_disponibles": [{"nodo": n, "sede": NODOS[n]["sede"]} for n in sin_datos],
            "departamentos": filas}


def stock_nacional(buscar: str | None, solo_bajo_minimo: bool, limite: int) -> dict:
    caidos = nodos_caidos()
    if caidos:
        raise ConsultaGlobalNoDisponible(caidos)
    filtros: list[LiteralString] = []
    params: list[object] = []
    if buscar:
        filtros.append("nombre ILIKE %s")
        params.append(f"%{buscar}%")
    if solo_bajo_minimo:
        filtros.append("almacenes_bajo_minimo > 0")
    where = ("WHERE " + " AND ".join(filtros)) if filtros else ""
    nodo = primer_nodo_disponible([1])
    with conexion(nodo) as c:
        _preparar(c)
        filas = c.execute(f"""SELECT id_producto, nombre, categoria, stock_total, almacenes_bajo_minimo
                                FROM stock_nacional_producto {where}
                               ORDER BY almacenes_bajo_minimo DESC, stock_total LIMIT %s""",
                          params + [limite]).fetchall()
    return {"nodo_consultado": nodo, "productos": filas}


def stock_producto_por_almacen(id_producto: int) -> dict:
    """Stock de un producto en los 18 almacenes (inventario_nacional). Estricto."""
    caidos = nodos_caidos()
    if caidos:
        raise ConsultaGlobalNoDisponible(caidos)
    nodo = primer_nodo_disponible([1])
    with conexion(nodo) as c:
        _preparar(c)
        filas = c.execute("""SELECT i.id_almacen, a.nombre_almacen, a.departamento_id, i.stock_actual, i.stock_minimo
                               FROM inventario_nacional i JOIN almacenes_nacionales a USING (id_almacen)
                              WHERE i.id_producto = %s ORDER BY i.id_almacen""", (id_producto,)).fetchall()
    return {"id_producto": id_producto, "nodo_consultado": nodo, "almacenes": filas}
