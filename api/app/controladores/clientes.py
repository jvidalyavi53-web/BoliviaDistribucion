from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from ..modelos.esquemas import Departamento
from ..nucleo.seguridad import ROLES_FINANCIEROS, Usuario, UsuarioActual, requiere
from ..servicios import clientes
from .comun import departamento_de_trabajo, no_encontrado

router = APIRouter(prefix="/api/clientes", tags=["Clientes (fragmentacion vertical)"])
Financieros = Annotated[Usuario, Depends(requiere(*ROLES_FINANCIEROS))]


@router.get("", summary="Datos generales (FC1) de los clientes de un departamento")
def listar(u: UsuarioActual, departamento: Departamento | None = None,
           buscar: Annotated[str | None, Query(max_length=60)] = None,
           limite: Annotated[int, Query(ge=1, le=200)] = 50,
           desde: Annotated[int, Query(ge=0, le=100_000)] = 0):
    return clientes.listar(departamento_de_trabajo(u, departamento), buscar, limite, desde)


@router.get("/{id_cliente}/ficha", summary="Ficha completa FC1 + FC2 (solo gerencia y auditoria; queda en bitacora)")
def ficha(id_cliente: int, u: Financieros):
    r = clientes.ficha_completa(u, id_cliente)
    if r is None:
        raise no_encontrado("Cliente")
    return r
