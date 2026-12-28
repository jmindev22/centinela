from datetime import datetime, timezone
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, Form, HTTPException, Request

from . import caidas, historial, vigilante
from .seguridad import comprobar_csrf, exigir_sesion
from .validacion import validar
from .web import Conexion, ir_a, pagina

router = APIRouter(dependencies=[Depends(exigir_sesion)])
csrf = [Depends(comprobar_csrf)]

NOMBRE_REPETIDO = "Ya hay un servicio con ese nombre."


def leer_formulario(
    nombre: Annotated[str, Form()] = "",
    tipo: Annotated[str, Form()] = "",
    destino: Annotated[str, Form()] = "",
    puerto: Annotated[str, Form()] = "",
    prioridad: Annotated[str, Form()] = "3",
):
    datos, errores = validar(nombre, tipo, destino, puerto, prioridad)
    # Si hay errores, el formulario vuelve con lo que se escribió.
    escrito = {
        "nombre": nombre, "tipo": tipo, "destino": destino, "puerto": puerto,
        "prioridad": datos["prioridad"],
    }
    return datos, errores, escrito


Formulario = Annotated[tuple, Depends(leer_formulario)]


def buscar(servicio_id: int, conexion: Conexion):
    servicio = None
    if 0 < servicio_id < 2**31:
        servicio = conexion.execute(
            "SELECT * FROM servicios WHERE id = %s", (servicio_id,)
        ).fetchone()
    if servicio is None:
        raise HTTPException(404, "Ese servicio no existe.")
    return servicio


Servicio = Annotated[dict, Depends(buscar)]


@router.get("/")
def lista(request: Request, conexion: Conexion):
    servicios = conexion.execute(
        "SELECT s.*, c.momento, c.detalle, c.ms, k.inicio AS caido_desde, k.incidencia,"
        # Un fallo suelto no es una caída hasta que se confirma.
        " CASE WHEN c.estado = 'fallo' AND k.id IS NULL THEN 'dudoso' ELSE c.estado END AS estado"
        " FROM servicios s"
        " LEFT JOIN caidas k ON k.servicio_id = s.id AND k.fin IS NULL"
        " LEFT JOIN LATERAL ("
        "   SELECT * FROM comprobaciones"
        "   WHERE servicio_id = s.id AND momento >= s.cambiado"
        "   ORDER BY momento DESC LIMIT 1"
        " ) c ON true ORDER BY lower(s.nombre)"
    ).fetchall()
    historial.añadir_ultimas_24_horas(conexion, servicios)
    titular, explicacion = historial.resumen(servicios)
    momentos = [s["momento"] for s in servicios if s["momento"] and not s["pausado"]]
    return pagina(
        request, "servicios.html",
        servicios=servicios,
        flota=historial.flota(servicios),
        titular=titular,
        explicacion=explicacion,
        ultima=max(momentos, default=None),
    )


@router.post("/comprobar", dependencies=csrf)
async def comprobar_ahora():
    await vigilante.ronda()
    return ir_a("/")


@router.get("/servicios/nuevo")
def nuevo(request: Request):
    return pagina(request, "formulario.html", titulo="Añadir servicio", servicio={})


@router.post("/servicios/nuevo", dependencies=csrf)
def crear(request: Request, conexion: Conexion, formulario: Formulario):
    datos, errores, escrito = formulario
    if not errores:
        try:
            conexion.execute(
                "INSERT INTO servicios (nombre, tipo, destino, puerto, prioridad)"
                " VALUES (%(nombre)s, %(tipo)s, %(destino)s, %(puerto)s, %(prioridad)s)",
                datos,
            )
            conexion.commit()
            return ir_a("/")
        except psycopg.errors.UniqueViolation:
            errores = [NOMBRE_REPETIDO]
    return pagina(
        request, "formulario.html", 422,
        titulo="Añadir servicio", servicio=escrito, errores=errores,
    )


@router.get("/servicios/{servicio_id}/editar")
def editar(request: Request, servicio: Servicio):
    return pagina(request, "formulario.html", titulo="Editar servicio", servicio=servicio)


@router.post("/servicios/{servicio_id}/editar", dependencies=csrf)
def guardar(request: Request, conexion: Conexion, servicio: Servicio, formulario: Formulario):
    datos, errores, escrito = formulario
    if not errores:
        try:
            conexion.execute(
                "UPDATE servicios SET nombre = %(nombre)s, tipo = %(tipo)s,"
                " destino = %(destino)s, puerto = %(puerto)s, prioridad = %(prioridad)s,"
                " cambiado = CASE WHEN (tipo, destino, puerto) IS DISTINCT FROM"
                " (%(tipo)s, %(destino)s, %(puerto)s::integer) THEN now() ELSE cambiado END"
                " WHERE id = %(id)s",
                datos | {"id": servicio["id"]},
            )
            if any(datos[campo] != servicio[campo] for campo in ("tipo", "destino", "puerto")):
                caidas.cerrar(conexion, servicio["id"], datetime.now(timezone.utc))
            conexion.commit()
            return ir_a("/")
        except psycopg.errors.UniqueViolation:
            errores = [NOMBRE_REPETIDO]
    return pagina(
        request, "formulario.html", 422,
        titulo="Editar servicio", servicio=escrito, errores=errores,
    )


def cambiar_pausa(conexion, servicio, pausado):
    conexion.execute(
        "UPDATE servicios SET pausado = %s WHERE id = %s", (pausado, servicio["id"])
    )
    if pausado:
        caidas.cerrar(conexion, servicio["id"], datetime.now(timezone.utc))
    conexion.commit()
    return ir_a("/")


@router.post("/servicios/{servicio_id}/pausar", dependencies=csrf)
def pausar(conexion: Conexion, servicio: Servicio):
    return cambiar_pausa(conexion, servicio, True)


@router.post("/servicios/{servicio_id}/reanudar", dependencies=csrf)
def reanudar(conexion: Conexion, servicio: Servicio):
    return cambiar_pausa(conexion, servicio, False)


@router.get("/servicios/{servicio_id}/borrar")
def confirmar_borrado(request: Request, servicio: Servicio):
    return pagina(request, "borrar.html", servicio=servicio)


@router.post("/servicios/{servicio_id}/borrar", dependencies=csrf)
def borrar(conexion: Conexion, servicio: Servicio):
    conexion.execute("DELETE FROM servicios WHERE id = %s", (servicio["id"],))
    conexion.commit()
    return ir_a("/")
