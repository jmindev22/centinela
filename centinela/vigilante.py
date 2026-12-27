import asyncio
import logging
import time
from datetime import datetime, timezone

import psycopg

from . import db
from .comprobaciones import comprobar

CADA = 60  # segundos
A_LA_VEZ = 50

registro = logging.getLogger("uvicorn.error")
turno = asyncio.Lock()


def leer_servicios():
    with db.conectar() as conexion:
        return conexion.execute("SELECT * FROM servicios WHERE NOT pausado").fetchall()


def guardar(filas):
    with db.conectar() as conexion, conexion.cursor() as cursor:
        # El SELECT evita un error si el servicio se borró durante la ronda.
        cursor.executemany(
            "INSERT INTO comprobaciones (servicio_id, momento, estado, detalle, ms)"
            " SELECT id, %s, %s, %s, %s FROM servicios WHERE id = %s FOR KEY SHARE",
            filas,
        )


async def ronda():
    """Comprueba a la vez todos los servicios que no están en pausa."""
    limite = asyncio.Semaphore(A_LA_VEZ)

    async def una(servicio):
        async with limite:
            momento = datetime.now(timezone.utc)
            resultado = await comprobar(servicio)
        return momento, resultado.estado, resultado.detalle, resultado.ms, servicio["id"]

    async with turno:
        # psycopg espera a la base: va en otro hilo para no parar lo demás.
        servicios = await asyncio.to_thread(leer_servicios)
        filas = await asyncio.gather(*(una(servicio) for servicio in servicios))
        await asyncio.to_thread(guardar, filas)


async def vigilar():
    while True:
        inicio = time.monotonic()
        try:
            await ronda()
        except psycopg.Error as error:
            registro.error("La ronda no se ha podido guardar: %s", error)
        await asyncio.sleep(max(1, CADA - (time.monotonic() - inicio)))
