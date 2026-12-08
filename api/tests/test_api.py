"""Pruebas de la API: autenticacion, autorizacion por rol y departamento, validacion de
entradas, operaciones locales, 2PC, consultas nacionales y tolerancia a la caida de un nodo."""
from __future__ import annotations

import time

import pytest

from app.nucleo.middleware import LimiteTasa


# ---------------------------------------------------------------- seguridad basica
def test_ping_publico_con_cabeceras_de_seguridad(cliente):
    r = cliente.get("/api/ping")
    assert r.status_code == 200 and r.json() == {"estado": "ok"}
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'none'" in r.headers["Content-Security-Policy"]


def test_sin_token_responde_401(cliente):
    assert cliente.get("/api/salud").status_code == 401
    assert cliente.get("/api/catalogo").status_code == 401


def test_clave_incorrecta_responde_401(cliente):
    r = cliente.post("/api/auth/login", json={"usuario": "admin", "clave": "incorrecta-123"})
    assert r.status_code == 401


def test_token_alterado_responde_401(cliente, cabecera):
    token = cabecera("vendedor.lp")["Authorization"]
    alterado = token[:-3] + ("aaa" if not token.endswith("aaa") else "bbb")
    assert cliente.get("/api/auth/yo", headers={"Authorization": alterado}).status_code == 401


def test_login_y_datos_del_usuario(cliente, cabecera):
    r = cliente.get("/api/auth/yo", headers=cabecera("vendedor.lp"))
    assert r.status_code == 200
    assert r.json()["rol"] == "vendedor" and r.json()["departamento"] == "LP"


def test_limitador_de_tasa_bloquea_el_exceso():
    lim = LimiteTasa()
    assert all(lim.permitir("x", 3) for _ in range(3))
    assert not lim.permitir("x", 3)


# ---------------------------------------------------------------- catalogo (replica total)
def test_catalogo_se_lee_de_la_replica_de_la_sede(cliente, cabecera):
    r = cliente.get("/api/catalogo?limite=5", headers=cabecera("vendedor.be"))
    assert r.status_code == 200
    d = r.json()
    assert d["nodo_consultado"] == 6 and d["total"] == 200 and len(d["productos"]) == 5


def test_busqueda_con_inyeccion_sql_no_tiene_efecto(cliente, cabecera):
    r = cliente.get("/api/catalogo", params={"buscar": "' OR 1=1 --"}, headers=cabecera("vendedor.lp"))
    assert r.status_code == 200 and r.json()["total"] == 0


def test_vendedor_no_cambia_precios(cliente, cabecera):
    r = cliente.put("/api/catalogo/1/precio", json={"precio_unitario": "1.00"}, headers=cabecera("vendedor.lp"))
    assert r.status_code == 403


# ---------------------------------------------------------------- ventas (operacion local)
VENTA_LP = {"departamento": "LP", "id_cliente": 100001, "id_almacen": 11,
            "items": [{"id_producto": 5, "cantidad": 1}, {"id_producto": 6, "cantidad": 2}]}


def test_venta_local_en_la_paz(cliente, cabecera):
    r = cliente.post("/api/ventas", json=VENTA_LP, headers=cabecera("vendedor.lp"))
    assert r.status_code == 201, r.text
    v = r.json()
    assert 1_000_000 < v["id_venta"] < 2_000_000 and v["nodo"] == 1 and v["estado"] == "REGISTRADA"
    assert len(v["detalle"]) == 2
    assert abs(sum(float(d["subtotal"]) for d in v["detalle"]) - float(v["total_bs"])) < 0.005
    assert v["id_empleado"] == 1002
    r2 = cliente.get(f"/api/ventas/{v['id_venta']}", headers=cabecera("vendedor.lp"))
    assert r2.status_code == 200 and r2.json()["id_venta"] == v["id_venta"]


def test_vendedor_no_vende_en_otro_departamento(cliente, cabecera):
    venta = {**VENTA_LP, "departamento": "SC", "id_cliente": 200001, "id_almacen": 21}
    assert cliente.post("/api/ventas", json=venta, headers=cabecera("vendedor.lp")).status_code == 403


