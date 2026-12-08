"""Almacenes e inventario: cada nodo gestiona solo el stock fisico de sus almacenes
(fragmentacion derivada); la consulta se dirige al nodo dueno del almacen."""
from __future__ import annotations

from typing import LiteralString

from ..nucleo.bd import conexion, fila
from ..nucleo.topologia import depto_de_almacen, nodo_de_depto


def almacenes(depto: str) -> list[dict]:
    with conexion(nodo_de_depto(depto)) as c:
        return c.execute(
            """SELECT a.id_almacen, a.nombre_almacen, a.departamento_id, a.direccion,
                      count(i.*) AS productos, coalesce(sum(i.stock_actual), 0) AS unidades,
                      count(*) FILTER (WHERE i.stock_actual < i.stock_minimo) AS bajo_minimo
                 FROM almacenes a LEFT JOIN inventario i USING (id_almacen)
                WHERE a.departamento_id = %s
                GROUP BY a.id_almacen ORDER BY a.id_almacen""", (depto,)).fetchall()


def inventario(id_almacen: int, buscar: str | None, solo_bajo_minimo: bool, limite: int, desde: int) -> dict | None:
    depto = depto_de_almacen(id_almacen)
    if depto is None:
        return None
    filtros: list[LiteralString] = ["i.id_almacen = %s"]
    params: list[object] = [id_almacen]
    if buscar:
        filtros.append("p.nombre ILIKE %s")
        params.append(f"%{buscar}%")
    if solo_bajo_minimo:
        filtros.append("i.stock_actual < i.stock_minimo")
    where = " AND ".join(filtros)
    nodo = nodo_de_depto(depto)
    with conexion(nodo) as c:
        total = fila(c, f"""SELECT count(*) AS n FROM inventario i JOIN productos_catalogo p USING (id_producto)
                              WHERE {where}""", params)["n"]
        filas = c.execute(
            f"""SELECT i.id_producto, p.nombre, p.categoria, i.stock_actual, i.stock_minimo,
                       i.stock_actual < i.stock_minimo AS bajo_minimo
                  FROM inventario i JOIN productos_catalogo p USING (id_producto)
                 WHERE {where} ORDER BY i.id_producto LIMIT %s OFFSET %s""", params + [limite, desde]).fetchall()
    return {"id_almacen": id_almacen, "departamento": depto, "nodo": nodo, "total": total, "inventario": filas}
