"""Cabeceras de seguridad y limite de tasa (ventana deslizante en memoria, por IP)."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from .config import config


class LimiteTasa:
    def __init__(self):
        self._eventos: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def permitir(self, clave: str, limite: int, ventana: float = 60.0) -> bool:
        ahora = time.monotonic()
        with self._lock:
            cola = self._eventos[clave]
            while cola and cola[0] <= ahora - ventana:
                cola.popleft()
            if len(cola) >= limite:
                return False
            cola.append(ahora)
            return True

    def agotado(self, clave: str, limite: int, ventana: float = 60.0) -> bool:
        """True si ya hay `limite` eventos en la ventana (no registra uno nuevo)."""
        ahora = time.monotonic()
        with self._lock:
            cola = self._eventos[clave]
            while cola and cola[0] <= ahora - ventana:
                cola.popleft()
            return len(cola) >= limite

    def registrar(self, clave: str) -> None:
        with self._lock:
            self._eventos[clave].append(time.monotonic())


limitador = LimiteTasa()


class Seguridad(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        ip = request.client.host if request.client else "desconocida"
        es_login = request.url.path == "/api/auth/login" and request.method == "POST"
        if es_login:
            # Solo los intentos FALLIDOS cuentan: tras `limite` claves equivocadas en un minuto desde
            # una IP, se bloquea; los inicios de sesion correctos (varias personas en la misma red,
            # cambios de usuario en la demostracion) no gastan intentos.
            if limitador.agotado(f"login:{ip}", config.limite_login_por_minuto):
                return JSONResponse(status_code=429, content={"detail": "Demasiados intentos; espere un minuto"})
        elif not limitador.permitir(f"api:{ip}", config.limite_por_minuto):
            return JSONResponse(status_code=429, content={"detail": "Demasiadas solicitudes"})
        respuesta = await call_next(request)
        if es_login and respuesta.status_code == 401:
            limitador.registrar(f"login:{ip}")
        h = respuesta.headers
        h["X-Content-Type-Options"] = "nosniff"
        h["X-Frame-Options"] = "DENY"
        h["Referrer-Policy"] = "no-referrer"
        h["Cache-Control"] = "no-store"
        if not request.url.path.startswith("/api/docs"):
            h["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        return respuesta
