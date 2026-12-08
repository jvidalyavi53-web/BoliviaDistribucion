"""Pruebas de autonomia local y tolerancia a fallos de red (Fase 3).

Escenarios:
  A1. Caida de Beni (N6) por detencion del contenedor (docker stop).
  A2. Aislamiento de Oruro (N5) de la red WAN (docker network disconnect): el nodo sigue vivo
      y vende localmente, pero nadie lo alcanza.
  A3. Congelamiento de Beni (docker pause): el nodo no responde (caso "colgado", el mas dificil).
En cada uno: el detector de fallos marca el nodo caido (se mide cuanto tarda); los demas nodos
siguen vendiendo y consultando; la consulta nacional estricta falla dentro del limite de tiempo de
la sesion; la consulta tolerante devuelve un resultado parcial explicito sin esperar al nodo caido;
al volver el nodo se pone al dia (catalogo) sin reconciliacion de ventas (fragmentos disjuntos).
"""
from __future__ import annotations

import json
import time

import psycopg

from bd import caida, esperar_nodos, recuperar
from comun import NODOS, NUM_DEPTO, Evidencia, conectar, docker, env, fila, valor

PRODUCTO_PRECIO = 50
# Limite que la API aplica a una consulta nacional estricta (statement_timeout de la sesion)
LIMITE_ESTRICTA_MS = 8000


def esperar_detector(n: int, disponible: bool, limite: float = 30.0) -> float | None:
    """Segundos hasta que el detector publica el estado esperado del nodo n en un nodo observador."""
    observador = 1 if n != 1 else 2
    t = time.perf_counter()
    while time.perf_counter() - t < limite:
        try:
            with conectar(observador, "app_rw", timeout=3) as c:
                if valor(c, "SELECT nodo_disponible(%s::int)", (n,)) == disponible:
                    return time.perf_counter() - t
        except psycopg.Error:
            pass
        time.sleep(0.2)
    return None


def vender(n: int, depto: str, alm: int, cliente: int) -> tuple[bool, float, str]:
    t = time.perf_counter()
    try:
        with conectar(n, "app_rw", timeout=3) as c:
            idv = valor(c, "SELECT registrar_venta(%s, %s, %s, %s, %s::jsonb)",
                            (depto, cliente, NUM_DEPTO[depto] * 1000 + 1, alm,
                             '[{"id_producto": 20, "cantidad": 1}]'))
        return True, (time.perf_counter() - t) * 1000, str(idv)
    except psycopg.Error as e:
        return False, (time.perf_counter() - t) * 1000, str(e).splitlines()[0]


# departamento principal, almacen y cliente de prueba por nodo
SEDE = {1: ("LP", 11, 100001), 2: ("SC", 21, 200001), 3: ("CB", 31, 300001),
        4: ("TJ", 41, 400001), 5: ("OR", 61, 600001), 6: ("BE", 81, 800001)}


