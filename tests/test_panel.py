from datetime import datetime, timezone

import pytest

from centinela import dibujo, historial

from conftest import enviar


def servicio(nombre="Web", estado="bien", pausado=False):
    return {"nombre": nombre, "estado": estado, "pausado": pausado, "detalle": "Detalle",
            "caido_desde": datetime.now(timezone.utc)}


@pytest.mark.parametrize("servicios, titular", [
    ([], "Aún no vigilas nada"),
    ([servicio()], "Todo en calma"),
    ([servicio(pausado=True)], "Todo está en pausa"),
    ([servicio(estado=None)], "Primera ronda en camino"),
    ([servicio(), servicio("Impresora", "fallo")], "Impresora no responde"),
    ([servicio(estado="fallo", pausado=True), servicio()], "Todo en calma"),
    ([servicio(estado="fallo"), servicio(estado="fallo")], "2 servicios no responden"),
    ([servicio("Impresora", "dudoso"), servicio()], "Impresora ha fallado"),
    ([servicio(estado="dudoso"), servicio(estado="dudoso")], "2 servicios han fallado"),
    ([servicio("Certificado", "aviso")], "Certificado necesita atención"),
])
def test_titular(servicios, titular):
    assert historial.resumen(servicios)[0] == titular


@pytest.mark.parametrize("total, fallos, texto", [
    (0, 0, None), (10, 0, "100 %"), (10, 10, "0 %"), (1440, 1, "99,9 %"), (3000, 1, "99,9 %"), (10, 1, "90 %"),
])
def test_porcentaje(total, fallos, texto):
    assert historial.porcentaje(total, fallos) == texto


def test_explicacion_con_varias_caidas():
    caidos = [servicio("Web", "fallo"), servicio("Router", "fallo"), servicio("NAS", "fallo")]
    assert historial.resumen(caidos)[1] == "Web, Router y NAS."


def test_si_no_caben_todos_salen_los_que_fallan():
    servicios = [servicio(str(n)) for n in range(10)] + [servicio("Caído", "fallo")]
    nombres = [s["nombre"] for s in historial.flota(servicios)]
    assert len(nombres) == 8
    assert nombres[-1] == "Caído"


def test_tramos_de_24_horas(admin, conexion):
    enviar(admin, "/servicios/nuevo", nombre="Web", tipo="dns", destino="a.example")
    conexion.execute("UPDATE servicios SET cambiado = now() - interval '3 days'")
    conexion.execute(
        "INSERT INTO comprobaciones (servicio_id, momento, estado, detalle, ms)"
        " SELECT 1, now() - make_interval(mins => minutos), estado, '', 1 FROM (VALUES"
        " (1, 'bien'), (2, 'fallo'), (3, 'aviso'), (40, 'bien'), (1435, 'aviso'), (1500, 'fallo')"
        ") AS v (minutos, estado)"
    )
    conexion.commit()
    servicios = conexion.execute("SELECT * FROM servicios").fetchall()
    historial.añadir_ultimas_24_horas(conexion, servicios)
    tramos = servicios[0]["tramos"]
    assert (tramos[-1], tramos[-2], tramos[-3], tramos[0]) == ("fallo", "bien", "", "aviso")
    assert servicios[0]["disponible"] == "80 %"


def test_cabeceras_y_archivos(cliente):
    respuesta = cliente.get("/entrar")
    assert "frame-ancestors 'none'" in respuesta.headers["content-security-policy"]
    assert "style=" not in respuesta.text  # La política no deja estilos en línea.
    for archivo in ("estilos.css", "guion.js", "icono.svg"):
        assert cliente.get(f"/estatico/{archivo}").status_code == 200


@pytest.mark.parametrize("total, fallos, estado, pausado, altura", [
    (10, 0, "bien", False, 96), (10, 5, "bien", False, 136), (0, 0, None, False, 150),
    (10, 1, "fallo", False, 176), (10, 1, "fallo", True, 104),
])
def test_nivel_del_agua(total, fallos, estado, pausado, altura):
    datos = {"total": total, "fallos": fallos, "estado": estado, "pausado": pausado}
    assert dibujo.nivel(datos) == altura
