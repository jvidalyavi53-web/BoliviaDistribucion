from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status

from ..modelos.esquemas import TraspasoNuevo
from ..nucleo.seguridad import Usuario, UsuarioActual, requiere, verificar_departamento
from ..nucleo.topologia import NODO_DE_DEPTO, NODOS
from ..servicios import traspasos
from .comun import depto_de_almacen_valido, no_encontrado

router = APIRouter(prefix="/api/traspasos", tags=["Traspasos (2PC)"])
Autorizados = Annotated[Usuario, Depends(requiere("admin", "gerente_nacional", "jefe_sucursal"))]


@router.post("", status_code=status.HTTP_201_CREATED,
             summary="Traspaso entre almacenes de distintos departamentos con 2PC (coordina el nodo origen)")
def crear(t: TraspasoNuevo, u: Autorizados):
    verificar_departamento(u, depto_de_almacen_valido(t.almacen_origen))
    depto_de_almacen_valido(t.almacen_destino)
    return traspasos.crear(t)


@router.get("", summary="Traspasos recientes (bitacoras de los coordinadores)")
def listar(u: UsuarioActual, limite: Annotated[int, Query(ge=1, le=200)] = 30):
    nodos = list(NODOS) if u.nacional else [NODO_DE_DEPTO[u.departamento]]
    return traspasos.listar(nodos, limite)


@router.get("/{nodo}/{id_traspaso}", summary="Un traspaso y los eventos de su protocolo 2PC")
def obtener(nodo: Annotated[int, Path(ge=1, le=6)], id_traspaso: int, u: UsuarioActual):
    if not u.nacional and NODO_DE_DEPTO[u.departamento] != nodo:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Solo puede consultar los traspasos de su sede")
    r = traspasos.obtener(nodo, id_traspaso)
    if r is None:
        raise no_encontrado("Traspaso")
    return r
