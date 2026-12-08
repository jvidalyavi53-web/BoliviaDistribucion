from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status

from ..modelos.esquemas import Departamento, VentaNueva
from ..nucleo.seguridad import Usuario, UsuarioActual, requiere, verificar_departamento
from ..nucleo.topologia import depto_de_venta
from ..servicios import ventas
from .comun import departamento_de_trabajo, no_encontrado

router = APIRouter(prefix="/api/ventas", tags=["Ventas (operacion local)"])
Vendedores = Annotated[Usuario, Depends(requiere("admin", "jefe_sucursal", "vendedor"))]


@router.post("", status_code=status.HTTP_201_CREATED,
             summary="Registra una venta en el nodo de su departamento (a credito: 2PC con La Paz)")
def registrar(v: VentaNueva, u: Vendedores):
    verificar_departamento(u, v.departamento)
    return ventas.registrar(u, v)


@router.get("", summary="Ventas recientes de un departamento")
def listar(u: UsuarioActual,
           departamento: Departamento | None = None,
           estado: Literal["REGISTRADA", "PENDIENTE_VALIDACION_CREDITO", "RECHAZADA_CREDITO"] | None = None,
           limite: Annotated[int, Query(ge=1, le=200)] = 30):
    return ventas.listar(departamento_de_trabajo(u, departamento), estado, limite)


@router.get("/{id_venta}", summary="Una venta con su detalle (se ubica por su identificador)")
def obtener(id_venta: int, u: UsuarioActual):
    depto = depto_de_venta(id_venta)
    if depto is None:
        raise no_encontrado("Venta")
    verificar_departamento(u, depto)
    r = ventas.obtener(id_venta)
    if r is None:
        raise no_encontrado("Venta")
    return r
