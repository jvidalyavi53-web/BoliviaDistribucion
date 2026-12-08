"""Pruebas de transacciones distribuidas (Fase 3): 2PC, fallos inyectados, credito y concurrencia.

Cada escenario se ejecuta contra los 6 nodos reales y deja evidencia en <entregables>/resultados/fase3/.
Las caidas se simulan deteniendo contenedores (docker stop); el script siempre recupera
los nodos al terminar, aunque una prueba falle.
"""
from __future__ import annotations

import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import psycopg

from bd import caida, esperar_nodos, recuperar
from comun import NODOS, Evidencia, conectar, docker, fila, valor

NODO_DE_NUM = {1: 1, 2: 2, 3: 3, 4: 4, 5: 4, 6: 5, 7: 5, 8: 6, 9: 6}


def nodo_de_almacen(a: int) -> int:
    return NODO_DE_NUM[a // 10]


def q(n: int, sql: Any, params=None, usuario: str = "admin_nodo", todas: bool = False) -> Any:
    """Consulta con conexion nueva (robusta frente a reinicios de nodos).

    Devuelve todas las filas (todas=True) o la primera fila, None si no hay filas."""
    with conectar(n, usuario, timeout=3) as c:
        cur = c.execute(sql, params)
        return cur.fetchall() if todas else cur.fetchone()


def stock(alm: int, prod: int) -> int:
    r = q(nodo_de_almacen(alm), "SELECT stock_actual FROM inventario WHERE id_almacen = %s AND id_producto = %s", (alm, prod))
    return r[0] if r else 0


def preparadas(nodos=NODOS) -> dict[int, int]:
    return {n: q(n, "SELECT count(*) FROM pg_prepared_xacts")[0] for n in nodos}


def traspaso(o: int, d: int, p: int, cant: int, simular: str | None = None, pausa: int = 0) -> dict:
    n = nodo_de_almacen(o)
    t = time.perf_counter()
    try:
        with conectar(n, "app_rw", timeout=5) as c:
            r = fila(c, "CALL traspaso_2pc(%s, %s, %s, %s, NULL, NULL, %s, %s)",
                     (o, d, p, cant, simular, pausa))
        return {"id": r[0], "estado": r[1], "error": None, "ms": (time.perf_counter() - t) * 1000, "nodo": n}
    except psycopg.Error as e:
        return {"id": None, "estado": None, "error": f"{type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}",
                "ms": (time.perf_counter() - t) * 1000, "nodo": n}


def eventos(n: int, id_tr: int) -> list[tuple]:
    return q(n, """SELECT to_char(momento, 'HH24:MI:SS.MS'), fase, detalle FROM traspasos_eventos
                   WHERE id_traspaso = %s ORDER BY id_evento""", (id_tr,), todas=True)


def mostrar_eventos(ev: Evidencia, n: int, id_tr: int) -> None:
    for m, f, d in eventos(n, id_tr):
        ev.p(f"    {m}  {f:20s} {d}")


def esperar(cond, timeout: float, paso: float = 1.0) -> tuple[bool, float]:
    t = time.perf_counter()
    while time.perf_counter() - t < timeout:
        try:
            if cond():
                return True, time.perf_counter() - t
        except psycopg.Error:
            pass
        time.sleep(paso)
    return False, time.perf_counter() - t


def esperar_evento(n: int, desde_id: int, fase: str, timeout: float = 20) -> int:
    ok, _ = esperar(lambda: q(n, "SELECT id_traspaso FROM traspasos_eventos WHERE fase = %s AND id_traspaso > %s",
                              (fase, desde_id)) is not None, timeout, 0.2)
    if not ok:
        raise TimeoutError(f"El nodo {n} no registro la fase {fase} en {timeout} s")
    return q(n, "SELECT max(id_traspaso) FROM traspasos_eventos WHERE fase = %s AND id_traspaso > %s", (fase, desde_id))[0]


def estado_traspaso(n: int, id_tr: int) -> str:
    return q(n, "SELECT estado FROM traspasos WHERE id_traspaso = %s", (id_tr,))[0]


def logs_recuperador(desde: str) -> list[str]:
    r = docker("logs", "--since", desde, "bd_recuperador", check=False)
    return [x for x in (r.stdout + r.stderr).splitlines() if x.strip()]


def marca_docker() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())