def test_campos_no_previstos_se_rechazan(cliente, cabecera):
    venta = {**VENTA_LP, "estado": "REGISTRADA", "total_bs": 0}
    assert cliente.post("/api/ventas", json=venta, headers=cabecera("vendedor.lp")).status_code == 422


def test_stock_insuficiente_responde_409(cliente, cabecera):
    venta = {**VENTA_LP, "items": [{"id_producto": 7, "cantidad": 10000}]}
    r = cliente.post("/api/ventas", json=venta, headers=cabecera("vendedor.lp"))
    assert r.status_code == 409 and "Stock insuficiente" in r.json()["detail"]


def test_venta_a_credito_validada_con_2pc(cliente, cabecera):
    cand = cliente.get("/api/reportes/credito?departamento=SC&limite=50", headers=cabecera("gerente")).json()["clientes"]
    activo = next(c for c in cand if c["estado_credito"] == "ACTIVO"
                  and float(c["limite_credito"]) - float(c["saldo_pendiente"]) > 2000)
    venta = {"departamento": "SC", "id_cliente": activo["id_cliente"], "id_almacen": 21, "tipo_pago": "CREDITO",
             "items": [{"id_producto": 8, "cantidad": 1}]}
    r = cliente.post("/api/ventas", json=venta, headers=cabecera("vendedor.sc"))
    assert r.status_code == 201, r.text
    assert r.json()["validacion_credito"]["resultado"] == "REGISTRADA"
    assert r.json()["estado"] == "REGISTRADA"


# ---------------------------------------------------------------- clientes (vertical) y autorizacion
def test_vendedor_no_ve_datos_financieros(cliente, cabecera):
    assert cliente.get("/api/clientes/400001/ficha", headers=cabecera("vendedor.tj")).status_code == 403


def test_gerente_ve_la_ficha_reconstruida(cliente, cabecera):
    r = cliente.get("/api/clientes/400001/ficha", headers=cabecera("gerente"))
    assert r.status_code == 200
    f = r.json()
    assert f["departamento_id"] == "TJ" and "limite_credito" in f and "razon_social" in f
    assert f["nodos"] == {"datos_generales_FC1": 4, "datos_financieros_FC2": 1}


def test_vendedor_solo_ve_clientes_de_su_departamento(cliente, cabecera):
    assert cliente.get("/api/clientes?departamento=TJ", headers=cabecera("vendedor.tj")).status_code == 200
    assert cliente.get("/api/clientes?departamento=SC", headers=cabecera("vendedor.tj")).status_code == 403


def test_inventario_de_almacen_ajeno_prohibido(cliente, cabecera):
    assert cliente.get("/api/inventario/11", headers=cabecera("vendedor.lp")).status_code == 200
    assert cliente.get("/api/inventario/81", headers=cabecera("vendedor.lp")).status_code == 403
    assert cliente.get("/api/inventario/99", headers=cabecera("gerente")).status_code == 404


# ---------------------------------------------------------------- traspasos (2PC)
def test_traspaso_2pc_completo_con_eventos(cliente, cabecera):
    t = {"almacen_origen": 21, "almacen_destino": 81, "id_producto": 3, "cantidad": 2}
    r = cliente.post("/api/traspasos", json=t, headers=cabecera("jefe.sc"))
    assert r.status_code == 201, r.text
    tr = r.json()
    assert tr["estado"] == "COMPLETADO" and tr["nodo_coordinador"] == 2
    fases = [e["fase"] for e in tr["eventos"]]
    for fase in ("INICIO", "PREPARADO_ORIGEN", "PREPARADO_DESTINO", "DECISION_CONFIRMAR", "COMMIT_ORIGEN",
                 "COMMIT_DESTINO", "FIN"):
        assert fase in fases
    r2 = cliente.get(f"/api/traspasos/2/{tr['id_traspaso']}", headers=cabecera("jefe.sc"))
    assert r2.status_code == 200 and r2.json()["estado"] == "COMPLETADO"


def test_jefe_no_traspasa_desde_almacen_ajeno(cliente, cabecera):
    t = {"almacen_origen": 81, "almacen_destino": 21, "id_producto": 3, "cantidad": 1}
    assert cliente.post("/api/traspasos", json=t, headers=cabecera("jefe.sc")).status_code == 403


