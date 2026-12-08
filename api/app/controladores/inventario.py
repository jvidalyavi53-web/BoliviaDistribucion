from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from ..modelos.esquemas import Departamento
from ..nucleo.seguridad import UsuarioActual, verificar_departamento
from ..servicios import inventario
from .comun import departamento_de_trabajo, depto_de_almacen_valido

router = APIRouter(prefix="/api", tags=["Almacenes e inventario (fragmentacion derivada)"])


@router.get("/almacenes", summary="Almacenes de un departamento con resumen de stock")
def almacenes(u: UsuarioActual, departamento: Departamento | None = None):
    return inventario.almacenes(departamento_de_trabajo(u, departamento))


@router.get("/inventario/{id_almacen}", summary="Inventario de un almacen (consultado en el nodo dueno)")
def de_almacen(id_almacen: int, u: UsuarioActual,
               buscar: Annotated[str | None, Query(max_length=60)] = None,
               bajo_minimo: bool = False,
               limite: Annotated[int, Query(ge=1, le=200)] = 50,
               desde: Annotated[int, Query(ge=0, le=10_000)] = 0):
    verificar_departamento(u, depto_de_almacen_valido(id_almacen))
    return inventario.inventario(id_almacen, buscar, bajo_minimo, limite, desde)
