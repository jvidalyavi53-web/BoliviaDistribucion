"""Carga los datos generados en los 6 nodos, cada fila SOLO en el nodo dueno de su fragmento.

Orden:
  1. Catalogo en N1 (maestro) -> esperar a que la replicacion logica lo copie a N2..N6.
  2. Por nodo: clientes (FC1), almacenes, inventario, ventas, detalle (fragmentos locales).
  3. N1: clientes_financiero (FC2) y movimientos_credito.
  4. Ajuste de secuencias y ANALYZE.
Requiere nodos vacios (python scripts/bd.py limpiar && python scripts/bd.py arriba).
"""
from __future__ import annotations

import sys
import time

from comun import NODOS, NODO_DEPTO, Evidencia, conectar, valor
from generar_datos import SEMILLA, generar


def copiar(conn, tabla: str, columnas: list[str], filas) -> int:
    n = 0
    with conn.cursor() as cur:
        with cur.copy(f"COPY {tabla} ({', '.join(columnas)}) FROM STDIN") as cp:
            for fila in filas:
                cp.write_row(fila)
                n += 1
    return n


def main() -> int:
    ev = Evidencia("fase2", "01_carga_datos", "CARGA DE DATOS DE PRUEBA - BoliviaDistribucion")
    t0 = time.perf_counter()
    datos = generar()
    ev.p(f"Generacion determinista (semilla {SEMILLA}) en {time.perf_counter() - t0:.2f} s")
    for k, v in datos.items():
        ev.p(f"  {k:12s} {len(v):>8d} filas generadas")

    conns = {n: conectar(n, autocommit=False, timeout=5) for n in NODOS}
    try:
        # 0. precondicion: nodos vacios
        for n, c in conns.items():
            ocupado = valor(c, "SELECT (SELECT count(*) FROM ventas) + (SELECT count(*) FROM productos_catalogo)")
            c.rollback()
            if ocupado:
                ev.p(f"El nodo {n} ya tiene datos. Ejecute 'python scripts/bd.py limpiar' y 'arriba' antes de cargar.")
                return 1

        # 1. catalogo maestro en N1
        t = time.perf_counter()
        cant = copiar(conns[1], "productos_catalogo",
                      ["id_producto", "codigo_barras", "nombre", "descripcion", "precio_unitario", "categoria"],
                      datos["productos"])
        conns[1].commit()
        ev.p(f"[N1] productos_catalogo: {cant} filas (maestro) en {time.perf_counter() - t:.2f} s")

        t = time.perf_counter()
        pendientes = set(range(2, 7))
        while pendientes and time.perf_counter() - t < 120:
            for n in list(pendientes):
                if valor(conns[n], "SELECT count(*) FROM productos_catalogo") == cant:
                    pendientes.discard(n)
                conns[n].rollback()
            if pendientes:
                time.sleep(0.5)
        if pendientes:
            ev.p(f"La replicacion del catalogo no llego a los nodos {sorted(pendientes)} en 120 s")
            return 1
        ev.p(f"Replicacion logica del catalogo completa en N2..N6 en {time.perf_counter() - t:.2f} s")

        # 2. fragmentos por nodo
        for n, info in NODOS.items():
            deptos = set(info["deptos"])
            c = conns[n]
            t = time.perf_counter()
            r = {}
            r["clientes"] = copiar(c, "clientes_datos_generales",
                                   ["id_cliente", "nit_ci", "razon_social", "telefono", "direccion", "departamento_id"],
                                   (f for f in datos["clientes"] if f[5] in deptos))
            r["almacenes"] = copiar(c, "almacenes", ["id_almacen", "nombre_almacen", "departamento_id", "direccion"],
                                    (f for f in datos["almacenes"] if f[2] in deptos))
            mis_almacenes = {f[0] for f in datos["almacenes"] if f[2] in deptos}
            r["inventario"] = copiar(c, "inventario", ["id_almacen", "id_producto", "stock_actual", "stock_minimo"],
                                     (f for f in datos["inventario"] if f[0] in mis_almacenes))
            r["ventas"] = copiar(c, "ventas", ["id_venta", "fecha_hora", "departamento_id", "id_cliente",
                                               "id_empleado", "total_bs", "tipo_pago", "estado"],
                                 (f for f in datos["ventas"] if f[2] in deptos))
            r["detalle"] = copiar(c, "detalle_venta", ["id_detalle", "id_venta", "id_producto", "cantidad",
                                                       "precio_aplicado", "subtotal"],
                                  (f for f in datos["detalles"] if NODO_DEPTO[_depto_de_venta(f[1])] == n))
            if n == 1:
                r["financiero"] = copiar(c, "clientes_financiero", ["id_cliente", "limite_credito", "saldo_pendiente",
                                                                    "calificacion_riesgo", "estado_credito"],
                                         datos["financiero"])
                r["movimientos"] = copiar(c, "movimientos_credito", ["id_cliente", "fecha_hora", "tipo", "monto_bs",
                                                                     "id_venta", "departamento_id", "referencia"],
                                          datos["movimientos"])
            # 3. secuencias de ids locales al nivel del ultimo id cargado
            for d in sorted(deptos):
                c.execute("SELECT setval(%s::regclass, (SELECT max(id_venta) FROM ventas WHERE departamento_id = %s))",
                          (f"seq_venta_{d.lower()}", d))
                c.execute("SELECT setval(%s::regclass, (SELECT max(id_cliente) FROM clientes_datos_generales WHERE departamento_id = %s))",
                          (f"seq_cliente_{d.lower()}", d))
            c.commit()
            ev.p(f"[N{n}] {info['nombre']:11s} " + ", ".join(f"{k}={v}" for k, v in r.items())
                 + f"  ({time.perf_counter() - t:.2f} s)")

        # 4. estadisticas
        for n, c in conns.items():
            c.autocommit = True
            c.execute("ANALYZE")
        ev.p("ANALYZE ejecutado en los 6 nodos")
        ev.p(f"Tiempo total de carga: {time.perf_counter() - t0:.2f} s")
        ev.check(sum(1 for _ in datos["ventas"]) == 52000, "Se generaron y cargaron 52.000 ventas")
    finally:
        for c in conns.values():
            c.close()
    ev.guardar()
    return 0 if ev.ok else 1


def _depto_de_venta(id_venta: int) -> str:
    return _NUM_A_DEPTO[id_venta // 1000000]


_NUM_A_DEPTO = {1: "LP", 2: "SC", 3: "CB", 4: "TJ", 5: "CH", 6: "OR", 7: "PO", 8: "BE", 9: "PA"}

if __name__ == "__main__":
    sys.exit(main())
