"""Utilidades compartidas por los controladores."""
from __future__ import annotations

from fastapi import HTTPException, status

from ..nucleo.seguridad import Usuario, verificar_departamento
from ..nucleo.topologia import NODO_DE_DEPTO, depto_de_almacen


def departamento_de_trabajo(u: Usuario, departamento: str | None) -> str:
    """Departamento pedido; por defecto el del usuario (o La Paz para roles nacionales)."""
    depto = departamento or u.departamento or "LP"
    verificar_departamento(u, depto)
    return depto


def nodo_preferido(u: Usuario) -> int:
    return NODO_DE_DEPTO.get(u.departamento or "", 1)


def depto_de_almacen_valido(id_almacen: int) -> str:
    depto = depto_de_almacen(id_almacen)
    if depto is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Almacen inexistente (id = numero_depto * 10 + 1 o 2)")
    return depto


def no_encontrado(que: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"{que} no encontrado")
