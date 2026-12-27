import hashlib
import hmac
import secrets
from typing import Annotated

from fastapi import Form, HTTPException, Request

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


def exigir_sesion(request: Request):
    if "usuario" not in request.session:
        raise SinSesion


def codigo_csrf(request):
    return request.session.setdefault("csrf", secrets.token_urlsafe(32))


def comprobar_csrf(request: Request, csrf: Annotated[str, Form()] = ""):
    esperado = request.session.get("csrf", "")
    if not esperado or not hmac.compare_digest(csrf.encode(), esperado.encode()):
        raise HTTPException(400, "El formulario ha caducado. Vuelve atrás y recarga la página.")