# =====================================================================
def prueba_feliz(ev: Evidencia) -> None:
    ev.p("\nP1. Traspaso exitoso Santa Cruz (almacen 21, N2) -> Beni (almacen 81, N6), producto 1, 10 unidades")
    a = (stock(21, 1), stock(81, 1))
    r = traspaso(21, 81, 1, 10)
    b = (stock(21, 1), stock(81, 1))
    ev.p(f"  Resultado: estado={r['estado']} id={r['id']} en {r['ms']:.0f} ms (coordinador N{r['nodo']})")
    mostrar_eventos(ev, 2, r["id"])
    ev.p(f"  Stock antes : almacen 21 = {a[0]}, almacen 81 = {a[1]}, suma = {sum(a)}")
    ev.p(f"  Stock despues: almacen 21 = {b[0]}, almacen 81 = {b[1]}, suma = {sum(b)}")
    ev.check(r["estado"] == "COMPLETADO", "El traspaso termina COMPLETADO")
    ev.check(b[0] == a[0] - 10 and b[1] == a[1] + 10, "Origen -10 y destino +10")
    ev.check(sum(a) == sum(b), "La suma de stock de ambos almacenes es igual antes y despues")
    ev.check(sum(preparadas().values()) == 0, "Ninguna transaccion preparada queda colgada en los 6 nodos")
    ok, seg = esperar(lambda: q(1, "SELECT 1 FROM auditoria_central WHERE referencia = %s", (f"tr-2-{r['id']}",)) is not None, 40)
    ev.check(ok, f"El recuperador registra el traspaso en la auditoria central de La Paz ({seg:.1f} s)")


def prueba_stock_insuficiente(ev: Evidencia) -> None:
    ev.p("\nP2. Stock insuficiente: Santa Cruz (21) -> Beni (81), producto 1, 100000 unidades")
    a = (stock(21, 1), stock(81, 1))
    r = traspaso(21, 81, 1, 100000)
    b = (stock(21, 1), stock(81, 1))
    ev.p(f"  Resultado: estado={r['estado']} en {r['ms']:.0f} ms")
    mostrar_eventos(ev, 2, r["id"])
    ev.check(r["estado"] == "ABORTADO", "El traspaso se ABORTA (el participante origen vota NO por ck_stock_no_negativo)")
    ev.check(a == b, f"Nada cambia: antes {a}, despues {b}")
    ev.check(sum(preparadas().values()) == 0, "Ninguna transaccion preparada queda colgada")


def prueba_fallo_a(ev: Evidencia) -> None:
    ev.p("\nP3. Fallo (a): el destino (Beni, N6) cae ANTES de preparar su parte")
    ev.p("  Se inyecta una pausa tras preparar el origen y se detiene bd_nodo6 durante la pausa.")
    p = 2
    a = (stock(21, p), stock(81, p))
    desde = q(2, "SELECT coalesce(max(id_traspaso), 0) FROM traspasos")[0]
    res = {}
    hilo = threading.Thread(target=lambda: res.update(traspaso(21, 81, p, 7, "PAUSA_ENTRE_PREPARES", 12)))
    hilo.start()
    id_tr = esperar_evento(2, desde, "SIMULACION")
    ev.p(f"  Traspaso {id_tr}: origen preparado; se detiene el Nodo 6 (docker stop bd_nodo6)")
    caida(6, "stop")
    hilo.join()
    ev.p(f"  Resultado del coordinador: estado={res['estado']} en {res['ms']:.0f} ms")
    mostrar_eventos(ev, 2, id_tr)
    ev.check(res["estado"] == "ABORTADO", "Decision global ABORTAR")
    ev.check(stock(21, p) == a[0], "Rollback automatico en Santa Cruz: el stock del origen no cambio")
    ev.check(preparadas([2])[2] == 0, "Santa Cruz no conserva transacciones preparadas")
    recuperar(6)
    esperar_nodos()
    ev.check(stock(81, p) == a[1], "Al volver Beni, su stock tampoco cambio (nunca preparo)")
    ev.check(preparadas([6])[6] == 0, "Beni no tiene transacciones preparadas")


