"""API de BoliviaDistribucion (FastAPI, estructura MVC).

  modelos/      validacion de entradas y salidas (Pydantic)
  servicios/    logica de negocio y acceso a los nodos (SQL parametrizado, rol app_rw)
  controladores/ rutas HTTP, autenticacion y autorizacion por rol y departamento

Ejecutar (desde la carpeta api):  uvicorn app.main:app --port 8000
Documentacion interactiva:        http://localhost:8000/api/docs
"""
from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .controladores import auth, catalogo, clientes, inventario, reportes, sistema, traspasos, ventas
from .nucleo import errores
from .nucleo.config import config
from .nucleo.middleware import Seguridad

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(
    title="API BoliviaDistribucion",
    version="1.0.0",
    description="Sistema de gestion de base de datos distribuida de 6 nodos (empresa ficticia de logistica). "
                "Proyecto academico INF212 Bases de Datos II, UAGRM - FICCT.",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
app.add_middleware(Seguridad)
app.add_middleware(CORSMiddleware, allow_origins=config.origenes_cors, allow_credentials=False,
                   allow_methods=["GET", "POST", "PUT"], allow_headers=["Authorization", "Content-Type"])
errores.registrar(app)
for modulo in (auth, sistema, catalogo, ventas, inventario, clientes, traspasos, reportes):
    app.include_router(modulo.router)
