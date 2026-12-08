"""Traspasos de inventario entre almacenes de distintos departamentos: 2PC explicito.
El coordinador es el nodo ORIGEN; la bitacora de eventos permite seguir el protocolo."""
from __future__ import annotations

from ..modelos.esquemas import TraspasoNuevo
from ..nucleo.bd import Conexion, NodoNoDisponible, conexion, en_paralelo, fila, nodos_caidos
from ..nucleo.topologia import NODOS, depto_de_almacen, nodo_de_depto

COLUMNAS = """id_traspaso, gid_base, nodo_coordinador, id_almacen_origen, id_almacen_destino, nodo_origen,
              nodo_destino, id_producto, cantidad, estado, motivo, creado_en, decidido_en, finalizado_en"""


def eventos_de(c: Conexion, id_traspaso: int) -> list[dict]:
    return c.execute("""SELECT id_evento, momento, fase, detalle FROM traspasos_eventos
                         WHERE id_traspaso = %s ORDER BY id_evento""", (id_traspaso,)).fetchall()


def crear(t: TraspasoNuevo) -> dict:
    depto = depto_de_almacen(t.almacen_origen)
    if depto is None:  # el controlador ya lo valida; se repite por seguridad
        raise ValueError(f"Almacen inexistente: {t.almacen_origen}")
    nodo = nodo_de_depto(depto)
    with conexion(nodo) as c:
        r = fila(c, "CALL traspaso_2pc(%s, %s, %s, %s, NULL, NULL)",
                 (t.almacen_origen, t.almacen_destino, t.id_producto, t.cantidad))
        tr = fila(c, f"SELECT {COLUMNAS} FROM traspasos WHERE id_traspaso = %s", (r["p_id_traspaso"],))
        tr["eventos"] = eventos_de(c, r["p_id_traspaso"])
    return tr


def obtener(nodo: int, id_traspaso: int) -> dict | None:
    with conexion(nodo) as c:
        tr = c.execute(f"SELECT {COLUMNAS} FROM traspasos WHERE id_traspaso = %s", (id_traspaso,)).fetchone()
        if tr:
            tr["eventos"] = eventos_de(c, id_traspaso)
    return tr


def listar(nodos: list[int], limite: int) -> dict:
    """Bitacora de cada coordinador, consultada en paralelo; un nodo caido se informa aparte."""
    caidos = nodos_caidos()

    def de_nodo(n: int) -> list[dict]:
        if n in caidos:
            raise NodoNoDisponible(n)
        with conexion(n) as c:
            return c.execute(f"SELECT {COLUMNAS} FROM traspasos ORDER BY id_traspaso DESC LIMIT %s",
                             (limite,)).fetchall()

    res = en_paralelo(de_nodo, nodos)
    traspasos, no_disponibles = [], []
    for n, r in res.items():
        if isinstance(r, Exception):
            no_disponibles.append({"nodo": n, "sede": NODOS[n]["sede"]})
        else:
            traspasos += r
    traspasos.sort(key=lambda x: x["creado_en"], reverse=True)
    return {"traspasos": traspasos[:limite], "nodos_no_disponibles": no_disponibles}