def prueba_fallo_b(ev: Evidencia) -> None:
    ev.p("\nP4. Fallo (b): el destino (Beni, N6) cae DESPUES de preparar y ANTES de COMMIT PREPARED")
    p = 3
    a = (stock(21, p), stock(81, p))
    desde = q(2, "SELECT coalesce(max(id_traspaso), 0) FROM traspasos")[0]
    res = {}
    marca = marca_docker()
    hilo = threading.Thread(target=lambda: res.update(traspaso(21, 81, p, 9, "PAUSA_ANTES_COMMIT", 12)))
    hilo.start()
    id_tr = esperar_evento(2, desde, "SIMULACION")
    ev.p(f"  Traspaso {id_tr}: ambos preparados y decision CONFIRMAR registrada; se detiene bd_nodo6")
    caida(6, "stop")
    hilo.join()
    ev.p(f"  Resultado del coordinador: estado={res['estado']} en {res['ms']:.0f} ms")
    mostrar_eventos(ev, 2, id_tr)
    ev.check(res["estado"] == "CONFIRMADO_PENDIENTE",
             "El coordinador no revierte: la decision ya era CONFIRMAR, queda CONFIRMADO_PENDIENTE")
    ev.check(stock(21, p) == a[0] - 9, "Santa Cruz ya aplico su parte (COMMIT PREPARED del origen)")
    t = time.perf_counter()
    recuperar(6)
    esperar_nodos()
    ok, seg = esperar(lambda: estado_traspaso(2, id_tr) == "COMPLETADO", 90)
    ev.p(f"  Beni vuelve; el recuperador completa el traspaso en {time.perf_counter() - t:.1f} s desde el reinicio")
    mostrar_eventos(ev, 2, id_tr)
    for linea in logs_recuperador(marca):
        ev.p(f"    [recuperador] {linea}")
    b = (stock(21, p), stock(81, p))
    ev.check(ok, "Estado final COMPLETADO sin intervencion manual")
    ev.check(b[1] == a[1] + 9 and sum(a) == sum(b), f"Beni recibio las 9 unidades; suma antes {sum(a)} = despues {sum(b)}")
    ev.check(sum(preparadas().values()) == 0, "Ninguna preparada colgada en los 6 nodos")


def prueba_fallo_c(ev: Evidencia) -> None:
    ev.p("\nP5. Fallo (c): cae el COORDINADOR (Santa Cruz, N2) entre la decision y COMMIT PREPARED")
    p = 4
    a = (stock(21, p), stock(81, p))
    desde = q(2, "SELECT coalesce(max(id_traspaso), 0) FROM traspasos")[0]
    res = {}
    marca = marca_docker()
    hilo = threading.Thread(target=lambda: res.update(traspaso(21, 81, p, 6, "PAUSA_ANTES_COMMIT", 30)))
    hilo.start()
    id_tr = esperar_evento(2, desde, "SIMULACION")
    ev.p(f"  Traspaso {id_tr}: decision CONFIRMAR registrada; se detiene bd_nodo2 (coordinador y participante origen)")
    caida(2, "stop")
    hilo.join()
    ev.p(f"  La sesion del coordinador se pierde: {res['error']}")
    filas = q(6, "SELECT gid, to_char(prepared, 'HH24:MI:SS'), owner FROM pg_prepared_xacts", todas=True)
    ev.p(f"  Beni mantiene la transaccion preparada en duda: {filas}")
    ev.check(len(filas) == 1 and filas[0][0] == f"tr-2-{id_tr}-D", "El participante destino queda preparado (en duda)")
    # propiedad de bloqueo de 2PC
    try:
        with conectar(6, timeout=3) as c:
            c.execute("SET lock_timeout = '2s'")
            c.execute("UPDATE inventario SET stock_minimo = stock_minimo WHERE id_almacen = 81 AND id_producto = %s", (p,))
        bloqueado = False
    except psycopg.errors.LockNotAvailable as e:
        bloqueado = True
        ev.p(f"  Intento de modificar la fila en Beni: {str(e).splitlines()[0]}")
    ev.check(bloqueado, "Propiedad de bloqueo de 2PC: la fila sigue bloqueada mientras no llegue la decision")
    time.sleep(20)  # al menos un ciclo del recuperador con el coordinador caido
    ev.check(preparadas([6])[6] == 1, "Sin coordinador, Beni NO decide por su cuenta (sigue preparada tras 20 s)")
    t = time.perf_counter()
    recuperar(2)
    esperar_nodos()
    ok, _ = esperar(lambda: estado_traspaso(2, id_tr) == "COMPLETADO" and sum(preparadas().values()) == 0, 90)
    ev.p(f"  Santa Cruz vuelve; resolucion completa en {time.perf_counter() - t:.1f} s desde el reinicio")
    mostrar_eventos(ev, 2, id_tr)
    for linea in logs_recuperador(marca):
        ev.p(f"    [recuperador] {linea}")
    b = (stock(21, p), stock(81, p))
    ev.check(ok, "El traspaso termina COMPLETADO en ambos nodos (la decision durable se respeta)")
    ev.check(b == (a[0] - 6, a[1] + 6), f"Stock final correcto: antes {a}, despues {b}")
    ev.check(sum(preparadas().values()) == 0, "Ninguna preparada colgada en los 6 nodos")


