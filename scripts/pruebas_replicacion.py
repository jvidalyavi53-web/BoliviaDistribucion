"""Replicacion total del catalogo (Fase 3): retardo de propagacion y convergencia tras una caida.

R1. Cambio de un precio en La Paz: tiempo hasta verse en cada nodo (10 repeticiones).
R2. Actualizacion masiva (200 precios): tiempo hasta que las 6 huellas coinciden.
R3. Con Beni detenido: el slot retiene WAL en La Paz; al volver, Beni converge solo.
Al final se restauran los precios originales (y se verifica la convergencia otra vez).
"""
from __future__ import annotations

import statistics
import threading
import time

from bd import caida, esperar_nodos, recuperar
from comun import NODOS, Evidencia, conectar, valor

PROD = 100


def medir_propagacion(nuevo) -> dict[int, float]:
    """Actualiza el precio en N1 y mide, en paralelo, cuando lo ve cada nodo."""
    conns = {n: conectar(n) for n in range(2, 7)}
    llegadas: dict[int, float] = {}
    listo = threading.Event()

    def vigilar(n):
        listo.wait()
        while time.perf_counter() - t0 < 30:
            if valor(conns[n], "SELECT precio_unitario FROM productos_catalogo WHERE id_producto = %s",
                                (PROD,)) == nuevo:
                llegadas[n] = (time.perf_counter() - t0) * 1000
                return
            time.sleep(0.002)

    hilos = [threading.Thread(target=vigilar, args=(n,)) for n in conns]
    for h in hilos:
        h.start()
    with conectar(1, "app_rw") as c1:
        t0 = time.perf_counter()
        c1.execute("UPDATE productos_catalogo SET precio_unitario = %s WHERE id_producto = %s", (nuevo, PROD))
        listo.set()
    for h in hilos:
        h.join()
    for c in conns.values():
        c.close()
    return llegadas


def huellas() -> dict[int, str]:
    r = {}
    for n in NODOS:
        try:
            with conectar(n, timeout=2) as c:
                r[n] = valor(c, "SELECT huella_catalogo()")
        except Exception:
            r[n] = None
    return r


def esperar_convergencia(timeout=90) -> float | None:
    t = time.perf_counter()
    while time.perf_counter() - t < timeout:
        h = huellas()
        if None not in h.values() and len(set(h.values())) == 1:
            return time.perf_counter() - t
        time.sleep(0.2)
    return None


def main() -> int:
    if not esperar_nodos(30):
        print("Los 6 nodos deben estar disponibles")
        return 1
    ev = Evidencia("fase3", "05_replicacion_catalogo", "REPLICACION DEL CATALOGO: RETARDO Y CONVERGENCIA (FASE 3)")
    with conectar(1) as c:
        originales = c.execute("SELECT id_producto, precio_unitario FROM productos_catalogo ORDER BY 1").fetchall()
    precio0 = dict(originales)[PROD]

    ev.p(f"\nR1. Cambio de precio del producto {PROD} en La Paz; retardo hasta verse en cada nodo (10 repeticiones)")
    medidas: dict[int, list[float]] = {n: [] for n in range(2, 7)}
    for i in range(10):
        lleg = medir_propagacion(precio0 + i + 1)
        for n, ms in lleg.items():
            medidas[n].append(ms)
        time.sleep(0.3)
    filas = [(f"N{n}", NODOS[n]["nombre"], len(v), f"{statistics.median(v):.1f}", f"{min(v):.1f}", f"{max(v):.1f}")
             for n, v in medidas.items()]
    ev.tabla(["Nodo", "Sede", "muestras", "mediana ms", "min ms", "max ms"], filas)
    ev.check(all(len(v) == 10 for v in medidas.values()), "Los 10 cambios llegaron a los 5 nodos replica")
    todas = [x for v in medidas.values() for x in v]
    ev.p(f"  Retardo global: mediana {statistics.median(todas):.1f} ms, maximo {max(todas):.1f} ms")

    ev.p("\nR2. Actualizacion masiva: +5% a los 200 precios en una sola transaccion en La Paz")
    with conectar(1, "app_rw") as c:
        t = time.perf_counter()
        c.execute("UPDATE productos_catalogo SET precio_unitario = round(precio_unitario * 1.05, 2)")
    seg = esperar_convergencia()
    ev.check(seg is not None, f"Las 6 huellas del catalogo coinciden {seg * 1000:.0f} ms despues del COMMIT" if seg else
             "Las huellas no convergieron")

    ev.p("\nR3. Beni (N6) detenido durante cambios del catalogo")
    caida(6, "stop")
    with conectar(1, "app_rw") as c:
        for i in range(1, 21):
            c.execute("UPDATE productos_catalogo SET precio_unitario = precio_unitario + 0.10 WHERE id_producto = %s", (i,))
    time.sleep(2)
    with conectar(1) as c:
        slot = c.execute("""SELECT slot_name, active, pg_size_pretty(pg_wal_lsn_diff(pg_current_wal_lsn(), confirmed_flush_lsn))
                            FROM pg_replication_slots WHERE slot_name = 'sub_catalogo_n6'""").fetchone()
    ev.p(f"  Slot en La Paz mientras Beni esta caido: {slot}")
    h = huellas()
    disponibles = {k: v for k, v in h.items() if v}
    ev.check(h[6] is None and len(set(disponibles.values())) == 1,
             "Con Beni caido, los otros 5 nodos ya tienen los 20 precios nuevos")
    ev.check(slot is not None and not slot[1], "El slot de Beni queda inactivo y retiene el WAL pendiente (no se pierde)")
    t = time.perf_counter()
    recuperar(6)
    esperar_nodos()
    seg = esperar_convergencia()
    ev.check(seg is not None, f"Beni converge sin intervencion manual {time.perf_counter() - t:.1f} s despues de reiniciarse")

    # restaurar precios originales
    with conectar(1, "app_rw") as c:
        with c.transaction():
            for idp, precio in originales:
                c.execute("UPDATE productos_catalogo SET precio_unitario = %s WHERE id_producto = %s", (precio, idp))
    seg = esperar_convergencia()
    ev.check(seg is not None, "Precios originales restaurados y replicados en los 6 nodos")
    ev.guardar()
    return 0 if ev.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
