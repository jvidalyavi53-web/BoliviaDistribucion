from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from ..modelos.esquemas import Credenciales, Token, UsuarioSalida
from ..nucleo.seguridad import UsuarioActual, autenticar, emitir_token

router = APIRouter(prefix="/api/auth", tags=["Autenticacion"])


@router.post("/login", response_model=Token, summary="Inicia sesion y devuelve un token JWT")
def login(cred: Credenciales) -> Token:
    u = autenticar(cred.usuario, cred.clave)
    if u is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuario o clave incorrectos")
    token, segundos = emitir_token(u)
    return Token(token=token, expira_en_seg=segundos, usuario=UsuarioSalida(**u.__dict__))


@router.get("/yo", response_model=UsuarioSalida, summary="Datos del usuario autenticado")
def yo(u: UsuarioActual) -> UsuarioSalida:
    return UsuarioSalida(**u.__dict__)