def escenario(ev: Evidencia, n_caido: int, modo: str, titulo: str) -> None:
    ev.p(f"\n{titulo}")
    total_antes = valor(conectar(1), "SELECT count(*) FROM ventas_nacionales")
    precio0 = valor(conectar(1), "SELECT precio_unitario FROM productos_catalogo WHERE id_producto = %s",
                                  (PRODUCTO_PRECIO,))
    t = time.perf_counter()
    caida(n_caido, modo)
    ev.p(f"  Nodo {n_caido} ({NODOS[n_caido]['nombre']}) fuera de servicio con modo '{modo}' ({time.perf_counter() - t:.1f} s)")

    # 0. el detector de fallos (latidos cada 2 s, sondeo con limite de 3 s) marca el nodo caido
    seg = esperar_detector(n_caido, False)
    ev.p(f"  Detector de fallos: nodo {n_caido} marcado caido en N1 a los "
         f"{seg:.1f} s" if seg is not None else "  Detector de fallos: sin deteccion en 30 s")
    ev.check(seg is not None and seg < 10, "El detector de fallos marca el nodo caido en menos de 10 s")
    caidos = {}
    for n in NODOS:
        if n != n_caido:
            with conectar(n, "app_rw") as c:
                caidos[n] = valor(c, "SELECT nodos_caidos()")
    ev.check(all(v == [n_caido] for v in caidos.values()),
             f"Los 5 nodos restantes tienen la misma vista: nodos_caidos() = {{{n_caido}}}")

    # 1. los demas nodos venden y consultan localmente
    filas, nuevas = [], 0
    for n in NODOS:
        if n == n_caido:
            continue
        d, alm, cli = SEDE[n]
        ok, ms, det = vender(n, d, alm, cli)
        nuevas += ok
        with conectar(n, "app_rw") as c:
            t = time.perf_counter()
            cnt = valor(c, "SELECT count(*) FROM ventas")
            ms_q = (time.perf_counter() - t) * 1000
        filas.append((f"N{n}", NODOS[n]["nombre"], "si" if ok else "NO", f"{ms:.0f}", det, cnt, f"{ms_q:.1f}"))
    ev.tabla(["Nodo", "Sede", "Venta local", "ms", "id_venta / error", "ventas locales", "ms consulta"], filas)
    ev.check(all(f[2] == "si" for f in filas), "Los otros 5 nodos siguen registrando ventas (autonomia local)")

    # 2. el nodo aislado sigue operando para sus usuarios locales (solo si esta vivo)
    if modo == "red":
        d, alm, cli = SEDE[n_caido]
        sql = (f"SELECT registrar_venta('{d}', {cli}, {NUM_DEPTO[d] * 1000 + 1}, {alm}, "
               "'[{\"id_producto\": 20, \"cantidad\": 1}]'::jsonb)")
        r = docker("exec", "-e", f"PGPASSWORD={env()['CLAVE_APP_RW']}", f"bd_nodo{n_caido}", "psql", "-h", "localhost",
                   "-U", "app_rw", "-d", f"nodo{n_caido}", "-tAc", sql, check=False)
        ev.p(f"  Dentro de la red local de {NODOS[n_caido]['nombre']} (sin WAN): venta {r.stdout.strip() or r.stderr.strip()}")
        ok_local = r.returncode == 0
        nuevas += ok_local
        ev.check(ok_local, f"{NODOS[n_caido]['nombre']} aislado sigue vendiendo a sus clientes locales")

    # 3. consulta nacional estricta: falla (no devuelve datos incompletos) dentro del limite de la sesion
    with conectar(1, "app_rw") as c:
        c.execute("SELECT set_config('statement_timeout', %s, false)", (str(LIMITE_ESTRICTA_MS),))
        t = time.perf_counter()
        try:
            c.execute("SELECT count(*) FROM ventas_nacionales").fetchone()
            error = None
        except psycopg.Error as e:
            error = str(e).splitlines()[0]
        ms = (time.perf_counter() - t) * 1000
    ev.p(f"  Consulta nacional estricta desde N1 (statement_timeout {LIMITE_ESTRICTA_MS} ms): {error} ({ms:.0f} ms)")
    ev.check(error is not None and ms < LIMITE_ESTRICTA_MS + 2000,
             "La consulta nacional estricta falla dentro del limite (no se cuelga ni devuelve datos parciales)")

    # 4. consulta tolerante: resultado parcial explicito
    with conectar(1, "app_rw") as c:
        avisos = []
        c.add_notice_handler(lambda d: avisos.append(d.message_primary))
        t = time.perf_counter()
        res = c.execute("SELECT * FROM resumen_ventas_tolerante()").fetchall()
        ms = (time.perf_counter() - t) * 1000
        parcial = valor(c, "SELECT count(*) FROM ventas_nacionales_disponibles()")
    ev.p(f"  Consulta tolerante desde N1 ({ms:.0f} ms):")
    ev.tabla(["nodo", "depto", "ventas", "total_bs", "estado", "detalle"],
             [(r[0], r[1], r[2], r[3], r[4], (r[5] or "")[:50]) for r in res])
    ev.p(f"  ventas_nacionales_disponibles(): {parcial} filas. Aviso: {avisos[-1] if avisos else '(ninguno)'}")
    caidos = {r[1] for r in res if r[4] != "DISPONIBLE"}
    ev.check(caidos == set(NODOS[n_caido]["deptos"]), f"Solo se marcan NO DISPONIBLE los departamentos del nodo caido: {sorted(caidos)}")
    ev.check(ms < 2000, f"La consulta tolerante no espera al nodo caido ({ms:.0f} ms)")

    # 5. traspaso hacia el nodo caido: aborta sin afectar al origen
    with conectar(2, "app_rw") as c:
        t = time.perf_counter()
        dest = SEDE[n_caido][1] if n_caido != 2 else 11
        r = fila(c, "CALL traspaso_2pc(21, %s, 20, 1, NULL, NULL)", (dest,))
        ms = (time.perf_counter() - t) * 1000
    ev.p(f"  Traspaso Santa Cruz -> almacen {dest} (nodo caido): {r[1]} en {ms:.0f} ms")
    ev.check(r[1] == "ABORTADO" and ms < 3000,
             "El traspaso hacia el nodo caido se aborta limpiamente en el origen, sin esperar al nodo")

    # 6. cambio de precio en La Paz durante la caida
    nuevo = precio0 + 1
    with conectar(1, "app_rw") as c:
        c.execute("UPDATE productos_catalogo SET precio_unitario = %s WHERE id_producto = %s", (nuevo, PRODUCTO_PRECIO))
    time.sleep(2)
    vistos = {}
    for n in NODOS:
        if n != n_caido:
            vistos[n] = valor(conectar(n), "SELECT precio_unitario FROM productos_catalogo WHERE id_producto = %s",
                                            (PRODUCTO_PRECIO,))
    ev.check(all(v == nuevo for v in vistos.values()),
             f"El nuevo precio ({nuevo}) llega a los nodos disponibles: {', '.join(f'N{k}' for k in vistos)}")

    # 7. vuelve el nodo
    t = time.perf_counter()
    recuperar(n_caido)
    esperar_nodos()
    seg_det = esperar_detector(n_caido, True)
    ev.check(seg_det is not None,
             f"El detector vuelve a marcar el nodo disponible ({time.perf_counter() - t:.1f} s desde la recuperacion)")
    ok = False
    while time.perf_counter() - t < 90:
        h = {valor(conectar(n), "SELECT huella_catalogo()") for n in NODOS}
        if len(h) == 1:
            ok = True
            break
        time.sleep(0.5)
    seg = time.perf_counter() - t
    ev.check(ok, f"Al volver, {NODOS[n_caido]['nombre']} converge al catalogo vigente ({seg:.1f} s desde la recuperacion)")
    total = valor(conectar(1), "SELECT count(*) FROM ventas_nacionales")
    ev.check(total == total_antes + nuevas,
             f"Consulta nacional restablecida: {total} ventas = {total_antes} + {nuevas} registradas durante la caida "
             "(sin reconciliacion: fragmentos disjuntos)")


def main() -> int:
    if not esperar_nodos(30):
        print("Los 6 nodos deben estar disponibles")
        return 1
    ev = Evidencia("fase3", "04_autonomia_fallos", "AUTONOMIA LOCAL Y FALLOS DE NODO / RED (FASE 3)")
    try:
        for n, modo, titulo in [
            (6, "stop", "A1. Caida de Beni (N6): docker stop bd_nodo6"),
            (5, "red", "A2. Aislamiento de Oruro (N5): docker network disconnect bd_red_wan bd_nodo5"),
            (6, "pause", "A3. Beni congelado (N6): docker pause bd_nodo6"),
        ]:
            try:
                escenario(ev, n, modo, titulo)
            except Exception as e:
                ev.check(False, f"Escenario {titulo} lanzo {type(e).__name__}: {e}")
            finally:
                recuperar(n)
                esperar_nodos()
    finally:
        for n in NODOS:
            recuperar(n)
    ev.p("\nEstado final de los nodos:")
    for n in NODOS:
        e = valor(conectar(n), "SELECT estado_nodo()")
        ev.p(f"  N{n}: " + json.dumps({k: e[k] for k in ("preparadas", "traspasos_pendientes", "huella_catalogo")}))
    ev.guardar()
    return 0 if ev.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
