"""Puerta de calidad de la Fase 2: fragmentacion correcta, completa y disjunta.

Comprueba contra el motor real (6 nodos):
  - conteos por nodo y por departamento,
  - completitud y reconstruccion (union de fragmentos = 52.000 ventas),
  - disyuncion (ninguna venta en dos nodos ni fuera de su nodo),
  - integridad (sin huerfanos, total = suma de subtotales, FC1 <-> FC2 1:1),
  - replica total del catalogo identica en los 6 nodos,
  - CHECK de fragmento rechaza filas ajenas; la replica del catalogo es de solo lectura,
  - poda de particiones: una consulta por departamento solo toca el nodo dueno.
"""
from __future__ import annotations

import sys

import psycopg

from comun import NODOS, NUM_DEPTO, Evidencia, conectar, fila, valor
from generar_datos import CLIENTES_POR_DEPTO, VENTAS_POR_DEPTO


def uno(conn, sql, params=None):
    return valor(conn, sql, params)


def intentar(conn, sql) -> tuple[bool, str]:
    """Ejecuta una sentencia que DEBE fallar. Devuelve (fallo, mensaje)."""
    try:
        conn.execute(sql)
        return False, "la sentencia se ejecuto sin error"
    except psycopg.Error as e:
        return True, f"{type(e).__name__}: {str(e).splitlines()[0]}"


