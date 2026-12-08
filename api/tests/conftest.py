"""Pruebas de integracion de la API contra el cluster real de 6 nodos (make arriba + make datos).
Ejecutar desde la carpeta api:  python -m pytest -v"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from app.main import app  # noqa: E402

# Cada usuario tiene su propia clave (api/crear_usuarios.py); el archivo no esta en el repositorio
ARCHIVO_CLAVES = Path(os.environ.get("API_CREDENCIALES", str(Path(__file__).resolve().parents[1] / "credenciales.json")))
CLAVES: dict[str, str] = json.loads(ARCHIVO_CLAVES.read_text(encoding="utf-8")) if ARCHIVO_CLAVES.exists() else {}


@pytest.fixture(scope="session")
def cliente() -> TestClient:
    return TestClient(app)


_tokens: dict[str, str] = {}


@pytest.fixture(scope="session")
def cabecera(cliente):
    """cabecera('vendedor.lp') -> {'Authorization': 'Bearer ...'} (un login por usuario y sesion)."""
    def _cab(usuario: str) -> dict[str, str]:
        if usuario not in _tokens:
            r = cliente.post("/api/auth/login", json={"usuario": usuario, "clave": CLAVES.get(usuario, "")})
            assert r.status_code == 200, r.text
            _tokens[usuario] = r.json()["token"]
        return {"Authorization": f"Bearer {_tokens[usuario]}"}
    return _cab
