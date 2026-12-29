"""Límite de intentos para entrar, por cada dirección IP."""

import math

MAXIMO = 5
ESPERA = 15  # minutos


def apuntar(conexion, ip):
    """Apunta un intento. Si ya hay demasiados, devuelve los minutos que faltan."""
    # Se apunta antes de mirar la contraseña y de uno en uno: así no se
    # puede saltar el límite enviando muchos intentos a la vez.
    conexion.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (ip,))
    conexion.execute(
        "DELETE FROM intentos WHERE momento <= now() - make_interval(mins => %s)", (ESPERA,)
    )
    previos = conexion.execute(
        "SELECT count(*) AS total,"
        " extract(epoch FROM min(momento) + make_interval(mins => %s) - now()) AS faltan"
        " FROM intentos WHERE ip = %s",
        (ESPERA, ip),
    ).fetchone()
    bloqueado = previos["total"] >= MAXIMO
    if not bloqueado:
        conexion.execute("INSERT INTO intentos (ip) VALUES (%s)", (ip,))
    conexion.commit()
    return math.ceil(previos["faltan"] / 60) if bloqueado else 0


def olvidar(conexion, ip):
    conexion.execute("DELETE FROM intentos WHERE ip = %s", (ip,))
    conexion.commit()