def main() -> int:
    ev = Evidencia("fase2", "02_verificacion_fragmentacion", "VERIFICACION DE FRAGMENTACION Y REPLICACION (FASE 2)")
    c = {n: conectar(n) for n in NODOS}
    try:
        # ---------- 1. conteos por nodo ----------
        ev.p("\n1. Conteo de filas por nodo (fragmentos locales)")
        filas, tot = [], [0] * 7
        for n, info in NODOS.items():
            r = fila(c[n], """SELECT (SELECT count(*) FROM ventas), (SELECT count(*) FROM detalle_venta),
                                       (SELECT count(*) FROM clientes_datos_generales), (SELECT count(*) FROM almacenes),
                                       (SELECT count(*) FROM inventario), (SELECT count(*) FROM productos_catalogo),
                                       (SELECT count(*) FROM pg_tables WHERE tablename = 'clientes_financiero')""")
            filas.append((f"N{n}", info["nombre"], "+".join(info["deptos"]), *r[:6], "si" if r[6] else "no"))
            tot = [a + b for a, b in zip(tot, r)]
        filas.append(("", "TOTAL", "", *tot[:6], ""))
        ev.tabla(["Nodo", "Sede", "Deptos", "ventas", "detalle", "clientes FC1", "almacenes", "inventario",
                  "catalogo", "FC2 local"], filas)
        ev.check(tot[0] == 52000, f"Suma de fragmentos de VENTAS = {tot[0]} (esperado 52000)")
        ev.check(tot[2] == sum(CLIENTES_POR_DEPTO.values()), f"Suma de fragmentos de CLIENTES = {tot[2]}")
        ev.check(tot[3] == 18, f"Suma de fragmentos de ALMACENES = {tot[3]} (2 por departamento)")
        ev.check(all(f[8] == 200 for f in filas[:-1]), "Catalogo replicado completo (200 productos) en los 6 nodos")
        ev.check([f[9] for f in filas[:-1]] == ["si", "no", "no", "no", "no", "no"],
                 "CLIENTES_FINANCIERO (FC2) existe solo en el Nodo 1")

        # ---------- 2. ventas por departamento ----------
        ev.p("\n2. Ventas por departamento (consultadas en el nodo dueno)")
        filas = []
        for n, info in NODOS.items():
            for d, cant, total in c[n].execute("""SELECT departamento_id, count(*), sum(total_bs) FROM ventas
                                                  GROUP BY 1 ORDER BY 1""").fetchall():
                filas.append((d, f"N{n}", cant, VENTAS_POR_DEPTO[d], total))
        filas.sort(key=lambda f: NUM_DEPTO[f[0]])
        ev.tabla(["Depto", "Nodo", "ventas", "esperado", "total_bs"], filas)
        ev.check(all(f[2] == f[3] for f in filas) and len(filas) == 9, "Cada departamento tiene exactamente las ventas previstas")

        # ---------- 3. disyuncion ----------
        ev.p("\n3. Disyuncion: ninguna fila fuera de su fragmento")
        fuera = {n: uno(c[n], "SELECT count(*) FROM ventas WHERE departamento_id <> ALL (deptos_locales())") for n in NODOS}
        ev.check(sum(fuera.values()) == 0, f"Ventas fuera del predicado de su nodo: {fuera}")
        rango = {n: uno(c[n], """SELECT count(*) FROM ventas
                                 WHERE id_venta / 1000000 <> numero_departamento(departamento_id)""") for n in NODOS}
        ev.check(sum(rango.values()) == 0, "Todos los id_venta respetan la convencion n_depto * 1.000.000 + correlativo")
        r = fila(c[1], "SELECT count(*), count(DISTINCT id_venta) FROM ventas_nacionales")
        ev.check(r[0] == r[1] == 52000, f"Reconstruccion desde N1: {r[0]} filas, {r[1]} id_venta distintos (union disjunta)")

        # ---------- 4. reconstruccion desde cualquier nodo ----------
        ev.p("\n4. Transparencia de fragmentacion: la relacion global reconstruida desde cada nodo")
        filas = []
        for n in NODOS:
            r = fila(c[n], """SELECT count(*), sum(total_bs), (SELECT count(*) FROM detalle_venta_nacional),
                                       (SELECT count(*) FROM clientes_nacionales), (SELECT count(*) FROM inventario_nacional)
                                FROM ventas_nacionales""")
            filas.append((f"N{n}", *r))
        ev.tabla(["Consulta en", "ventas_nacionales", "suma total_bs", "detalle", "clientes", "inventario"], filas)
        ev.check(len({f[1:] for f in filas}) == 1 and filas[0][1] == 52000,
                 "Los 6 nodos obtienen exactamente el mismo resultado global (52.000 ventas)")

        # ---------- 5. integridad ----------
        ev.p("\n5. Integridad referencial y de calculo")
        huerf = sum(uno(c[n], "SELECT count(*) FROM detalle_venta d LEFT JOIN ventas v USING (id_venta) WHERE v.id_venta IS NULL") for n in NODOS)
        ev.check(huerf == 0, f"Detalles huerfanos (sin venta local): {huerf}")
        sin_det = sum(uno(c[n], "SELECT count(*) FROM ventas v WHERE NOT EXISTS (SELECT 1 FROM detalle_venta d WHERE d.id_venta = v.id_venta)") for n in NODOS)
        ev.check(sin_det == 0, f"Ventas sin detalle: {sin_det}")
        descuadre = sum(uno(c[n], """SELECT count(*) FROM ventas v JOIN (SELECT id_venta, sum(subtotal) s FROM detalle_venta GROUP BY 1) d
                                     USING (id_venta) WHERE v.total_bs <> d.s""") for n in NODOS)
        ev.check(descuadre == 0, f"Ventas cuyo total_bs difiere de la suma de subtotales: {descuadre}")
        inv_sin = sum(uno(c[n], "SELECT count(*) FROM inventario i LEFT JOIN almacenes a USING (id_almacen) WHERE a.id_almacen IS NULL") for n in NODOS)
        ev.check(inv_sin == 0, f"Inventario sin almacen local: {inv_sin}")
        cli_sin = sum(uno(c[n], "SELECT count(*) FROM ventas v LEFT JOIN clientes_datos_generales k USING (id_cliente) WHERE k.id_cliente IS NULL") for n in NODOS)
        ev.check(cli_sin == 0, f"Ventas con cliente inexistente en su nodo: {cli_sin}")
        det_ajeno = sum(uno(c[n], "SELECT count(*) FROM detalle_venta WHERE id_detalle / 10 <> id_venta") for n in NODOS)
        ev.check(det_ajeno == 0, "Todos los id_detalle respetan id_venta * 10 + linea (fragmentacion derivada)")
        sin_fin = uno(c[1], """SELECT count(*) FROM clientes_nacionales g
                               WHERE NOT EXISTS (SELECT 1 FROM clientes_financiero f WHERE f.id_cliente = g.id_cliente)""")
        sin_gen = uno(c[1], """SELECT count(*) FROM clientes_financiero f
                               WHERE NOT EXISTS (SELECT 1 FROM clientes_nacionales g WHERE g.id_cliente = f.id_cliente)""")
        ev.check(sin_fin == 0 and sin_gen == 0,
                 f"Fragmentacion vertical FC1/FC2 sin perdida: {sin_fin} sin FC2, {sin_gen} sin FC1 (reconstruccion por id_cliente)")
        ev.check(uno(c[1], "SELECT count(*) FROM clientes_completo") == 10400,
                 "Vista clientes_completo (FC1 distribuido JOIN FC2 local) reconstruye los 10.400 clientes")
        exceso = uno(c[1], "SELECT count(*) FROM clientes_financiero WHERE saldo_pendiente > limite_credito")
        ev.check(exceso == 0, "Ningun cliente supera su limite de credito")

        # ---------- 6. replica total del catalogo ----------
        ev.p("\n6. Replicacion total del catalogo (publicacion en N1, suscripciones en N2..N6)")
        huellas = {n: uno(c[n], "SELECT huella_catalogo()") for n in NODOS}
        for n, h in huellas.items():
            ev.p(f"  N{n} huella md5 del catalogo: {h}")
        ev.check(len(set(huellas.values())) == 1, "Las 6 copias del catalogo son identicas")
        subs = {n: c[n].execute("SELECT subname, subenabled FROM pg_subscription").fetchall() for n in range(2, 7)}
        ev.check(all(len(s) == 1 and s[0][1] for s in subs.values()), f"Suscripciones activas: {subs}")
        slots = c[1].execute("SELECT slot_name, active FROM pg_replication_slots ORDER BY 1").fetchall()
        ev.check(len(slots) == 5 and all(a for _, a in slots), f"Slots de replicacion en N1 activos: {slots}")

        # ---------- 7. restricciones de fragmento ----------
        ev.p("\n7. Las restricciones rechazan filas ajenas al fragmento")
        casos = [
            (2, "INSERT INTO ventas VALUES (8999999, now(), 'BE', 800001, 8001, 10, 'CONTADO', 'REGISTRADA')",
             "N2 (Santa Cruz) rechaza una venta de Beni"),
            (1, "INSERT INTO ventas VALUES (2999999, now(), 'SC', 100001, 1001, 10, 'CONTADO', 'REGISTRADA')",
             "N1 rechaza una venta de Santa Cruz"),
            (4, "INSERT INTO clientes_datos_generales VALUES (199999, 'X-PRUEBA', 'Cliente ajeno', NULL, NULL, 'LP')",
             "N4 rechaza un cliente de La Paz"),
            (1, "INSERT INTO ventas VALUES (2000999, now(), 'LP', 100001, 1001, 10, 'CONTADO', 'REGISTRADA')",
             "N1 rechaza un id_venta fuera del rango de LP"),
            (6, "INSERT INTO almacenes VALUES (13, 'Almacen ajeno', 'BE', NULL)",
             "N6 rechaza un almacen con id fuera de la convencion"),
            (2, "UPDATE productos_catalogo SET precio_unitario = 1 WHERE id_producto = 1",
             "N2 rechaza escribir en su replica del catalogo (solo lectura)"),
            (1, "INSERT INTO ventas_nacionales VALUES (2999998, now(), 'SC', 200001, 2001, 10, 'CONTADO', 'REGISTRADA')",
             "Escritura global enrutada a otro nodo se rechaza (cada sede escribe solo lo suyo)"),
        ]
        for n, sql, desc in casos:
            fallo, msg = intentar(c[n], sql)
            ev.check(fallo, f"{desc} -> {msg}")

        # ---------- 8. poda de particiones ----------
        ev.p("\n8. Poda de particiones: una consulta por departamento solo toca el nodo dueno")
        planes = [
            (1, "SELECT count(*), sum(total_bs) FROM ventas_nacionales WHERE departamento_id = 'TJ'", ["ventas_n4"],
             ["ventas_n2", "ventas_n3", "ventas_n5", "ventas_n6", "Seq Scan on ventas "]),
            (1, "SELECT count(*) FROM detalle_venta_nacional WHERE id_venta BETWEEN 8000001 AND 8002500", ["detalle_venta_n6"],
             ["detalle_venta_n2", "detalle_venta_n3", "detalle_venta_n4", "detalle_venta_n5"]),
            (4, "SELECT departamento_id, count(*) FROM ventas_nacionales WHERE departamento_id IN ('TJ', 'CH') GROUP BY 1",
             [], ["Foreign Scan"]),
        ]
        for n, sql, deben, no_deben in planes:
            plan = "\n".join(r[0] for r in c[n].execute("EXPLAIN (VERBOSE, COSTS OFF) " + sql).fetchall())
            ev.p(f"\n  Consulta en N{n}: {sql}")
            for linea in plan.splitlines():
                ev.p("    " + linea)
            ok = all(x in plan for x in deben) and not any(x in plan for x in no_deben)
            ev.check(ok, "El plan solo accede al fragmento necesario" if deben else "El plan es 100% local (sin Foreign Scan)")
    finally:
        for x in c.values():
            x.close()
    ev.guardar()
    return 0 if ev.ok else 1


if __name__ == "__main__":
    sys.exit(main())
