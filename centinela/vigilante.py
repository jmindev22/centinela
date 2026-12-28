import asyncio
import itertools
import logging
import time
from datetime import datetime, timezone

import psycopg

from . import caidas, db, gestor
from .comprobaciones import comprobar

CADA = 60  # segundos
LIMPIAR_CADA = 60  # rondas
A_LA_VEZ = 50

registro = logging.getLogger("uvicorn.error")
turno = asyncio.Lock()


def leer_servicios():
    with db.conectar() as conexion:
        return conexion.execute("SELECT * FROM servicios WHERE NOT pausado").fetchall()


def guardar(filas):
    with db.conectar() as conexion:
        for servicio_id, momento, resultado in filas:
            # Durante la ronda se ha podido borrar, pausar o cambiar el servicio.
            vigente = conexion.execute(
                "SELECT 1 FROM servicios"
                " WHERE id = %s AND NOT pausado AND cambiado <= %s FOR UPDATE",
                (servicio_id, momento),
            ).fetchone()
            if not vigente:
                continue
            conexion.execute(
                "INSERT INTO comprobaciones (servicio_id, momento, estado, detalle, ms)"
                " VALUES (%s, %s, %s, %s, %s)",
                (servicio_id, momento, *resultado),
            )
            caidas.revisar(conexion, servicio_id, momento, resultado.estado, resultado.detalle)


def limpiar():
    with db.conectar() as conexion:
        caidas.borrar_antiguas(conexion)


async def ronda():
    """Comprueba a la vez todos los servicios que no están en pausa."""
    limite = asyncio.Semaphore(A_LA_VEZ)

    async def una(servicio):
        async with limite:
            momento = datetime.now(timezone.utc)
            return servicio["id"], momento, await comprobar(servicio)

    async with turno:
        # psycopg espera a la base: va en otro hilo para no parar lo demás.
        servicios = await asyncio.to_thread(leer_servicios)
        filas = await asyncio.gather(*(una(servicio) for servicio in servicios))
        await asyncio.to_thread(guardar, filas)
    await gestor.avisar()


async def vigilar():
    for numero in itertools.count():
        inicio = time.monotonic()
        try:
            await ronda()
            if numero % LIMPIAR_CADA == 0:
                await asyncio.to_thread(limpiar)
        except psycopg.Error as error:
            registro.error("La ronda no se ha podido guardar: %s", error)
        await asyncio.sleep(max(1, CADA - (time.monotonic() - inicio)))
