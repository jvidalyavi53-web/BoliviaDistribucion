"""Configuracion de la API, leida del .env de la raiz del proyecto y de variables de entorno."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[3]
load_dotenv(RAIZ / ".env")


def _lista(valor: str) -> list[str]:
    return [x.strip() for x in valor.split(",") if x.strip()]


@dataclass(frozen=True)
class Config:
    # "localhost:544{n}" en desarrollo (puertos publicados); "nodo{n}:5432" dentro de Docker
    patron_nodo: str = os.environ.get("BD_PATRON_NODO", "localhost:544{n}")
    clave_app_rw: str = os.environ.get("CLAVE_APP_RW", "")
    jwt_secreto: str = os.environ.get("JWT_SECRETO", "")
    jwt_minutos: int = int(os.environ.get("JWT_MINUTOS", "480"))
    origenes_cors: list[str] = field(default_factory=lambda: _lista(os.environ.get("API_ORIGENES_CORS", "http://localhost:3000")))
    modo_demo: bool = os.environ.get("MODO_DEMO", "false").lower() == "true"
    archivo_usuarios: Path = Path(os.environ.get("API_USUARIOS", str(RAIZ / "api" / "usuarios.json")))
    limite_por_minuto: int = int(os.environ.get("API_LIMITE_MINUTO", "300"))
    limite_login_por_minuto: int = int(os.environ.get("API_LIMITE_LOGIN_MINUTO", "10"))

    def host_puerto(self, n: int) -> tuple[str, int]:
        host, puerto = self.patron_nodo.format(n=n).rsplit(":", 1)
        return host, int(puerto)


config = Config()
if len(config.jwt_secreto) < 32:
    raise RuntimeError("JWT_SECRETO debe tener al menos 32 caracteres (ver .env.example)")
