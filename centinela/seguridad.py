import hashlib
import hmac
import secrets
from typing import Annotated

from fastapi import Depends, Form, HTTPException, Request
from psycopg import Connection

from .db import get_db

# Coste de scrypt: usa unos 16 MB de memoria por intento.
SCRYPT = {"n": 2**14, "r": 8, "p": 1}


class SinSesion(Exception):
    """Hay que iniciar sesión para ver la página."""


def crear_hash(contrasena):
    sal = secrets.token_bytes(16)
    return f"{sal.hex()}${hashlib.scrypt(contrasena.encode(), salt=sal, **SCRYPT).hex()}"


def contrasena_correcta(contrasena, guardada):
    sal, esperado = guardada.split("$")
    calculado = hashlib.scrypt(contrasena.encode(), salt=bytes.fromhex(sal), **SCRYPT)
    return hmac.compare_digest(calculado, bytes.fromhex(esperado))


# Se comprueba cuando el usuario no existe, para tardar lo mismo que si existiera.
HASH_FALSO = crear_hash(secrets.token_hex(16))


def sesion_valida(request, conexion):
    """La sesión deja de valer si después se ha cambiado la contraseña."""
    if "sesion" not in request.session:
        return False
    cuenta = conexion.execute("SELECT sesion FROM administrador").fetchone()
    return cuenta is not None and str(cuenta["sesion"]) == request.session["sesion"]


def exigir_sesion(request: Request, conexion: Annotated[Connection, Depends(get_db)]):
    if not sesion_valida(request, conexion):
        request.session.clear()
        raise SinSesion


def codigo_csrf(request):
    return request.session.setdefault("csrf", secrets.token_urlsafe(32))


def comprobar_csrf(request: Request, csrf: Annotated[str, Form()] = ""):
    esperado = request.session.get("csrf", "")
    if not esperado or not hmac.compare_digest(csrf.encode(), esperado.encode()):
        raise HTTPException(400, "El formulario ha caducado. Vuelve atrás y recarga la página.")
