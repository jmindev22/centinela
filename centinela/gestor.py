"""Abre una incidencia en el gestor por cada caída, a través de su API."""

import asyncio
import logging
import os

import httpx

from . import db

ESPERA = 5  # segundos

# Prioridad del servicio: impacto y urgencia con los que el gestor calcula la misma.
IMPACTO_Y_URGENCIA = {1: (1, 1), 2: (1, 2), 3: (2, 2), 4: (2, 3)}

registro = logging.getLogger("uvicorn.error")
turno = asyncio.Lock()


class SinConexion(Exception):
    """El gestor no se puede usar ahora: no sirve de nada seguir con las demás."""


class Rechazada(Exception):
    """El gestor funciona, pero no acepta esta incidencia."""


def direccion():
    return os.environ.get("GESTOR_URL", "").strip().rstrip("/")


def token():
    return os.environ.get("GESTOR_TOKEN", "").strip()


def activo():
    return bool(direccion() and token())


def enlace(incidencia):
    # Con Docker, la dirección que usa Centinela no es la que sirve en el navegador.
    publica = os.environ.get("GESTOR_ENLACES", "").strip().rstrip("/") or direccion()
    return f"{publica}/incidencias/{incidencia}"


def crear_cliente():
    try:
        return httpx.AsyncClient(
            base_url=f"{direccion()}/api",
            headers={"Authorization": f"Bearer {token()}", "User-Agent": "Centinela"},
            timeout=ESPERA,
            trust_env=False,
        )
    except (httpx.InvalidURL, UnicodeEncodeError) as error:
        raise SinConexion("La dirección o el token del gestor no son válidos") from error


async def pedir(cliente, metodo, ruta, **datos):
    try:
        respuesta = await cliente.request(metodo, ruta, **datos)
    except (httpx.HTTPError, httpx.InvalidURL) as error:
        raise SinConexion("El gestor no responde") from error
    if respuesta.status_code == 401:
        raise SinConexion("El gestor no acepta el token")
    if respuesta.status_code == 400:
        raise Rechazada("El gestor ha rechazado los datos")
    if not respuesta.is_success:
        raise SinConexion(f"El gestor ha dado un error {respuesta.status_code}")
    try:
        return respuesta.json()
    except ValueError as error:
        raise SinConexion("La dirección del gestor no parece correcta") from error


def referencia(caida):
    """Texto único de cada caída, para reconocer su incidencia en el gestor."""
    return f"centinela-{caida['id']}-{int(caida['inicio'].timestamp())}"


def preparar(caida):
    destino = caida["destino"]
    if caida["puerto"]:
        destino += f", puerto {caida['puerto']}"
    impacto, urgencia = IMPACTO_Y_URGENCIA[caida["prioridad"]]
    return {
        "titulo": f"{caida['nombre']} no responde",
        "descripcion": (
            f"{caida['motivo']}.\n"
            f"Destino: {destino}\n"
            f"Desde: {caida['inicio'].astimezone():%d/%m/%Y a las %H:%M}\n\n"
            f"Aviso automático de Centinela. Referencia: {referencia(caida)}"
        ),
        "impacto": impacto,
        "urgencia": urgencia,
    }


async def abrir(cliente, caida):
    """Devuelve el número de la incidencia de una caída, y la crea si no existe."""
    try:
        # Si la respuesta de un intento anterior se perdió, ya está creada.
        texto = referencia(caida)
        lista = await pedir(cliente, "GET", "/incidencias", params={"buscar": texto})
        for incidencia in lista["incidencias"]:
            if incidencia["descripcion"].endswith(texto):
                return incidencia["id"]
        return (await pedir(cliente, "POST", "/incidencias", json=preparar(caida)))["id"]
    except (KeyError, TypeError) as error:
        raise SinConexion("La dirección del gestor no parece correcta") from error


def leer_pendientes():
    with db.conectar() as conexion:
        return conexion.execute(
            "SELECT c.id, c.motivo, c.inicio, s.nombre, s.destino, s.puerto, s.prioridad"
            " FROM caidas c JOIN servicios s ON s.id = c.servicio_id"
            " WHERE c.fin IS NULL AND c.incidencia IS NULL ORDER BY s.prioridad, c.inicio"
        ).fetchall()


def apuntar(caidas, incidencia=None, pendiente=None):
    with db.conectar() as conexion:
        conexion.execute(
            "UPDATE caidas SET incidencia = %s, pendiente = %s WHERE id = ANY(%s)",
            (incidencia, pendiente, [caida["id"] for caida in caidas]),
        )


async def avisar():
    """Abre las incidencias que falten. Lo que no se pueda, queda para la próxima ronda."""
    if not activo():
        return
    async with turno:
        caidas = await asyncio.to_thread(leer_pendientes)
        if not caidas:
            return
        try:
            async with crear_cliente() as cliente:
                while caidas:
                    await avisar_de(cliente, caidas[0])
                    caidas.pop(0)
        except SinConexion as error:
            registro.warning("Incidencias sin abrir: %s", error)
            await asyncio.to_thread(apuntar, caidas, None, str(error))


async def avisar_de(cliente, caida):
    try:
        incidencia, pendiente = await abrir(cliente, caida), None
    except Rechazada as error:
        incidencia, pendiente = None, str(error)
        registro.warning("%s: %s", caida["nombre"], error)
    await asyncio.to_thread(apuntar, [caida], incidencia, pendiente)


async def probar():
    """Comprueba la dirección y el token sin crear nada."""
    async with crear_cliente() as cliente:
        lista = await pedir(cliente, "GET", "/incidencias")
    if not isinstance(lista, dict) or "incidencias" not in lista:
        raise SinConexion("La dirección del gestor no parece correcta")
