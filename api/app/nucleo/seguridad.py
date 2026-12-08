"""Autenticacion (JWT HS256 emitido por la API) y autorizacion por rol y departamento.

Usuarios en api/usuarios.json: cada uno con su propia clave aleatoria, guardada solo como hash
bcrypt (api/crear_usuarios.py; el archivo no se sube al repositorio). Roles:
  admin            todo, incluido el modo demostracion (simular caidas de nodos)
  gerente_nacional consultas nacionales y datos financieros (FC2) de todos los clientes
  auditor          solo lectura nacional, financiera y de auditoria
  jefe_sucursal    lectura y escritura de SU departamento; traspasos desde sus almacenes
  vendedor         registra ventas y consulta inventario de SU departamento
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from typing import Annotated

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import config

ROLES = ("admin", "gerente_nacional", "auditor", "jefe_sucursal", "vendedor")
ROLES_NACIONALES = ("admin", "gerente_nacional", "auditor")
ROLES_FINANCIEROS = ("admin", "gerente_nacional", "auditor")
_bearer = HTTPBearer(auto_error=False, description="Token JWT obtenido en /api/auth/login")
# hash valido de una clave aleatoria: iguala el tiempo de respuesta cuando el usuario no existe
_HASH_FICTICIO = bcrypt.hashpw(b"usuario-inexistente", bcrypt.gensalt()).decode()


@dataclass(frozen=True)
class Usuario:
    usuario: str
    nombre: str
    rol: str
    departamento: str | None
    id_empleado: int

    @property
    def nacional(self) -> bool:
        return self.rol in ROLES_NACIONALES


def cargar_usuarios() -> dict[str, dict]:
    if not config.archivo_usuarios.exists():
        return {}
    return {u["usuario"]: u for u in json.loads(config.archivo_usuarios.read_text(encoding="utf-8"))}


def autenticar(usuario: str, clave: str) -> Usuario | None:
    datos = cargar_usuarios().get(usuario)
    hash_ = (datos or {}).get("hash", _HASH_FICTICIO)
    valido = bcrypt.checkpw(clave.encode()[:72], hash_.encode())
    if not datos or not valido:
        return None
    return Usuario(datos["usuario"], datos["nombre"], datos["rol"], datos.get("departamento"), datos["id_empleado"])


def emitir_token(u: Usuario) -> tuple[str, int]:
    ahora = dt.datetime.now(dt.timezone.utc)
    segundos = config.jwt_minutos * 60
    carga = {"sub": u.usuario, "rol": u.rol, "dep": u.departamento, "emp": u.id_empleado, "nom": u.nombre,
             "iat": ahora, "exp": ahora + dt.timedelta(seconds=segundos), "iss": "api-boliviadistribucion"}
    return jwt.encode(carga, config.jwt_secreto, algorithm="HS256"), segundos


def _no_autorizado(msg: str = "Credenciales invalidas o vencidas") -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, msg, headers={"WWW-Authenticate": "Bearer"})


def usuario_actual(cred: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> Usuario:
    if cred is None or cred.scheme.lower() != "bearer":
        raise _no_autorizado("Falta el token de acceso")
    try:
        c = jwt.decode(cred.credentials, config.jwt_secreto, algorithms=["HS256"], issuer="api-boliviadistribucion",
                       options={"require": ["exp", "sub", "rol"]})
    except jwt.PyJWTError:
        raise _no_autorizado()
    if c["rol"] not in ROLES or c["sub"] not in cargar_usuarios():
        raise _no_autorizado()
    return Usuario(c["sub"], c.get("nom", c["sub"]), c["rol"], c.get("dep"), int(c.get("emp", 0)))


UsuarioActual = Annotated[Usuario, Depends(usuario_actual)]


def requiere(*roles: str):
    def dependencia(u: UsuarioActual) -> Usuario:
        if u.rol not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Su rol no permite esta operacion")
        return u
    return dependencia


def verificar_departamento(u: Usuario, depto: str) -> None:
    """Un jefe de sucursal o vendedor solo opera sobre su propio departamento."""
    if not u.nacional and u.departamento != depto:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Solo puede operar sobre su propio departamento")
