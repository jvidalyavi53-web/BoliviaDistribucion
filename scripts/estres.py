"""Prueba de estres (Fase 3): sistema distribuido (6 nodos) vs. linea base centralizada (1 nodo).

La linea base es un contenedor PostgreSQL 16 identico (mismos parametros, mismo esquema local y la
misma funcion registrar_venta) con los 9 departamentos y los mismos datos generados con la semilla 2026.
Ambos se ejecutan en el MISMO equipo, de modo que la comparacion mide la arquitectura y no el hardware.
Solo se reportan cifras medidas. Un rechazo de negocio (stock insuficiente: la restriccion
ck_stock_no_negativo o el voto NO del origen en el 2PC) se cuenta aparte de los errores tecnicos.

  E1. Ventas concurrentes en Santa Cruz (el nodo de mayor escritura).
  E2. Ventas concurrentes en los 9 departamentos (cada venta va a la sede de su departamento).
  E3. Mezcla de ventas con traspasos entre almacenes (2PC en el distribuido; transaccion local en el central).
  E4. Reporte nacional consolidado concurrente.
"""
from __future__ import annotations

import os
import random
import statistics
import threading
import time

import psycopg

from bd import esperar_nodos
from comun import NODO_DEPTO, NUM_DEPTO, Evidencia, compose, conectar, env, valor
from generar_datos import CLIENTES_POR_DEPTO, VENTAS_POR_DEPTO, generar

DURACION = int(os.environ.get("ESTRES_SEG", "20"))
NODO_DE_NUM = {1: 1, 2: 2, 3: 3, 4: 4, 5: 4, 6: 5, 7: 5, 8: 6, 9: 6}


def conectar_central(usuario: str = "admin_nodo") -> psycopg.Connection:
    claves = {"admin_nodo": "PG_ADMIN_PASSWORD", "app_rw": "CLAVE_APP_RW"}
    return psycopg.connect(host=os.environ.get("BD_HOST", "localhost"), port=5440, dbname="central", user=usuario,
                           password=env()[claves[usuario]], autocommit=True, connect_timeout=3,
                           application_name="estres_central")


def copiar(conn, tabla, columnas, filas):
    with conn.cursor() as cur:
        with cur.copy(f"COPY {tabla} ({', '.join(columnas)}) FROM STDIN") as cp:
            for f in filas:
                cp.write_row(f)


def preparar_central(ev: Evidencia) -> None:
    compose("--profile", "linea-base", "up", "-d", "central")
    t = time.time()
    while time.time() - t < 180:
        try:
            with conectar_central() as c:
                c.execute("SELECT 1 FROM config_nodo")
            break
        except psycopg.Error:
            time.sleep(2)
    with conectar_central() as c:
        if valor(c, "SELECT count(*) FROM ventas") > 0:
            ev.p("Linea base centralizada ya cargada")
            return
        d = generar()
        t = time.perf_counter()
        with c.transaction():
            copiar(c, "productos_catalogo", ["id_producto", "codigo_barras", "nombre", "descripcion", "precio_unitario",
                                             "categoria"], d["productos"])
            copiar(c, "clientes_datos_generales", ["id_cliente", "nit_ci", "razon_social", "telefono", "direccion",
                                                   "departamento_id"], d["clientes"])
            copiar(c, "almacenes", ["id_almacen", "nombre_almacen", "departamento_id", "direccion"], d["almacenes"])
            copiar(c, "inventario", ["id_almacen", "id_producto", "stock_actual", "stock_minimo"], d["inventario"])
            copiar(c, "ventas", ["id_venta", "fecha_hora", "departamento_id", "id_cliente", "id_empleado", "total_bs",
                                 "tipo_pago", "estado"], d["ventas"])
            copiar(c, "detalle_venta", ["id_detalle", "id_venta", "id_producto", "cantidad", "precio_aplicado", "subtotal"],
                   d["detalles"])
            for dep in NUM_DEPTO:
                c.execute("SELECT setval(%s::regclass, (SELECT max(id_venta) FROM ventas WHERE departamento_id = %s))",
                          (f"seq_venta_{dep.lower()}", dep))
        c.execute("ANALYZE")
        ev.p(f"Linea base centralizada cargada con los mismos datos (semilla 2026) en {time.perf_counter() - t:.1f} s")


class Rechazo(Exception):
    """Resultado de negocio negativo (no es una falla del sistema)."""


