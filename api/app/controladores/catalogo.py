from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from ..modelos.esquemas import CambioPrecio
from ..nucleo.seguridad import Usuario, UsuarioActual, requiere
from ..servicios import catalogo
from .comun import no_encontrado, nodo_preferido

router = APIRouter(prefix="/api/catalogo", tags=["Catalogo (replica total)"])


@router.get("", summary="Productos del catalogo, leidos de la replica de la sede del usuario")
def listar(u: UsuarioActual,
           buscar: Annotated[str | None, Query(max_length=60)] = None,
           categoria: Annotated[str | None, Query(max_length=40)] = None,
           limite: Annotated[int, Query(ge=1, le=200)] = 50,
           desde: Annotated[int, Query(ge=0, le=100_000)] = 0):
    return catalogo.listar(nodo_preferido(u), buscar, categoria, limite, desde)


@router.get("/categorias", summary="Categorias del catalogo")
def categorias(u: UsuarioActual):
    return catalogo.categorias(nodo_preferido(u))


@router.put("/{id_producto}/precio", summary="Cambia un precio en el maestro (La Paz); se replica a los 6 nodos")
def cambiar_precio(id_producto: int, cambio: CambioPrecio,
                   _: Annotated[Usuario, Depends(requiere("admin", "gerente_nacional"))]):
    r = catalogo.cambiar_precio(id_producto, cambio.precio_unitario)
    if r is None:
        raise no_encontrado("Producto")
    return r
