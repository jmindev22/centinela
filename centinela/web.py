from pathlib import Path
from typing import Annotated

from fastapi import Depends
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from psycopg import Connection

from . import dibujo, seguridad, validacion
from .db import get_db

Conexion = Annotated[Connection, Depends(get_db)]

plantillas = Jinja2Templates(
    directory=Path(__file__).parent / "plantillas",
    context_processors=[lambda request: {"csrf": seguridad.codigo_csrf(request)}],
)
plantillas.env.globals.update(TIPOS=validacion.TIPOS, ARCOS=dibujo.ARCOS)
plantillas.env.filters["nivel"] = dibujo.nivel
plantillas.env.filters["hora"] = lambda momento: momento.astimezone().strftime("%H:%M:%S")
plantillas.env.filters["hora_corta"] = lambda momento: momento.astimezone().strftime("%H:%M")


def pagina(request, plantilla, estado=200, **datos):
    return plantillas.TemplateResponse(request, plantilla, datos, status_code=estado)


def ir_a(ruta):
    # 303: el navegador pide la página nueva con GET y no repite el formulario.
    return RedirectResponse(ruta, status_code=303)
