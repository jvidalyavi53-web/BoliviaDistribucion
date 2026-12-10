"""Matriz de permisos por rol (Fase 4): inicia sesion con CADA uno de los 21 usuarios, con su
propia clave, y ejecuta acciones reales contra el cluster. Compara lo que la API permitio con lo
que el rol deberia poder hacer y guarda la evidencia.

Las acciones de escritura son reales: registran ventas y traspasos de 1 unidad y fijan un precio
a su mismo valor. Despues de correr esta prueba, "bd.py restablecer" devuelve los datos al estado
inicial de 52.000 ventas.
"""
from __future__ import annotations

import io
import json
import os
import sys
from dataclasses import dataclass

from comun import RAIZ, Evidencia

# La prueba hace unas 400 solicitudes y 42 inicios de sesion seguidos: solo para este proceso se
# suben los limites por minuto de la API (la proteccion contra fuerza bruta se prueba aparte).
os.environ["API_LIMITE_LOGIN_MINUTO"] = "1000"
os.environ["API_LIMITE_MINUTO"] = "100000"
sys.path.insert(0, str(RAIZ / "api"))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

DEPTOS = ["LP", "SC", "CB", "TJ", "CH", "OR", "PO", "BE", "PA"]
NUM = {d: i + 1 for i, d in enumerate(DEPTOS)}
ROL_DE = {"admin": "admin", "gerente": "gerente_nacional", "auditor": "auditor"}
NACIONALES = ("admin", "gerente_nacional", "auditor")


@dataclass(frozen=True)
class Accion:
    codigo: str
    descripcion: str
    permitida_a: tuple[str, ...]


ACCIONES = [
    Accion("A01", "Ver el estado de los 6 nodos", ("admin", "gerente_nacional", "auditor", "jefe_sucursal", "vendedor")),
    Accion("A02", "Ver el catalogo (replica local)", ("admin", "gerente_nacional", "auditor", "jefe_sucursal", "vendedor")),
    Accion("A03", "Cambiar un precio (maestro La Paz)", ("admin", "gerente_nacional")),
    Accion("A04", "Ver clientes de su departamento", ("admin", "gerente_nacional", "auditor", "jefe_sucursal", "vendedor")),
    Accion("A05", "Ver clientes de otro departamento", NACIONALES),
    Accion("A06", "Ver ficha financiera de un cliente (FC2)", NACIONALES),
    Accion("A07", "Ver ventas de su departamento", ("admin", "gerente_nacional", "auditor", "jefe_sucursal", "vendedor")),
    Accion("A08", "Ver ventas de otro departamento", NACIONALES),
    Accion("A09", "Registrar una venta en su departamento", ("admin", "jefe_sucursal", "vendedor")),
    Accion("A10", "Registrar una venta en otro departamento", ("admin",)),
    Accion("A11", "Ver inventario de un almacen de su departamento", ("admin", "gerente_nacional", "auditor", "jefe_sucursal", "vendedor")),
    Accion("A12", "Ver inventario de un almacen de otro departamento", NACIONALES),
    Accion("A13", "Traspaso 2PC desde un almacen de su departamento", ("admin", "gerente_nacional", "jefe_sucursal")),
    Accion("A14", "Traspaso 2PC desde un almacen de otro departamento", ("admin", "gerente_nacional")),
    Accion("A15", "Consultas nacionales (ventas de los 9 departamentos)", NACIONALES),
    Accion("A16", "JOIN distribuido de credito (ventas + riesgo en La Paz)", NACIONALES),
    Accion("A17", "Modo demostracion: estado de los contenedores", ("admin",)),
]


def codigos_resumen(codigos: list[int]) -> str:
    """[200, 200, 401] -> '200 x2, 401 x1' (en orden de aparicion)."""
    vistos: dict[int, int] = {}
    for c in codigos:
        vistos[c] = vistos.get(c, 0) + 1
    return ", ".join(f"{c} x{n}" for c, n in vistos.items())


