from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request

from . import seguridad
from .web import Conexion, ir_a, pagina

router = APIRouter()


@router.get("/entrar")
def formulario(request: Request):
    if "usuario" in request.session:
        return ir_a("/")
    return pagina(request, "entrar.html")


@router.post("/entrar", dependencies=[Depends(seguridad.comprobar_csrf)])
def entrar(
    request: Request,
    conexion: Conexion,
    usuario: Annotated[str, Form()] = "",
    contrasena: Annotated[str, Form()] = "",
):
    cuenta = conexion.execute(
        "SELECT usuario, contrasena FROM administrador WHERE usuario = %s",
        (usuario.strip(),),
    ).fetchone()
    guardada = cuenta["contrasena"] if cuenta else seguridad.HASH_FALSO
    if not seguridad.contrasena_correcta(contrasena, guardada) or not cuenta:
        return pagina(
            request, "entrar.html", 401, error="El usuario o la contraseña no son correctos."
        )
    request.session.clear()
    request.session["usuario"] = cuenta["usuario"]
    return ir_a("/")


@router.post("/salir", dependencies=[Depends(seguridad.comprobar_csrf)])
def salir(request: Request):
    request.session.clear()
    return ir_a("/entrar")
