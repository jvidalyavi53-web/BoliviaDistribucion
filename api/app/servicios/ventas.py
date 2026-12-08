"""Ventas: operacion LOCAL en el nodo del departamento (fragmento de ventas, inventario propio
y catalogo replicado). Una venta a credito ademas se valida con el Nodo 1 mediante 2PC; si
el Nodo 1 no responde la venta queda PENDIENTE_VALIDACION_CREDITO y el recuperador la
valida cuando vuelve (autonomia local)."""
from __future__ import annotations

import json

from ..modelos.esquemas import VentaNueva
from ..nucleo.bd import Conexion, conexion, fila
from ..nucleo.seguridad import Usuario
from ..nucleo.topologia import DEPARTAMENTOS, depto_de_venta, nodo_de_depto


def registrar(u: Usuario, v: VentaNueva) -> dict:
    nodo = nodo_de_depto(v.departamento)
    # el empleado es el del usuario si vende en su sede; un administrador opera como empleado 1 de la sede
    empleado = u.id_empleado if u.departamento == v.departamento and u.id_empleado else DEPARTAMENTOS[v.departamento] * 1000 + 1
    items = json.dumps([i.model_dump() for i in v.items])
    with conexion(nodo) as c:
        id_venta = fila(c, "SELECT registrar_venta(%s, %s, %s, %s, %s::jsonb, %s) AS id",
                        (v.departamento, v.id_cliente, empleado, v.id_almacen, items, v.tipo_pago))["id"]
        credito = None
        if v.tipo_pago == "CREDITO":
            r = fila(c, "CALL validar_credito_2pc(%s, %s, NULL, NULL)", (id_venta, v.id_almacen))
            credito = {"resultado": r["p_estado"], "motivo": r["p_motivo"]}
        venta = _obtener(c, id_venta)
        if venta is None:  # registrar_venta acaba de insertarla en este mismo nodo
            raise LookupError(f"La venta {id_venta} no aparece tras registrarla")
    venta["nodo"] = nodo
    venta["validacion_credito"] = credito
    return venta


def _obtener(c: Conexion, id_venta: int) -> dict | None:
    venta = c.execute("""SELECT id_venta, fecha_hora, departamento_id, id_cliente, id_empleado, total_bs,
                                tipo_pago, estado FROM ventas WHERE id_venta = %s""", (id_venta,)).fetchone()
    if venta:
        venta["detalle"] = c.execute(
            """SELECT d.id_detalle, d.id_producto, p.nombre, d.cantidad, d.precio_aplicado, d.subtotal
                 FROM detalle_venta d JOIN productos_catalogo p USING (id_producto)
                WHERE d.id_venta = %s ORDER BY d.id_detalle""", (id_venta,)).fetchall()
    return venta


def obtener(id_venta: int) -> dict | None:
    depto = depto_de_venta(id_venta)
    if depto is None:
        return None
    with conexion(nodo_de_depto(depto)) as c:
        return _obtener(c, id_venta)


def listar(depto: str, estado: str | None, limite: int) -> dict:
    nodo = nodo_de_depto(depto)
    filtro = "WHERE departamento_id = %s"
    params: list[object] = [depto]
    if estado:
        filtro += " AND estado = %s"
        params.append(estado)
    with conexion(nodo) as c:
        filas = c.execute(f"""SELECT id_venta, fecha_hora, departamento_id, id_cliente, id_empleado, total_bs,
                                     tipo_pago, estado FROM ventas {filtro}
                               ORDER BY fecha_hora DESC, id_venta DESC LIMIT %s""", params + [limite]).fetchall()
        resumen = fila(c, f"""SELECT count(*) AS cantidad, coalesce(sum(total_bs), 0) AS total_bs
                                  FROM ventas {filtro}""", params)
    return {"departamento": depto, "nodo": nodo, "resumen": resumen, "ventas": filas}
