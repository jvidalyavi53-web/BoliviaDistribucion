

"""Catalogo de productos: replica total. Se lee del nodo de la sede del usuario; si ese nodo
no responde se lee de cualquier otra replica (transparencia de replicacion). Las
modificaciones solo se aceptan en el maestro (Nodo 1, La Paz) y se propagan solas."""
from __future__ import annotations

from decimal import Decimal
from typing import LiteralString

from ..nucleo.bd import conexion, fila, primer_nodo_disponible


def listar(nodo_preferido: int, buscar: str | None, categoria: str | None, limite: int, desde: int) -> dict:
    nodo = primer_nodo_disponible([nodo_preferido])
    filtros: list[LiteralString] = []
    params: list[object] = []
    if buscar:
        filtros.append("(nombre ILIKE %s OR codigo_barras = %s)")
        params += [f"%{buscar}%", buscar]
    if categoria:
        filtros.append("categoria = %s")
        params.append(categoria)
    where = ("WHERE " + " AND ".join(filtros)) if filtros else ""
    with conexion(nodo) as c:
        total = fila(c, f"SELECT count(*) AS n FROM productos_catalogo {where}", params)["n"]
        filas = c.execute(
            f"""SELECT id_producto, codigo_barras, nombre, descripcion, precio_unitario, categoria, actualizado_en
                  FROM productos_catalogo {where} ORDER BY id_producto LIMIT %s OFFSET %s""",
            params + [limite, desde]).fetchall()
        huella = fila(c, "SELECT huella_catalogo() AS h")["h"]
    return {"nodo_consultado": nodo, "replica_de_respaldo": nodo != nodo_preferido, "total": total,
            "huella_catalogo": huella, "productos": filas}


def categorias(nodo_preferido: int) -> list[str]:
    nodo = primer_nodo_disponible([nodo_preferido])
    with conexion(nodo) as c:
        return [f["categoria"] for f in c.execute(
            "SELECT DISTINCT categoria FROM productos_catalogo ORDER BY 1").fetchall()]


def cambiar_precio(id_producto: int, precio: Decimal) -> dict | None:
    with conexion(1) as c:
        return c.execute(
            """UPDATE productos_catalogo SET precio_unitario = %s WHERE id_producto = %s
               RETURNING id_producto, nombre, precio_unitario, actualizado_en""",
            (precio, id_producto)).fetchone()