class Medicion:
    def __init__(self):
        self.lat: list[float] = []
        self.errores: dict[str, int] = {}
        self.rechazos = 0
        self.lock = threading.Lock()

    def rechazo(self):
        with self.lock:
            self.rechazos += 1

    def ok(self, ms):
        with self.lock:
            self.lat.append(ms)

    def error(self, e):
        clave = str(e).splitlines()[0][:80] if str(e) else type(e).__name__
        with self.lock:
            self.errores[clave] = self.errores.get(clave, 0) + 1

    def resumen(self, seg):
        lat = sorted(self.lat)
        if not lat:
            return {"tx": 0, "tps": 0, "p50": 0, "p95": 0, "p99": 0, "rechazos": self.rechazos,
                    "errores": sum(self.errores.values())}
        pct = lambda p: lat[min(len(lat) - 1, int(len(lat) * p))]
        return {"tx": len(lat), "tps": len(lat) / seg, "p50": pct(0.50), "p95": pct(0.95), "p99": pct(0.99),
                "rechazos": self.rechazos, "errores": sum(self.errores.values())}


def correr(hilos: list, duracion: int) -> float:
    fin = time.perf_counter() + duracion
    for h in hilos:
        h.fin = fin
        h.start()
    t = time.perf_counter()
    for h in hilos:
        h.join()
    return time.perf_counter() - t


class Hilo(threading.Thread):
    def __init__(self, trabajo, med: Medicion, semilla: int):
        super().__init__(daemon=True)
        self.trabajo, self.med, self.rnd, self.conns, self.fin = trabajo, med, random.Random(semilla), {}, 0.0

    def conn(self, clave, fabrica):
        if clave not in self.conns:
            self.conns[clave] = fabrica()
        return self.conns[clave]

    def run(self):
        while time.perf_counter() < self.fin:
            t = time.perf_counter()
            try:
                self.trabajo(self)
                self.med.ok((time.perf_counter() - t) * 1000)
            except (Rechazo, psycopg.errors.CheckViolation):
                self.med.rechazo()
            except psycopg.Error as e:
                self.med.error(e)
                for c in self.conns.values():
                    try:
                        c.close()
                    except Exception:
                        pass
                self.conns = {}
        for c in self.conns.values():
            c.close()


def items(rnd) -> str:
    prods = rnd.sample(range(1, 201), rnd.randint(1, 3))
    return "[" + ", ".join(f'{{"id_producto": {p}, "cantidad": 1}}' for p in prods) + "]"


def venta_en(dep: str, central: bool):
    def trabajo(h: Hilo):
        n = NUM_DEPTO[dep]
        c = h.conn("central" if central else NODO_DEPTO[dep],
                   (lambda: conectar_central("app_rw")) if central else (lambda: conectar(NODO_DEPTO[dep], "app_rw")))
        c.execute("SELECT registrar_venta(%s, %s, %s, %s, %s::jsonb)",
                  (dep, n * 100000 + h.rnd.randint(1, CLIENTES_POR_DEPTO[dep]), n * 1000 + h.rnd.randint(1, 15),
                   n * 10 + h.rnd.randint(1, 2), items(h.rnd)))
    return trabajo


PARES_TRASPASO = [(21, 81), (81, 21), (31, 11), (11, 31), (41, 61), (61, 41)]


