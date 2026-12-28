"""Medidas de los dibujos que dependen de los datos."""

import math

from .historial import TRAMOS


def _punto(radio, vueltas):
    angulo = vueltas * 2 * math.pi
    return f"{120 + radio * math.sin(angulo):.1f} {120 - radio * math.cos(angulo):.1f}"


# Un arco por cada media hora, con un hueco entre ellos. Empieza arriba.
ARCOS = [
    f"M{_punto(108, (n + 0.14) / TRAMOS)}A108 108 0 0 1 {_punto(108, (n + 0.86) / TRAMOS)}"
    for n in range(TRAMOS)
]


def nivel(servicio):
    """Altura del agua: arriba con todo disponible y casi vacío si está caído."""
    if servicio["estado"] == "fallo" and not servicio["pausado"]:
        return 176
    if not servicio["total"]:
        return 150
    disponible = (servicio["total"] - servicio["fallos"]) / servicio["total"]
    return round(176 - 80 * disponible)
