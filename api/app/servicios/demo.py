"""Modo demostracion: simula la caida y la recuperacion de un nodo controlando su contenedor.

Solo existe con MODO_DEMO=true y solo para el rol admin. Los argumentos se validan en el
modelo (nodo 1..6, modo de una lista cerrada) y se pasan a docker como lista (sin shell)."""
from __future__ import annotations

import subprocess

from ..nucleo.bd import nodos_caidos

RED = "bd_red_wan"


def _docker(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=60)


def estado_contenedor(n: int) -> dict:
    r = _docker("inspect", f"bd_nodo{n}", "--format",
                "{{.State.Status}}|{{.State.Paused}}|{{json .NetworkSettings.Networks}}")
    if r.returncode != 0:
        return {"nodo": n, "estado": "inexistente", "pausado": False, "en_red": False}
    estado, pausado, redes = r.stdout.strip().split("|", 2)
    return {"nodo": n, "estado": estado, "pausado": pausado == "true", "en_red": RED in redes}


def caida(n: int, modo: str) -> dict:
    if modo == "stop":
        r = _docker("stop", "-t", "5", f"bd_nodo{n}")
    elif modo == "pause":
        r = _docker("pause", f"bd_nodo{n}")
    else:
        r = _docker("network", "disconnect", RED, f"bd_nodo{n}")
    return {"nodo": n, "modo": modo, "ok": r.returncode == 0, "contenedor": estado_contenedor(n)}


def recuperar(n: int) -> dict:
    e = estado_contenedor(n)
    hecho = []
    if e["pausado"]:
        _docker("unpause", f"bd_nodo{n}")
        hecho.append("reanudado")
    elif e["estado"] in ("exited", "created"):
        _docker("start", f"bd_nodo{n}")
        hecho.append("iniciado")
    if not e["en_red"]:
        _docker("network", "connect", "--ip", f"172.30.0.1{n}", "--alias", f"nodo{n}", RED, f"bd_nodo{n}")
        hecho.append("reconectado a la red")
    nodos_caidos(forzar=True)
    return {"nodo": n, "acciones": hecho, "contenedor": estado_contenedor(n)}
