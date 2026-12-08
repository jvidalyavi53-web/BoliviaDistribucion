"""Pruebas de transparencia y consultas globales (Fase 3).

Todas las consultas se escriben SIN mencionar nodos, servidores ni tablas remotas:
el usuario de la aplicacion (app_rw) consulta las relaciones globales como si
la base fuera centralizada. Se ejecutan desde La Paz (N1) y se repiten desde Beni (N6).
"""
from __future__ import annotations

import statistics
import time

import psycopg

from comun import Evidencia, conectar, valor

REPETICIONES = 7


def medir(conn, sql: str, params=None) -> tuple[list, float, float]:
    """Ejecuta la consulta REPETICIONES veces; devuelve filas, mediana y minimo en ms."""
    tiempos, filas = [], []
    for _ in range(REPETICIONES):
        t = time.perf_counter()
        filas = conn.execute(sql, params).fetchall()
        tiempos.append((time.perf_counter() - t) * 1000)
    return filas, statistics.median(tiempos), min(tiempos)


def bloque(ev: Evidencia, titulo: str, sql: str) -> None:
    ev.p(f"\n{titulo}")
    for linea in sql.strip().splitlines():
        ev.p(f"    {linea}")


def main() -> int:
    ev = Evidencia("fase3", "01_transparencia", "PRUEBAS DE TRANSPARENCIA Y CONSULTAS GLOBALES (FASE 3)")
    ev.p("Usuario de base de datos: app_rw (el mismo que usa la API). Nodo de consulta: La Paz (N1).")
    c1 = conectar(1, "app_rw")
    c6 = conectar(6, "app_rw")
    try:
        # ---------- T1 ----------
        sql = "SELECT * FROM ventas_nacionales"
        bloque(ev, "T1. Seleccion global sin mencionar nodos", sql)
        filas, med, _ = medir(c1, sql)
        deptos = sorted({f[2] for f in filas})
        ev.p(f"  Filas devueltas: {len(filas)} de los departamentos {', '.join(deptos)} (mediana {med:.0f} ms)")
        ev.check(len(filas) == 52000 and len(deptos) == 9, "La consulta devuelve las 52.000 ventas de los 9 departamentos")
        sql = "SELECT id_venta, fecha_hora, departamento_id, total_bs FROM ventas_nacionales ORDER BY fecha_hora DESC LIMIT 6"
        bloque(ev, "  Muestra (ultimas ventas del pais):", sql)
        ev.tabla(["id_venta", "fecha_hora", "depto", "total_bs"], c1.execute(sql).fetchall())

        # ---------- T2 ----------
        sql = """SELECT g.id_cliente, g.razon_social, f.calificacion_riesgo, f.limite_credito,
       count(*) AS compras_credito, sum(v.total_bs) AS total_credito_bs
FROM ventas_nacionales v
JOIN clientes_nacionales g USING (id_cliente)
JOIN clientes_financiero f USING (id_cliente)
WHERE v.departamento_id = 'TJ' AND v.tipo_pago = 'CREDITO'
  AND g.departamento_id = 'TJ'
GROUP BY 1, 2, 3, 4
ORDER BY total_credito_bs DESC
LIMIT 8"""
        bloque(ev, "T2. JOIN distribuido: ventas de Tarija (N4) con datos financieros de La Paz (N1)", sql)
        try:
            c1.execute(sql).fetchall()
            negado = False
        except psycopg.errors.InsufficientPrivilege as e:
            negado = True
            ev.p(f"  Sin asumir el rol de gerencia: {str(e).splitlines()[0]}")
        ev.check(negado, "Seguridad: app_rw no lee CLIENTES_FINANCIERO sin asumir rol_gerencia")
        c1.execute("SET ROLE rol_gerencia")
        filas, med, _ = medir(c1, sql)
        ev.tabla(["id_cliente", "razon_social", "riesgo", "limite", "compras", "total_bs"], filas)
        ev.p(f"  Mediana de {REPETICIONES} ejecuciones: {med:.0f} ms")
        ev.check(len(filas) == 8 and all(400001 <= f[0] < 500000 for f in filas),
                 "Se combinan fragmentos de 2 nodos (FC1 y FV de Tarija en N4, FC2 en N1) en una sola consulta")
        plan = "\n".join(r[0] for r in c1.execute("EXPLAIN (COSTS OFF) " + sql).fetchall())
        ev.p("  Plan:")
        for x in plan.splitlines():
            ev.p("    " + x)
        ev.check("ventas_n4" in plan and "clientes_n4" in plan and not any(f"_n{k}" in plan for k in (2, 3, 5, 6)),
                 "Con el predicado de departamento el optimizador solo toca Tarija (N4) y el FC2 local de La Paz")

        # ---------- T3 ----------
        sql = "SELECT * FROM clientes_completo WHERE departamento_id IN ('BE', 'PA') ORDER BY id_cliente LIMIT 5"
        bloque(ev, "T3. Reconstruccion de la fragmentacion vertical (FC1 de Beni/Pando en N6 + FC2 en N1)", sql)
        cur = c1.execute(sql)
        cols = [d.name for d in cur.description or []]
        filas = cur.fetchall()
        ev.tabla(cols, filas)
        total = valor(c1, "SELECT count(*) FROM clientes_completo")
        ev.check(total == 10400, f"clientes_completo reconstruye {total} clientes (10.400 esperados)")
        c1.execute("RESET ROLE")

        # ---------- T4 ----------
        sql = "SELECT * FROM reporte_ventas_departamento"
        bloque(ev, "T4. Reporte consolidado por departamento (6 nodos, una sola consulta)", sql)
        cur = c1.execute(sql)
        cols = [d.name for d in cur.description or []]
        filas = cur.fetchall()
        ev.tabla(cols, filas)
        ev.check(sum(f[3] for f in filas) == 52000 and len(filas) == 9, "El reporte suma 52.000 ventas en 9 departamentos")
        rep6 = c6.execute(sql).fetchall()
        ev.check(rep6 == filas, "El mismo reporte pedido desde Beni (N6) es identico al de La Paz")

        sql = """SELECT id_producto, nombre, stock_total, almacenes_bajo_minimo
FROM stock_nacional_producto ORDER BY stock_total DESC LIMIT 5"""
        bloque(ev, "T5. Stock nacional por producto (inventario de los 18 almacenes)", sql)
        ev.tabla(["id_producto", "nombre", "stock_total", "bajo_minimo"], c1.execute(sql).fetchall())

        # ---------- T6 tiempos ----------
        ev.p(f"\nT6. Comparacion de tiempos: consulta local vs. consulta nacional (mediana de {REPETICIONES} ejecuciones en N1)")
        casos = [
            ("Local (solo fragmento de La Paz)", "SELECT count(*), sum(total_bs) FROM ventas"),
            ("Un departamento remoto (Tarija, N4)", "SELECT count(*), sum(total_bs) FROM ventas_nacionales WHERE departamento_id = 'TJ'"),
            ("Nacional (6 nodos)", "SELECT count(*), sum(total_bs) FROM ventas_nacionales"),
            ("Nacional agrupada por departamento", "SELECT departamento_id, count(*), sum(total_bs) FROM ventas_nacionales GROUP BY 1"),
            ("Detalle nacional (110.659 filas)", "SELECT count(*), sum(subtotal) FROM detalle_venta_nacional"),
        ]
        filas_t = []
        for nombre, sql in casos:
            r, med, mn = medir(c1, sql)
            filas_t.append((nombre, f"{med:.1f}", f"{mn:.1f}", r[0][0] if len(r) == 1 else f"{len(r)} grupos"))
        ev.tabla(["Consulta", "mediana ms", "minimo ms", "resultado"], filas_t)
        ev.p("  Nota: los 6 contenedores corren en el mismo equipo; la latencia de una WAN real se sumaria a cada")
        ev.p("  acceso remoto, por eso el diseno ubica cada dato en el nodo que mas lo usa (consultas locales).")

        sql = "SELECT count(*), sum(total_bs) FROM ventas_nacionales"
        plan = c1.execute("EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF, SUMMARY OFF) " + sql).fetchall()
        bloque(ev, "T7. Plan de la consulta nacional (exploracion asincrona en paralelo de los 5 nodos remotos)", sql)
        for (linea,) in plan:
            ev.p(f"    {linea}")
        texto = "\n".join(x[0] for x in plan)
        ev.check(texto.count("Async Foreign Scan") == 5,
                 "postgres_fdw consulta los 5 fragmentos remotos de forma asincrona (async_capable)")
    finally:
        c1.close()
        c6.close()
    ev.guardar()
    return 0 if ev.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