def traspaso_en(central: bool):
    def trabajo(h: Hilo):
        o, d = h.rnd.choice(PARES_TRASPASO)
        p = h.rnd.randint(1, 200)
        if central:
            c = h.conn("central", lambda: conectar_central("app_rw"))
            with c.transaction():
                for alm, delta in sorted([(o, -1), (d, 1)]):
                    c.execute("UPDATE inventario SET stock_actual = stock_actual + %s WHERE id_almacen = %s AND id_producto = %s",
                              (delta, alm, p))
        else:
            n = NODO_DE_NUM[o // 10]
            c = h.conn(n, lambda: conectar(n, "app_rw"))
            r = c.execute("CALL traspaso_2pc(%s, %s, %s, 1, NULL, NULL)", (o, d, p)).fetchone()
            if r[1] != "COMPLETADO":
                motivo = valor(c, "SELECT motivo FROM traspasos WHERE id_traspaso = %s", (r[0],)) or ""
                if "ck_stock_no_negativo" in motivo:
                    raise Rechazo(motivo)
                raise psycopg.Error(f"traspaso {r[1]}: {motivo[:60]}")
    return trabajo


def reporte(central: bool):
    def trabajo(h: Hilo):
        c = h.conn("c", (lambda: conectar_central("app_rw")) if central else (lambda: conectar(1, "app_rw")))
        c.execute("SELECT * FROM reporte_ventas_departamento").fetchall()
    return trabajo


def escenario(nombre: str, fabrica, central: bool) -> tuple[dict, dict]:
    """fabrica(central) -> lista de (trabajo, etiqueta)."""
    meds: dict[str, Medicion] = {}
    hilos = []
    for i, (trabajo, etiqueta) in enumerate(fabrica(central)):
        meds.setdefault(etiqueta, Medicion())
        hilos.append(Hilo(trabajo, meds[etiqueta], 1000 + i))
    seg = correr(hilos, DURACION)
    return {k: m.resumen(seg) for k, m in meds.items()}, {k: m.errores for k, m in meds.items()}


def e1(central):
    return [(venta_en("SC", central), "venta") for _ in range(16)]


def e2(central):
    deptos = list(VENTAS_POR_DEPTO)
    return [(venta_en(deptos[i % 9], central), "venta") for i in range(18)]


def e3(central):
    deptos = list(VENTAS_POR_DEPTO)
    return [(venta_en(deptos[i % 9], central), "venta") for i in range(14)] + \
           [(traspaso_en(central), "traspaso") for _ in range(4)]


def e4(central):
    return [(reporte(central), "reporte") for _ in range(4)]


def main() -> int:
    if not esperar_nodos(30):
        print("Los 6 nodos deben estar disponibles")
        return 1
    ev = Evidencia("fase3", "06_estres", "PRUEBA DE ESTRES: DISTRIBUIDO (6 NODOS) VS. CENTRALIZADO (1 NODO)")
    ev.p(f"Duracion de cada corrida: {DURACION} s. Equipo: un solo host Docker (los 7 contenedores comparten CPU y disco).")
    preparar_central(ev)
    escenarios = [
        ("E1. Ventas concurrentes en Santa Cruz (16 clientes)", e1),
        ("E2. Ventas concurrentes en los 9 departamentos (18 clientes, 2 por depto)", e2),
        ("E3. Ventas (14 clientes) + traspasos entre almacenes (4 clientes)", e3),
        ("E4. Reporte nacional consolidado (4 clientes)", e4),
    ]
    filas = []
    for nombre, fab in escenarios:
        ev.p(f"\n{nombre}")
        for central in (False, True):
            etiqueta = "Centralizado" if central else "Distribuido"
            res, errs = escenario(nombre, fab, central)
            for tipo, r in res.items():
                ev.p(f"  {etiqueta:12s} {tipo:9s}: {r['tx']} tx, {r['tps']:.1f} tx/s, p50 {r['p50']:.1f} ms, "
                     f"p95 {r['p95']:.1f} ms, p99 {r['p99']:.1f} ms, rechazos por stock {r['rechazos']}, "
                     f"errores {r['errores']}")
                filas.append((nombre.split(".")[0], etiqueta, tipo, r["tx"], f"{r['tps']:.1f}", f"{r['p50']:.1f}",
                              f"{r['p95']:.1f}", r["rechazos"], r["errores"]))
                for e, k in errs[tipo].items():
                    ev.p(f"      error x{k}: {e}")
    ev.p("\nResumen")
    ev.tabla(["Escenario", "Arquitectura", "Operacion", "tx", "tx/s", "p50 ms", "p95 ms", "rechazos stock", "errores"],
             filas)
    ev.check(all(f[3] > 0 for f in filas), "Todas las corridas completaron transacciones")
    ev.check(all(f[8] == 0 for f in filas), "Ninguna corrida tuvo errores tecnicos (solo rechazos de negocio)")
    ev.p("\nLectura: en un solo equipo ambos sistemas compiten por la misma CPU y el mismo disco; el beneficio")
    ev.p("de la distribucion en produccion (sedes en ciudades distintas) es la latencia local y la autonomia,")
    ev.p("que esta prueba no puede reproducir. Las cifras anteriores son las medidas, sin extrapolar.")
    compose("--profile", "linea-base", "stop", "central")
    ev.guardar()
    return 0 if ev.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
