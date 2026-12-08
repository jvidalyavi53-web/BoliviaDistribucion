from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from ..modelos.esquemas import Recuperacion, SimulacionCaida
from ..nucleo.config import config
from ..nucleo.seguridad import Usuario, UsuarioActual, requiere
from ..nucleo.topologia import NODOS
from ..servicios import demo, salud

router = APIRouter(prefix="/api", tags=["Salud y modo demostracion"])
Admin = Annotated[Usuario, Depends(requiere("admin"))]


@router.get("/ping", summary="Prueba de vida de la API (sin autenticacion, sin datos)")
def ping():
    return {"estado": "ok"}


@router.get("/salud", summary="Estado de los 6 nodos, replicacion y detector de fallos")
def estado(_: UsuarioActual):
    return salud.estado_general()


def _demo_habilitado() -> None:
    if not config.modo_demo:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")


@router.get("/demo/contenedores", summary="Estado de los contenedores (solo modo demostracion)")
def contenedores(_: Admin):
    _demo_habilitado()
    return [demo.estado_contenedor(n) for n in NODOS]


@router.post("/demo/caida", summary="Simula la caida de un nodo: stop, pause o aislamiento de red")
def caida(s: SimulacionCaida, _: Admin):
    _demo_habilitado()
    return demo.caida(s.nodo, s.modo)


@router.post("/demo/recuperar", summary="Recupera un nodo (o todos)")
def recuperar(r: Recuperacion, _: Admin):
    _demo_habilitado()
    return [demo.recuperar(n) for n in ([r.nodo] if r.nodo else list(NODOS))]
