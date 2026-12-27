import asyncio
import logging
import socket
import ssl
import time
from typing import NamedTuple

import certifi
import httpx

ESPERA = 5  # segundos
DIAS_AVISO = 14

BIEN, AVISO, FALLO = "bien", "aviso", "fallo"

# Confía en los certificados del sistema y en la lista de Mozilla.
TLS = ssl.create_default_context()
TLS.load_verify_locations(certifi.where())

registro = logging.getLogger("uvicorn.error")


class Resultado(NamedTuple):
    estado: str
    detalle: str
    ms: int


async def cerrar(escritor):
    escritor.close()
    try:
        await escritor.wait_closed()
    except OSError:
        pass  # El otro lado ya había cortado.


async def comprobar_web(servicio):
    async with httpx.AsyncClient(
        verify=TLS, follow_redirects=True, trust_env=False, headers={"User-Agent": "Centinela"}
    ) as cliente:
        # Con stream basta la respuesta: no se descarga la página entera.
        async with cliente.stream("GET", servicio["destino"]) as respuesta:
            codigo = respuesta.status_code
    return (BIEN if codigo < 400 else FALLO), f"Respuesta {codigo}"


async def comprobar_puerto(servicio):
    _, escritor = await asyncio.open_connection(servicio["destino"], servicio["puerto"])
    await cerrar(escritor)
    return BIEN, "Acepta conexiones"


async def comprobar_dns(servicio):
    direcciones = await asyncio.get_running_loop().getaddrinfo(
        servicio["destino"], None, type=socket.SOCK_STREAM
    )
    return BIEN, f"Apunta a {direcciones[0][4][0]}"


async def leer_caducidad(dominio):
    _, escritor = await asyncio.open_connection(dominio, 443, ssl=TLS)
    certificado = escritor.get_extra_info("peercert")
    await cerrar(escritor)
    return ssl.cert_time_to_seconds(certificado["notAfter"])


async def comprobar_certificado(servicio):
    dias = int((await leer_caducidad(servicio["destino"]) - time.time()) // 86400)
    texto = {0: "Caduca hoy", 1: "Caduca en 1 día"}.get(dias, f"Caduca en {dias} días")
    return (AVISO if dias <= DIAS_AVISO else BIEN), texto


COMPROBACIONES = {
    "web": comprobar_web,
    "puerto": comprobar_puerto,
    "dns": comprobar_dns,
    "certificado": comprobar_certificado,
}


def explicar(error):
    """Traduce el error a una frase que se entienda."""
    # httpx envuelve el error original: se busca la causa que hay debajo.
    causas = [error]
    while (causa := causas[-1].__cause__ or causas[-1].__context__) and causa not in causas:
        causas.append(causa)
    for causa in causas:
        match causa:
            case TimeoutError() | httpx.TimeoutException():
                return f"No contesta en {ESPERA} segundos"
            case ssl.SSLCertVerificationError(verify_code=10):
                return "El certificado ha caducado"
            case ssl.SSLCertVerificationError():
                return "El certificado no es de confianza"
            case ssl.SSLError():
                return "No se puede abrir una conexión segura"
            case socket.gaierror():
                return "No se encuentra el nombre"
            case ConnectionRefusedError():
                return "Conexión rechazada"
    if isinstance(error, (OSError, httpx.HTTPError)):
        return "No se puede conectar"
    registro.error("Error inesperado al comprobar", exc_info=error)
    return "No se ha podido comprobar"


async def comprobar(servicio):
    inicio = time.perf_counter()
    try:
        async with asyncio.timeout(ESPERA):
            estado, detalle = await COMPROBACIONES[servicio["tipo"]](servicio)
    except Exception as error:
        estado, detalle = FALLO, explicar(error)
    return Resultado(estado, detalle, round((time.perf_counter() - inicio) * 1000))