def main() -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")
    ev = Evidencia("fase4", "02_matriz_permisos",
                   "MATRIZ DE PERMISOS POR ROL: 21 USUARIOS, CADA UNO CON SU PROPIA CLAVE (FASE 4)")
    archivo = RAIZ / "api" / "credenciales.json"
    claves: dict[str, str] = json.loads(archivo.read_text(encoding="utf-8"))
    c = TestClient(app)

    def login(usuario: str, clave: str):
        return c.post("/api/auth/login", json={"usuario": usuario, "clave": clave})

    # --------------------------------------------------------------- 1. autenticacion
    ev.p("\n1. Autenticacion: una clave por usuario")
    ev.check(len(claves) == 21, f"Usuarios con clave propia: {len(claves)} (admin, gerente, auditor y 2 por departamento)")
    ev.check(len(set(claves.values())) == len(claves), f"Claves distintas entre si: {len(set(claves.values()))} de {len(claves)}")
    hashes = {u["usuario"]: u["hash"] for u in json.loads((RAIZ / "api" / "usuarios.json").read_text(encoding="utf-8"))}
    ev.check(len(set(hashes.values())) == len(hashes), "Hashes bcrypt distintos para cada usuario (ninguna clave en texto en usuarios.json)")
    tokens: dict[str, str] = {}
    usuarios = list(claves)
    ajenas_rechazadas = 0
    for i, u in enumerate(usuarios):
        r = login(u, claves[u])
        if r.status_code == 200:
            tokens[u] = r.json()["token"]
        otro = usuarios[(i + 1) % len(usuarios)]
        if login(u, claves[otro]).status_code == 401:
            ajenas_rechazadas += 1
    ev.check(len(tokens) == 21, f"Inicios de sesion correctos con la clave propia: {len(tokens)} de 21")
    ev.check(ajenas_rechazadas == 21, f"Clave de OTRO usuario rechazada (401): {ajenas_rechazadas} de 21 intentos")
    ev.check(c.get("/api/salud").status_code == 401, "Sin token la API responde 401")
    ev.check(c.get("/api/salud", headers={"Authorization": "Bearer token-falso"}).status_code == 401,
             "Con un token falsificado la API responde 401")

    # --------------------------------------------------------------- 2. datos de apoyo
    adm = {"Authorization": f"Bearer {tokens['admin']}"}
    cliente_de: dict[str, int] = {}
    producto_en: dict[int, int] = {}
    for d in DEPTOS:
        cliente_de[d] = c.get(f"/api/clientes?departamento={d}&limite=1", headers=adm).json()["clientes"][0]["id_cliente"]
        alm = NUM[d] * 10 + 1
        inv = c.get(f"/api/inventario/{alm}?limite=200", headers=adm).json()["inventario"]
        producto_en[alm] = next(p["id_producto"] for p in inv if p["stock_actual"] >= 50)
    producto = c.get("/api/catalogo?limite=1", headers=adm).json()["productos"][0]

    # --------------------------------------------------------------- 3. matriz
    ev.p("\n2. Acciones ejecutadas con cada usuario (P = la API lo permitio, D = lo denego con 403)")
    for a in ACCIONES:
        ev.p(f"  {a.codigo}  {a.descripcion}  -> permitido a: {', '.join(a.permitida_a)}")

    filas = []
    errores: list[str] = []
    for u in usuarios:
        h = {"Authorization": f"Bearer {tokens[u]}"}
        rol = ROL_DE.get(u, "jefe_sucursal" if u.startswith("jefe.") else "vendedor")
        propio = u.split(".")[1].upper() if "." in u else "SC"
        otro = DEPTOS[(DEPTOS.index(propio) + 1) % len(DEPTOS)]
        alm_p, alm_o = NUM[propio] * 10 + 1, NUM[otro] * 10 + 1

        def venta(depto: str, alm: int):
            return c.post("/api/ventas", headers=h, json={
                "departamento": depto, "id_cliente": cliente_de[depto], "id_almacen": alm,
                "items": [{"id_producto": producto_en[alm], "cantidad": 1}], "tipo_pago": "CONTADO"})

        def traspaso(origen: int, destino: int):
            return c.post("/api/traspasos", headers=h, json={
                "almacen_origen": origen, "almacen_destino": destino, "id_producto": producto_en[origen], "cantidad": 1})

        llamadas = {
            "A01": lambda: c.get("/api/salud", headers=h),
            "A02": lambda: c.get("/api/catalogo?limite=1", headers=h),
            "A03": lambda: c.put(f"/api/catalogo/{producto['id_producto']}/precio", headers=h,
                                 json={"precio_unitario": producto["precio_unitario"]}),
            "A04": lambda: c.get(f"/api/clientes?departamento={propio}&limite=1", headers=h),
            "A05": lambda: c.get(f"/api/clientes?departamento={otro}&limite=1", headers=h),
            "A06": lambda: c.get(f"/api/clientes/{cliente_de[propio]}/ficha", headers=h),
            "A07": lambda: c.get(f"/api/ventas?departamento={propio}&limite=1", headers=h),
            "A08": lambda: c.get(f"/api/ventas?departamento={otro}&limite=1", headers=h),
            "A09": lambda: venta(propio, alm_p),
            "A10": lambda: venta(otro, alm_o),
            "A11": lambda: c.get(f"/api/inventario/{alm_p}?limite=1", headers=h),
            "A12": lambda: c.get(f"/api/inventario/{alm_o}?limite=1", headers=h),
            "A13": lambda: traspaso(alm_p, alm_o),
            "A14": lambda: traspaso(alm_o, alm_p),
            "A15": lambda: c.get("/api/reportes/ventas-departamento", headers=h),
            "A16": lambda: c.get("/api/reportes/credito", headers=h),
            "A17": lambda: c.get("/api/demo/contenedores", headers=h),
        }
        celdas = []
        for a in ACCIONES:
            r = llamadas[a.codigo]()
            esperado = rol in a.permitida_a
            if r.status_code < 300:
                obtenido = True
            elif r.status_code == 403:
                obtenido = False
            else:
                errores.append(f"{u} {a.codigo}: HTTP {r.status_code} {r.text[:120]}")
                obtenido = None
            celdas.append(("P" if obtenido else "D" if obtenido is False else "?") + ("" if obtenido == esperado else "!"))
            if obtenido != esperado and obtenido is not None:
                errores.append(f"{u} {a.codigo}: se esperaba {'permitir' if esperado else 'denegar'}")
        filas.append((u, rol, *celdas))

    ev.tabla(["Usuario", "Rol", *[a.codigo for a in ACCIONES]], filas)
    total = len(filas) * len(ACCIONES)
    ev.p(f"\n  Acciones ejecutadas: {total} ({len(filas)} usuarios x {len(ACCIONES)} acciones); "
         "un '!' marcaria una diferencia con lo esperado")
    for e in errores:
        ev.p(f"    {e}")
    ev.check(not errores, f"Cada usuario pudo exactamente lo que su rol permite: {total - len(errores)} de {total} acciones")

    # --------------------------------------------------------------- 4. fuerza bruta
    ev.p("\n3. Proteccion contra adivinar claves (limite de intentos por IP, valor de produccion: 10 por minuto)")
    import dataclasses

    from app.nucleo import middleware
    original = middleware.config
    middleware.config = dataclasses.replace(original, limite_login_por_minuto=10)
    try:
        atacante = TestClient(app, client=("203.0.113.7", 40000))
        codigos = [atacante.post("/api/auth/login", json={"usuario": "admin", "clave": f"intento-{i:03d}"}).status_code
                   for i in range(12)]
        # Una misma red (aula, laboratorio) con muchos inicios de sesion correctos no debe bloquearse
        aula = TestClient(app, client=("203.0.113.8", 40000))
        correctos = [aula.post("/api/auth/login", json={"usuario": u, "clave": claves[u]}).status_code
                     for u in (usuarios * 2)[:15]]
    finally:
        middleware.config = original
    ev.p(f"  Codigos de 12 intentos con claves falsas desde una misma IP: {codigos}")
    ev.check(codigos[:10] == [401] * 10 and codigos[10:] == [429, 429],
             "Los 10 primeros intentos fallan con 401 y desde el 11 la API bloquea con 429 durante un minuto")
    ev.p(f"  Codigos de 15 inicios de sesion correctos seguidos desde otra IP: {codigos_resumen(correctos)}")
    ev.check(correctos == [200] * 15,
             "Solo cuentan los intentos fallidos: 15 inicios de sesion correctos seguidos desde una misma IP no se bloquean")
    ev.guardar()
    return 0 if ev.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
