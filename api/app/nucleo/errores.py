"""Traduccion de errores de la base de datos a respuestas HTTP sin detalles internos."""
from __future__ import annotations

import logging

import psycopg
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .bd import ConsultaGlobalNoDisponible, NodoNoDisponible
from .topologia import NODOS

log = logging.getLogger("api")


def registrar(app: FastAPI) -> None:
    @app.exception_handler(ConsultaGlobalNoDisponible)
    async def global_parcial(_: Request, e: ConsultaGlobalNoDisponible):
        sedes = ", ".join(f"{NODOS[n]['sede']} (N{n})" for n in sorted(e.caidos))
        return JSONResponse(status_code=503, content={
            "detail": f"La consulta nacional necesita los 6 nodos y no responde: {sedes}. "
                      "No se devuelven datos incompletos; use el reporte tolerante.",
            "nodos_no_disponibles": sorted(e.caidos)})

    @app.exception_handler(NodoNoDisponible)
    async def nodo_caido(_: Request, e: NodoNoDisponible):
        return JSONResponse(status_code=503, content={
            "detail": f"El nodo {e.nodo} ({NODOS[e.nodo]['sede']}) no esta disponible. "
                      "Las operaciones de las demas sedes siguen funcionando.", "nodo": e.nodo})

    @app.exception_handler(psycopg.errors.CheckViolation)
    async def check(_: Request, e: psycopg.errors.CheckViolation):
        nombre = getattr(e.diag, "constraint_name", "") or ""
        if "stock" in nombre:
            return JSONResponse(status_code=409, content={"detail": "Stock insuficiente en el almacen"})
        return JSONResponse(status_code=422, content={"detail": "Los datos no cumplen las reglas del fragmento"})

    @app.exception_handler(psycopg.errors.RaiseException)
    async def negocio(_: Request, e: psycopg.errors.RaiseException):
        # mensajes propios de los procedimientos (redactados por el proyecto, sin datos internos)
        return JSONResponse(status_code=400, content={"detail": e.diag.message_primary})

    @app.exception_handler(psycopg.errors.InsufficientPrivilege)
    async def privilegio(_: Request, e):
        return JSONResponse(status_code=403, content={"detail": "Operacion no permitida"})

    @app.exception_handler(psycopg.errors.ForeignKeyViolation)
    async def fk(_: Request, e):
        return JSONResponse(status_code=422, content={"detail": "Referencia inexistente (cliente, producto o almacen)"})

    @app.exception_handler(psycopg.errors.LockNotAvailable)
    async def bloqueo(_: Request, e):
        return JSONResponse(status_code=409, content={"detail": "Recurso ocupado por otra transaccion; reintente"})

    @app.exception_handler(psycopg.Error)
    async def generico(request: Request, e: psycopg.Error):
        log.exception("Error de base de datos en %s", request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Error interno de base de datos"})
