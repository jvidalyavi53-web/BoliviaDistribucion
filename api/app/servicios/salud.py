"""Salud del SGBDD: se consulta cada nodo EN PARALELO (un nodo caido no retrasa el panel)
y se adjunta la vista del detector de fallos y sus ultimas transiciones."""
from __future__ import annotations

import time

from ..nucleo.bd import conexion, en_paralelo, fila, nodos_caidos, primer_nodo_disponible
from ..nucleo.topologia import NODOS


def _estado(n: int) -> dict:
    t = time.perf_counter()
    with conexion(n, verificar=False) as c:
        e = fila(c, "SELECT estado_nodo() AS e")["e"]
    e.pop("detector_fallos", None)
    return {"latencia_ms": round((time.perf_counter() - t) * 1000, 1), **e}


def estado_general() -> dict:
    res = en_paralelo(_estado, list(NODOS))
    nodos = []
    for n, r in res.items():
        base = {"nodo": n, "sede": NODOS[n]["sede"], "departamentos": NODOS[n]["deptos"]}
        if isinstance(r, Exception):
            nodos.append({**base, "disponible": False, "error": "No responde"})
        else:
            nodos.append({**base, "disponible": True, **r})
    detector, historial = [], []
    try:
        with conexion(primer_nodo_disponible([1])) as c:
            detector = fila(c, "SELECT estado_red_json() AS d")["d"]
            historial = c.execute("""SELECT id_nodo, disponible, detectado_en FROM historial_red
                                      ORDER BY id_evento DESC LIMIT 20""").fetchall()
    except Exception:
        pass
    huellas = {x.get("huella_catalogo") for x in nodos if x["disponible"]}
    return {"nodos": nodos, "disponibles": sum(x["disponible"] for x in nodos),
            "catalogo_convergente": len(huellas) == 1,
            "detector_fallos": {"caidos": sorted(nodos_caidos(forzar=True)), "vista": detector,
                                "transiciones_recientes": historial}}
