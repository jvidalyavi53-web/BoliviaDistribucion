"""Clientes: fragmentacion VERTICAL.
  FC1 (identificacion y contacto) vive en el nodo del departamento del cliente.
  FC2 (limite, saldo, riesgo, estado del credito) vive SOLO en el Nodo 1 y solo lo lee
  el rol de gerencia; cada acceso queda registrado en bitacora_acceso_financiero."""
from __future__ import annotations

from typing import LiteralString

from ..nucleo.bd import Conexion, conexion, fila
from ..nucleo.seguridad import Usuario
from ..nucleo.topologia import depto_de_cliente, nodo_de_depto


def listar(depto: str, buscar: str | None, limite: int, desde: int) -> dict:
    filtros: list[LiteralString] = ["departamento_id = %s"]
    params: list[object] = [depto]
    if buscar:
        filtros.append("(razon_social ILIKE %s OR nit_ci = %s)")
        params += [f"%{buscar}%", buscar]
    where = " AND ".join(filtros)
    nodo = nodo_de_depto(depto)
    with conexion(nodo) as c:
        total = fila(c, f"SELECT count(*) AS n FROM clientes_datos_generales WHERE {where}", params)["n"]
        filas = c.execute(f"""SELECT id_cliente, nit_ci, razon_social, telefono, direccion, departamento_id
                                FROM clientes_datos_generales WHERE {where}
                               ORDER BY id_cliente LIMIT %s OFFSET %s""", params + [limite, desde]).fetchall()
    return {"departamento": depto, "nodo": nodo, "total": total, "clientes": filas}


def _bitacora(c: Conexion, u: Usuario, consulta: str) -> None:
    c.execute("INSERT INTO bitacora_acceso_financiero (usuario_app, consulta) VALUES (%s, %s)",
              (u.usuario, consulta))


def ficha_completa(u: Usuario, id_cliente: int) -> dict | None:
    """Reconstruye CLIENTES = FC1 (nodo del depto) JOIN FC2 (Nodo 1) en una sola consulta global."""
    depto = depto_de_cliente(id_cliente)
    if depto is None:
        return None
    with conexion(1) as c:
        _bitacora(c, u, f"ficha_completa id_cliente={id_cliente}")
        c.execute("SET ROLE rol_gerencia")
        # el predicado de departamento permite al optimizador tocar solo el nodo del cliente
        cliente = c.execute("SELECT * FROM clientes_completo WHERE id_cliente = %s AND departamento_id = %s",
                            (id_cliente, depto)).fetchone()
        if cliente:
            cliente["movimientos"] = c.execute(
                """SELECT fecha_hora, tipo, monto_bs, id_venta, departamento_id, referencia
                     FROM movimientos_credito WHERE id_cliente = %s ORDER BY fecha_hora DESC LIMIT 10""",
                (id_cliente,)).fetchall()
            cliente["nodos"] = {"datos_generales_FC1": nodo_de_depto(depto), "datos_financieros_FC2": 1}
        c.execute("RESET ROLE")
    return cliente


def credito_por_departamento(u: Usuario, depto: str, limite: int) -> dict:
    """JOIN distribuido: ventas a credito (nodo del depto) + FC1 (nodo del depto) + FC2 (Nodo 1)."""
    sql = """SELECT g.id_cliente, g.razon_social, f.calificacion_riesgo, f.estado_credito,
                    f.limite_credito, f.saldo_pendiente,
                    count(*) AS compras_credito, sum(v.total_bs) AS total_credito_bs
               FROM ventas_nacionales v
               JOIN clientes_nacionales g USING (id_cliente)
               JOIN clientes_financiero f USING (id_cliente)
              WHERE v.departamento_id = %s AND v.tipo_pago = 'CREDITO' AND g.departamento_id = %s
              GROUP BY 1, 2, 3, 4, 5, 6
              ORDER BY total_credito_bs DESC
              LIMIT %s"""
    with conexion(1) as c:
        _bitacora(c, u, f"credito_por_departamento {depto}")
        c.execute("SET ROLE rol_gerencia")
        filas = c.execute(sql, (depto, depto, limite)).fetchall()
        c.execute("RESET ROLE")
    return {"departamento": depto, "nodos_involucrados": sorted({1, nodo_de_depto(depto)}), "clientes": filas}
