"""Modelos de entrada y salida (capa Modelo del patron MVC).

Toda entrada se valida aqui antes de llegar a la base de datos; extra="forbid" rechaza
campos no previstos (evita la asignacion masiva de atributos)."""
from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Departamento = Literal["LP", "SC", "CB", "TJ", "CH", "OR", "PO", "BE", "PA"]


class Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Credenciales(Estricto):
    usuario: str = Field(min_length=3, max_length=40, pattern=r"^[a-z0-9._]+$")
    clave: str = Field(min_length=6, max_length=72)


class UsuarioSalida(BaseModel):
    usuario: str
    nombre: str
    rol: str
    departamento: str | None
    id_empleado: int


class Token(BaseModel):
    token: str
    tipo: str = "Bearer"
    expira_en_seg: int
    usuario: UsuarioSalida


class ItemVenta(Estricto):
    id_producto: int = Field(ge=1, le=999_999)
    cantidad: int = Field(ge=1, le=10_000)


class VentaNueva(Estricto):
    departamento: Departamento
    id_cliente: int = Field(ge=100_001, le=999_999)
    id_almacen: int = Field(ge=11, le=92)
    items: list[ItemVenta] = Field(min_length=1, max_length=9)
    tipo_pago: Literal["CONTADO", "CREDITO"] = "CONTADO"

    @model_validator(mode="after")
    def productos_distintos(self):
        ids = [i.id_producto for i in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("Cada producto debe aparecer una sola vez en la venta")
        return self


class TraspasoNuevo(Estricto):
    almacen_origen: int = Field(ge=11, le=92)
    almacen_destino: int = Field(ge=11, le=92)
    id_producto: int = Field(ge=1, le=999_999)
    cantidad: int = Field(ge=1, le=100_000)

    @model_validator(mode="after")
    def distintos(self):
        if self.almacen_origen == self.almacen_destino:
            raise ValueError("El almacen origen y el destino deben ser distintos")
        return self


class CambioPrecio(Estricto):
    precio_unitario: Decimal = Field(ge=0, le=1_000_000, max_digits=12, decimal_places=2)


class SimulacionCaida(Estricto):
    nodo: int = Field(ge=1, le=6)
    modo: Literal["stop", "pause", "red"] = "stop"


class Recuperacion(Estricto):
    nodo: int | None = Field(default=None, ge=1, le=6)
