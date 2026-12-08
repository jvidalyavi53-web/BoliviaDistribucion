from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from ..modelos.esquemas import Departamento
from ..nucleo.seguridad import ROLES_FINANCIEROS, ROLES_NACIONALES, Usuario, requiere
from ..servicios import clientes, consultas

router = APIRouter(prefix="/api/reportes", tags=["Consultas nacionales (transparencia)"])
Nacionales = Annotated[Usuario, Depends(requiere(*ROLES_NACIONALES))]
Financieros = Annotated[Usuario, Depends(requiere(*ROLES_FINANCIEROS))]


@router.get("/ventas-departamento", summary="Ventas por departamento de los 6 nodos (parcial explicito si falta un nodo)")
def ventas_departamento(_: Nacionales):
    return consultas.reporte_ventas()


@router.get("/stock-nacional", summary="Stock total por producto en los 18 almacenes (estricto)")
def stock_nacional(_: Nacionales,
                   buscar: Annotated[str | None, Query(max_length=60)] = None,
                   bajo_minimo: bool = False,
                   limite: Annotated[int, Query(ge=1, le=200)] = 50):
    return consultas.stock_nacional(buscar, bajo_minimo, limite)


@router.get("/stock-producto/{id_producto}", summary="Stock de un producto en cada almacen del pais (estricto)")
def stock_producto(id_producto: int, _: Nacionales):
    return consultas.stock_producto_por_almacen(id_producto)


@router.get("/credito", summary="JOIN distribuido: ventas a credito de un departamento con su riesgo financiero (N1)")
def credito(u: Financieros, departamento: Departamento = "TJ",
            limite: Annotated[int, Query(ge=1, le=100)] = 20):
    return clientes.credito_por_departamento(u, departamento, limite)
