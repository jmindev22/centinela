from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request

from . import intentos, seguridad
from .web import Conexion, ir_a, pagina

router = APIRouter()


@router.get("/entrar")
def formulario(request: Request, conexion: Conexion):
    if seguridad.sesion_valida(request, conexion):
        return ir_a("/")
    return pagina(request, "entrar.html")


@router.post("/entrar", dependencies=[Depends(seguridad.comprobar_csrf)])
def entrar(
    request: Request,
    conexion: Conexion,
    usuario: Annotated[str, Form()] = "",
    contrasena: Annotated[str, Form()] = "",
):
    ip = request.client.host
    if minutos := intentos.apuntar(conexion, ip):
        espera = "1 minuto" if minutos == 1 else f"{minutos} minutos"
        return pagina(
            request, "entrar.html", 429, error=f"Demasiados intentos. Vuelve a probar en {espera}."
        )
    cuenta = conexion.execute(
        "SELECT usuario, contrasena, sesion FROM administrador WHERE usuario = %s",
        (usuario.strip(),),
    ).fetchone()
    guardada = cuenta["contrasena"] if cuenta else seguridad.HASH_FALSO
    if not seguridad.contrasena_correcta(contrasena, guardada) or not cuenta:
        return pagina(
            request, "entrar.html", 401, error="El usuario o la contraseña no son correctos."
        )
    intentos.olvidar(conexion, ip)
    request.session.clear()
    request.session["usuario"] = cuenta["usuario"]
    request.session["sesion"] = str(cuenta["sesion"])
    return ir_a("/")


@router.post("/salir", dependencies=[Depends(seguridad.comprobar_csrf)])
def salir(request: Request):
    request.session.clear()
    return ir_a("/entrar")
