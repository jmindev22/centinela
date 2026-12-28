from datetime import date

TRAMOS = 48  # Medias horas de las últimas 24.
GRAVEDAD = {"": 0, "bien": 1, "aviso": 2, "fallo": 3}


def añadir_ultimas_24_horas(conexion, servicios):
    """Pone en cada servicio sus 48 tramos y el porcentaje de tiempo disponible."""
    por_id = {servicio["id"]: servicio for servicio in servicios}
    for servicio in servicios:
        servicio.update(tramos=[""] * TRAMOS, total=0, fallos=0)

    filas = conexion.execute(
        "SELECT c.servicio_id, c.estado, count(*) AS veces,"
        " floor(extract(epoch FROM now() - c.momento) / 1800)::integer AS hace"
        " FROM comprobaciones c JOIN servicios s ON s.id = c.servicio_id"
        " WHERE c.momento > now() - interval '24 hours' AND c.momento >= s.cambiado"
        " GROUP BY c.servicio_id, c.estado, hace"
    )
    for fila in filas:
        servicio = por_id.get(fila["servicio_id"])
        if servicio is None:
            continue
        servicio["total"] += fila["veces"]
        if fila["estado"] == "fallo":
            servicio["fallos"] += fila["veces"]
        # Cada tramo se queda con lo peor que pasó en esa media hora.
        tramo = TRAMOS - 1 - min(max(fila["hace"], 0), TRAMOS - 1)
        servicio["tramos"][tramo] = max(
            servicio["tramos"][tramo], fila["estado"], key=GRAVEDAD.get
        )

    for servicio in servicios:
        servicio["disponible"] = porcentaje(servicio["total"], servicio["fallos"])


def porcentaje(total, fallos):
    if not total:
        return None
    # Se corta en vez de redondear: con un solo fallo nunca pone 100 %.
    decimas = (total - fallos) * 1000 // total
    return f"{decimas // 10},{decimas % 10} %".replace(",0", "")


def enumerar(servicios):
    *primeros, ultimo = [s["nombre"] for s in servicios]
    return f"{', '.join(primeros)} y {ultimo}."


def resumen(servicios):
    """Frase grande de la portada."""
    vigilados = [s for s in servicios if not s["pausado"]]
    caidos = [s for s in vigilados if s["estado"] == "fallo"]
    dudosos = [s for s in vigilados if s["estado"] == "dudoso"]
    avisos = [s for s in vigilados if s["estado"] == "aviso"]
    if not servicios:
        return "Aún no vigilas nada", "Añade tu primer servicio para empezar."
    if not vigilados:
        return "Todo está en pausa", "Reanuda algún servicio para volver a vigilarlo."
    if len(caidos) == 1:
        desde = caidos[0]["caido_desde"].astimezone()
        cuando = f"{desde:%H:%M}" if desde.date() == date.today() else f"{desde:%H:%M del %d/%m}"
        return f"{caidos[0]['nombre']} no responde", f"{caidos[0]['detalle']} desde las {cuando}."
    if caidos:
        return f"{len(caidos)} servicios no responden", enumerar(caidos)
    if dudosos:
        nombre = dudosos[0]["nombre"] if len(dudosos) == 1 else f"{len(dudosos)} servicios"
        verbo = "ha" if len(dudosos) == 1 else "han"
        return f"{nombre} {verbo} fallado", "Se dará por caído si falla 3 veces seguidas."
    if len(avisos) == 1:
        return f"{avisos[0]['nombre']} necesita atención", f"{avisos[0]['detalle']}."
    if avisos:
        return f"{len(avisos)} servicios necesitan atención", enumerar(avisos)
    if any(s["estado"] is None for s in vigilados):
        return "Primera ronda en camino", "Los resultados llegan en menos de un minuto."
    if len(vigilados) == 1:
        return "Todo en calma", "El servicio que vigilas funciona."
    return "Todo en calma", f"Los {len(vigilados)} servicios que vigilas funcionan."


BARCOS = 8


def flota(servicios):
    """Servicios que salen en el mar: si no caben todos, primero los que fallan."""
    orden = {"fallo": 0, "dudoso": 1, "aviso": 1, "bien": 2, None: 2}
    elegidos = sorted(servicios, key=lambda s: 3 if s["pausado"] else orden[s["estado"]])[:BARCOS]
    return [s for s in servicios if s in elegidos]