def prueba_credito(ev: Evidencia) -> None:
    ev.p("\nP6. Venta a credito en Santa Cruz validada por 2PC con el modulo financiero de La Paz")
    cli = q(1, """SELECT id_cliente, limite_credito - saldo_pendiente FROM clientes_financiero
                  WHERE id_cliente BETWEEN 200001 AND 299999 AND estado_credito = 'ACTIVO'
                    AND limite_credito - saldo_pendiente > 5000 ORDER BY id_cliente LIMIT 1""")
    saldo0 = q(1, "SELECT saldo_pendiente FROM clientes_financiero WHERE id_cliente = %s", (cli[0],))[0]
    with conectar(2, "app_rw") as c:
        idv = valor(c, """SELECT registrar_venta('SC', %s, 2001, 21, '[{"id_producto": 11, "cantidad": 2}]'::jsonb, 'CREDITO')""",
                        (cli[0],))
        est, mot = fila(c, "CALL validar_credito_2pc(%s, 21, NULL, NULL)", (idv,))
        venta = fila(c, "SELECT estado, total_bs FROM ventas WHERE id_venta = %s", (idv,))
    saldo1 = q(1, "SELECT saldo_pendiente FROM clientes_financiero WHERE id_cliente = %s", (cli[0],))[0]
    mov = q(1, "SELECT tipo, monto_bs FROM movimientos_credito WHERE id_venta = %s", (idv,))
    ev.p(f"  Cliente {cli[0]} (disponible {cli[1]} Bs); venta {idv} por {venta[1]} Bs -> validacion {est}; venta {venta[0]}")
    ev.check(venta[0] == "REGISTRADA", "La venta queda REGISTRADA tras el 2PC")
    ev.check(saldo1 == saldo0 + venta[1] and mov == ("CARGO", venta[1]),
             f"En La Paz el saldo pasa de {saldo0} a {saldo1} y se registra el CARGO (atomicidad entre nodos)")

    ev.p("\nP7. Venta a credito de un cliente BLOQUEADO: el participante financiero vota NO")
    cli = q(1, """SELECT id_cliente FROM clientes_financiero WHERE id_cliente BETWEEN 200001 AND 299999
                  AND estado_credito = 'BLOQUEADO' ORDER BY id_cliente LIMIT 1""")[0]
    s0 = stock(21, 11)
    with conectar(2, "app_rw") as c:
        idv = valor(c, """SELECT registrar_venta('SC', %s, 2001, 21, '[{"id_producto": 11, "cantidad": 2}]'::jsonb, 'CREDITO')""",
                        (cli,))
        est, mot = fila(c, "CALL validar_credito_2pc(%s, 21, NULL, NULL)", (idv,))
        venta = valor(c, "SELECT estado FROM ventas WHERE id_venta = %s", (idv,))
    ev.p(f"  Venta {idv}: validacion {est} ({mot}); venta {venta}")
    ev.check(venta == "RECHAZADA_CREDITO", "La venta queda RECHAZADA_CREDITO")
    ev.check(stock(21, 11) == s0, "El stock descontado se repone (compensacion local)")
    ev.check(q(1, "SELECT count(*) FROM movimientos_credito WHERE id_venta = %s", (idv,))[0] == 0, "No hay cargo en La Paz")

    ev.p("\nP8. Venta a credito con La Paz (N1) CAIDO: autonomia local y validacion diferida")
    cli = q(1, """SELECT id_cliente FROM clientes_financiero WHERE id_cliente BETWEEN 200001 AND 299999
                  AND estado_credito = 'ACTIVO' AND limite_credito - saldo_pendiente > 5000 ORDER BY id_cliente DESC LIMIT 1""")[0]
    marca = marca_docker()
    caida(1, "stop")
    t = time.perf_counter()
    with conectar(2, "app_rw") as c:
        idv = valor(c, """SELECT registrar_venta('SC', %s, 2002, 21, '[{"id_producto": 11, "cantidad": 1}]'::jsonb, 'CREDITO')""",
                        (cli,))
        est, mot = fila(c, "CALL validar_credito_2pc(%s, 21, NULL, NULL)", (idv,))
        venta = valor(c, "SELECT estado FROM ventas WHERE id_venta = %s", (idv,))
    ev.p(f"  Con N1 detenido, Santa Cruz registra la venta {idv} en {(time.perf_counter() - t) * 1000:.0f} ms: "
         f"validacion {est}; venta {venta}")
    ev.check(venta == "PENDIENTE_VALIDACION_CREDITO", "La venta se registra localmente como PENDIENTE_VALIDACION_CREDITO")
    t = time.perf_counter()
    recuperar(1)
    esperar_nodos()
    ok, _ = esperar(lambda: q(2, "SELECT estado FROM ventas WHERE id_venta = %s", (idv,))[0] == "REGISTRADA", 90)
    ev.p(f"  La Paz vuelve; el recuperador valida la venta en {time.perf_counter() - t:.1f} s desde el reinicio")
    for linea in logs_recuperador(marca)[-12:]:
        ev.p(f"    [recuperador] {linea}")
    ev.check(ok, "La venta pasa a REGISTRADA automaticamente cuando La Paz responde")
    ev.check(q(1, "SELECT count(*) FROM movimientos_credito WHERE id_venta = %s AND tipo = 'CARGO'", (idv,))[0] == 1,
             "Exactamente un CARGO en La Paz (sin duplicados por los reintentos)")
    ev.check(sum(preparadas().values()) == 0, "Ninguna preparada colgada en los 6 nodos")


