from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request

from .seguridad import exigir_sesion
from .web import Conexion, pagina

FALLOS = 3
# Si Centinela ha estado parado, los fallos de antes no cuentan como seguidos.
MARGEN = timedelta(minutes=5)
DIAS = 30

router = APIRouter(dependencies=[Depends(exigir_sesion)])


def revisar(conexion, servicio_id, momento, estado, detalle):
    """Abre o cierra la caída de un servicio según su última comprobación."""
    if estado != "fallo":
        cerrar(conexion, servicio_id, momento)
        return
    ultimas = conexion.execute(
        "SELECT c.momento, c.estado FROM comprobaciones c"
        " JOIN servicios s ON s.id = c.servicio_id"
        " WHERE s.id = %s AND c.momento >= s.cambiado AND c.momento > %s"
        " ORDER BY c.momento DESC LIMIT %s",
        (servicio_id, momento - MARGEN, FALLOS),
    ).fetchall()
    if len(ultimas) == FALLOS and all(c["estado"] == "fallo" for c in ultimas):
        # La caída empezó en el primer fallo, no cuando se confirma.
        conexion.execute(
            "INSERT INTO caidas (servicio_id, motivo, inicio) VALUES (%s, %s, %s)"
            " ON CONFLICT (servicio_id) WHERE fin IS NULL DO NOTHING",
            (servicio_id, detalle, ultimas[-1]["momento"]),
        )


def cerrar(conexion, servicio_id, momento):
    conexion.execute(
        "UPDATE caidas SET fin = greatest(%s, inicio) WHERE servicio_id = %s AND fin IS NULL",
        (momento, servicio_id),
    )


def borrar_antiguas(conexion):
    limite = datetime.now(timezone.utc) - timedelta(days=DIAS)
    conexion.execute("DELETE FROM comprobaciones WHERE momento < %s", (limite,))
    conexion.execute("DELETE FROM caidas WHERE fin < %s", (limite,))


def duracion(tiempo):
    minutos = int(tiempo.total_seconds()) // 60
    dias, horas, minutos = minutos // 1440, minutos % 1440 // 60, minutos % 60
    if dias:
        return f"{dias} d {horas} h" if horas else f"{dias} d"
    if horas:
        return f"{horas} h {minutos} min" if minutos else f"{horas} h"
    return f"{minutos} min" if minutos else "< 1 min"


MESES = (
    "enero febrero marzo abril mayo junio julio agosto"
    " septiembre octubre noviembre diciembre"
).split()


def dia(momento, ahora):
    fecha = momento.astimezone().date()
    hace = (ahora.astimezone().date() - fecha).days
    if hace in (0, 1):
        return ("Hoy", "Ayer")[hace]
    return f"{fecha.day} de {MESES[fecha.month - 1]}"


@router.get("/caidas")
def lista(request: Request, conexion: Conexion):
    ahora = datetime.now(timezone.utc)
    caidas = conexion.execute(
        "SELECT c.*, s.nombre FROM caidas c JOIN servicios s ON s.id = c.servicio_id"
        " ORDER BY c.inicio DESC LIMIT 200"
    ).fetchall()
    dias = {}
    for caida in caidas:
        caida["duracion"] = duracion((caida["fin"] or ahora) - caida["inicio"])
        dias.setdefault(dia(caida["inicio"], ahora), []).append(caida)
    abiertas = sum(caida["fin"] is None for caida in caidas)
    return pagina(request, "caidas.html", dias=dias, total=len(caidas), abiertas=abiertas)