def test_vendedor_no_inicia_traspasos(cliente, cabecera):
    t = {"almacen_origen": 11, "almacen_destino": 21, "id_producto": 3, "cantidad": 1}
    assert cliente.post("/api/traspasos", json=t, headers=cabecera("vendedor.lp")).status_code == 403


# ---------------------------------------------------------------- consultas nacionales
def test_reporte_nacional_completo(cliente, cabecera):
    r = cliente.get("/api/reportes/ventas-departamento", headers=cabecera("gerente"))
    assert r.status_code == 200
    d = r.json()
    assert d["parcial"] is False and len(d["departamentos"]) == 9
    assert sum(f["cantidad_ventas"] for f in d["departamentos"]) >= 52000


def test_vendedor_no_accede_al_reporte_nacional(cliente, cabecera):
    assert cliente.get("/api/reportes/ventas-departamento", headers=cabecera("vendedor.lp")).status_code == 403


def test_stock_de_un_producto_en_los_18_almacenes(cliente, cabecera):
    r = cliente.get("/api/reportes/stock-producto/10", headers=cabecera("auditor"))
    assert r.status_code == 200 and len(r.json()["almacenes"]) == 18


# ---------------------------------------------------------------- modo demostracion
def test_demo_solo_para_admin(cliente, cabecera):
    assert cliente.get("/api/demo/contenedores", headers=cabecera("gerente")).status_code == 403
    r = cliente.get("/api/demo/contenedores", headers=cabecera("admin"))
    assert r.status_code == 200 and len(r.json()) == 6


# ---------------------------------------------------------------- caida de un nodo a traves de la API
def _esperar(cond, limite=30.0):
    t = time.perf_counter()
    while time.perf_counter() - t < limite:
        if cond():
            return time.perf_counter() - t
        time.sleep(0.5)
    return None


@pytest.mark.caida
def test_api_tolera_la_caida_de_beni(cliente, cabecera):
    adm, ger = cabecera("admin"), cabecera("gerente")
    assert cliente.post("/api/demo/caida", json={"nodo": 6, "modo": "stop"}, headers=adm).status_code == 200
    try:
        seg = _esperar(lambda: cliente.get("/api/salud", headers=adm).json()["detector_fallos"]["caidos"] == [6])
        assert seg is not None, "el detector no marco el nodo 6"
        # reporte nacional: parcial y explicito
        d = cliente.get("/api/reportes/ventas-departamento", headers=ger).json()
        assert d["parcial"] is True and [x["nodo"] for x in d["nodos_no_disponibles"]] == [6]
        sin_datos = {f["departamento_id"] for f in d["departamentos"] if f["estado"] != "DISPONIBLE"}
        assert sin_datos == {"BE", "PA"}
        # consulta estricta: 503 explicando que nodo falta
        r = cliente.get("/api/reportes/stock-nacional", headers=ger)
        assert r.status_code == 503 and r.json()["nodos_no_disponibles"] == [6]
        # el vendedor de Beni recibe 503 al instante; el de La Paz sigue vendiendo
        t = time.perf_counter()
        venta_be = {"departamento": "BE", "id_cliente": 800001, "id_almacen": 81,
                    "items": [{"id_producto": 5, "cantidad": 1}]}
        r = cliente.post("/api/ventas", json=venta_be, headers=cabecera("vendedor.be"))
        assert r.status_code == 503 and time.perf_counter() - t < 1.5
        assert cliente.post("/api/ventas", json=VENTA_LP, headers=cabecera("vendedor.lp")).status_code == 201
        # el catalogo de Beni se sirve desde otra replica
        c = cliente.get("/api/catalogo?limite=1", headers=cabecera("vendedor.be")).json()
        assert c["replica_de_respaldo"] is True and c["nodo_consultado"] != 6
    finally:
        cliente.post("/api/demo/recuperar", json={"nodo": 6}, headers=adm)
    assert _esperar(lambda: cliente.get("/api/reportes/ventas-departamento", headers=ger).json()["parcial"] is False,
                    60) is not None