# =====================================================================
def prueba_concurrencia(ev: Evidencia) -> None:
    p = 7
    almacenes = [21, 22, 81, 82, 31, 41, 61]
    rnd = random.Random(7)
    pares = []
    while len(pares) < 50:
        o, d = rnd.sample(almacenes, 2)
        pares.append((o, d, p, rnd.randint(1, 3)))
    total_antes = q(1, "SELECT sum(stock_actual) FROM inventario_nacional WHERE id_producto = %s", (p,))[0]
    ev.p(f"\nC1. 50 traspasos simultaneos del producto {p} entre 7 almacenes de 5 nodos + 20 ventas locales en Santa Cruz")
    ev.p(f"  Stock nacional del producto {p} antes: {total_antes}")
    barrera = threading.Barrier(70)

    def tr(args):
        barrera.wait()
        return traspaso(*args)

    def venta(i):
        barrera.wait()
        t = time.perf_counter()
        try:
            with conectar(2, "app_rw", timeout=5) as c:
                c.execute("""SELECT registrar_venta('SC', %s, 2003, 21, %s::jsonb)""",
                          (200001 + i, f'[{{"id_producto": {p}, "cantidad": 1}}]'))
            return {"ok": True, "ms": (time.perf_counter() - t) * 1000}
        except psycopg.Error as e:
            return {"ok": False, "error": str(e).splitlines()[0], "ms": (time.perf_counter() - t) * 1000}

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=70) as pool:
        ftr = [pool.submit(tr, a) for a in pares]
        fv = [pool.submit(venta, i) for i in range(20)]
        rtr = [f.result() for f in ftr]
        rv = [f.result() for f in fv]
    dur = time.perf_counter() - t0
    estados: dict[str, int] = {}
    for r in rtr:
        estados[r["estado"] or "ERROR"] = estados.get(r["estado"] or "ERROR", 0) + 1
    vendidas = sum(1 for r in rv if r["ok"])
    lat = sorted(r["ms"] for r in rtr)
    ev.p(f"  Duracion total: {dur:.2f} s. Traspasos por estado: {estados}. Ventas exitosas: {vendidas}/20")
    ev.p(f"  Latencia de traspaso: p50 = {lat[len(lat) // 2]:.0f} ms, p95 = {lat[int(len(lat) * 0.95) - 1]:.0f} ms, max = {lat[-1]:.0f} ms")
    errores = [r["error"] for r in rtr if r["error"]] + [r["error"] for r in rv if not r["ok"]]
    for e in sorted(set(errores)):
        ev.p(f"    error: {e}")
    # motivos de los abortos
    motivos = {}
    for r in rtr:
        if r["estado"] == "ABORTADO":
            m = q(r["nodo"], "SELECT motivo FROM traspasos WHERE id_traspaso = %s", (r["id"],))[0] or ""
            clave = "lock_timeout" if "lock" in m.lower() else ("stock insuficiente" if "ck_stock" in m else m[:60])
            motivos[clave] = motivos.get(clave, 0) + 1
    if motivos:
        ev.p(f"  Motivos de aborto: {motivos}")
    ok, _ = esperar(lambda: all(q(n, """SELECT count(*) FROM traspasos WHERE estado NOT IN ('COMPLETADO', 'ABORTADO')""")[0] == 0
                                for n in NODOS), 60)
    total_despues = q(1, "SELECT sum(stock_actual) FROM inventario_nacional WHERE id_producto = %s", (p,))[0]
    minimo = q(1, "SELECT min(stock_actual) FROM inventario_nacional WHERE id_producto = %s", (p,))[0]
    ev.p(f"  Stock nacional despues: {total_despues} (antes {total_antes} - {vendidas} vendidas = {total_antes - vendidas})")
    ev.check(ok, "Todos los traspasos terminan en COMPLETADO o ABORTADO (ninguno queda a medias)")
    ev.check(minimo >= 0, f"Stock nunca negativo (minimo = {minimo})")
    ev.check(total_despues == total_antes - vendidas, "Suma global conservada: solo la reducen las ventas")
    ev.check(sum(preparadas().values()) == 0, "Ninguna transaccion preparada colgada al final")
    ev.check(not any("deadlock" in e.lower() for e in errores), "Sin deadlocks")

    p = 9
    ev.p(f"\nC2. Traspasos cruzados simultaneos: 15 Santa Cruz (21) -> Beni (81) y 15 Beni (81) -> Santa Cruz (21), producto {p}")
    a = (stock(21, p), stock(81, p))
    barrera = threading.Barrier(30)
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=30) as pool:
        fs = [pool.submit(tr, (21, 81, p, 2)) for _ in range(15)] + [pool.submit(tr, (81, 21, p, 2)) for _ in range(15)]
        rs = [f.result() for f in fs]
    dur = time.perf_counter() - t0
    est = {}
    for r in rs:
        est[r["estado"] or "ERROR"] = est.get(r["estado"] or "ERROR", 0) + 1
    ok, _ = esperar(lambda: all(q(n, "SELECT count(*) FROM traspasos WHERE estado NOT IN ('COMPLETADO', 'ABORTADO')")[0] == 0
                                for n in (2, 6)), 60)
    b = (stock(21, p), stock(81, p))
    eventos_dl = sum(q(n, "SELECT count(*) FROM traspasos WHERE motivo ILIKE '%%deadlock%%'")[0] for n in (2, 6))
    ev.p(f"  Duracion: {dur:.2f} s. Estados: {est}. Stock antes {a} (suma {sum(a)}), despues {b} (suma {sum(b)})")
    ev.check(ok and "ERROR" not in est, "Las 30 transacciones terminan (sin bloqueo permanente)")
    ev.check(eventos_dl == 0, "Ningun aborto por deadlock: el orden de bloqueo por id_almacen lo evita")
    ev.check(sum(a) == sum(b), "Suma de stock de ambos almacenes conservada")
    ev.check(sum(preparadas().values()) == 0, "Ninguna preparada colgada")


def main() -> int:
    if not esperar_nodos(30):
        print("Los 6 nodos deben estar disponibles antes de las pruebas")
        return 1
    ev = Evidencia("fase3", "02_pruebas_2pc", "PRUEBAS DE TRANSACCIONES DISTRIBUIDAS (2PC) Y FALLOS INYECTADOS")
    ev2 = Evidencia("fase3", "03_concurrencia", "PRUEBAS DE CONCURRENCIA SOBRE TRASPASOS 2PC")
    try:
        for prueba in (prueba_feliz, prueba_stock_insuficiente, prueba_fallo_a, prueba_fallo_b, prueba_fallo_c, prueba_credito):
            try:
                prueba(ev)
            except Exception as e:  # una prueba rota no detiene las demas
                ev.check(False, f"{prueba.__name__} lanzo {type(e).__name__}: {e}")
                for n in NODOS:
                    recuperar(n)
                esperar_nodos()
        try:
            prueba_concurrencia(ev2)
        except Exception as e:
            ev2.check(False, f"prueba_concurrencia lanzo {type(e).__name__}: {e}")
    finally:
        for n in NODOS:
            recuperar(n)
        esperar_nodos()
    ev.guardar()
    ev2.guardar()
    return 0 if ev.ok and ev2.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
