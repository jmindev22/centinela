import asyncio
import os
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.middleware.sessions import SessionMiddleware
from starlette.staticfiles import StaticFiles

from . import caidas, servicios, sesion, vigilante
from .seguridad import SinSesion
from .web import ir_a, pagina

load_dotenv()



@asynccontextmanager
async def vigilar_mientras_este_abierto(app):
    tarea = asyncio.create_task(vigilante.vigilar())
    yield
    tarea.cancel()
    with suppress(asyncio.CancelledError):
        await tarea


app = FastAPI(title="Centinela", openapi_url=None, lifespan=vigilar_mientras_este_abierto)
app.add_middleware(
    SessionMiddleware,
    secret_key=os.environ["SECRET_KEY"],
    session_cookie="centinela",
    max_age=8 * 60 * 60,
    same_site="lax",
)
app.mount("/estatico", StaticFiles(directory=Path(__file__).parent / "estatico"))
app.include_router(sesion.router)
app.include_router(servicios.router)
app.include_router(caidas.router)


@app.middleware("http")
async def cabeceras(request: Request, siguiente):
    respuesta = await siguiente(request)
    # Solo se cargan archivos propios y nadie puede meter la página en un marco.
    respuesta.headers["Content-Security-Policy"] = (
        "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    )
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    respuesta.headers["Referrer-Policy"] = "same-origin"
    return respuesta


@app.exception_handler(SinSesion)
def pedir_sesion(request: Request, error: SinSesion):
    return ir_a("/entrar")


@app.exception_handler(HTTPException)
def mostrar_error(request: Request, error: HTTPException):
    mensaje = error.detail if error.detail != "Not Found" else "Esta página no existe."
    return pagina(request, "error.html", error.status_code, mensaje=mensaje)


@app.exception_handler(RequestValidationError)
def direccion_incorrecta(request: Request, error: RequestValidationError):
    return pagina(request, "error.html", 404, mensaje="Esta página no existe.")


@app.exception_handler(psycopg.OperationalError)
def sin_base_de_datos(request: Request, error: psycopg.OperationalError):
    return pagina(request, "error.html", 503, mensaje="No hay conexión con la base de datos.")
