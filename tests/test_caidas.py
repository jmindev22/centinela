from datetime import datetime, timedelta, timezone

import psycopg
import pytest
from conftest import enviar

from centinela import caidas, vigilante
from centinela.comprobaciones import Resultado

AHORA = datetime.now(timezone.utc)


@pytest.fixture
def servicio(admin, conexion):
    enviar(admin, "/servicios/nuevo", nombre="Web", tipo="dns", destino="a.example")
    conexion.execute("UPDATE servicios SET cambiado = now() - interval '60 days'")
    conexion.commit()


def rondas(estados, hasta=0, cada=60):
    """Guarda una comprobación por letra: f, fallo; b, bien. La última, hace `hasta` segundos."""
    for numero, letra in enumerate(estados):
        momento = AHORA - timedelta(seconds=hasta + (len(estados) - 1 - numero) * cada)
        resultado = Resultado(*{"f": ("fallo", "Conexión rechazada"), "b": ("bien", "")}[letra], 1)
        vigilante.guardar([(1, momento, resultado)])


def todas(conexion):
    conexion.commit()
    return conexion.execute("SELECT * FROM caidas ORDER BY id").fetchall()


@pytest.mark.parametrize("estados", ["f", "ff", "ffbff", "bfbfbf"])
def test_menos_de_tres_fallos_seguidos_no_es_una_caida(admin, servicio, conexion, estados):
    rondas(estados)
    assert todas(conexion) == []


def test_un_fallo_suelto_se_muestra_sin_dar_la_alarma(admin, servicio):
    rondas("bf")
    pagina = admin.get("/").text
    assert "Web ha fallado" in pagina
    assert "No responde" not in pagina


def test_la_caida_empieza_en_el_primer_fallo(admin, servicio, conexion):
    rondas("bfffff")
    [caida] = todas(conexion)
    assert caida["inicio"] == AHORA - timedelta(minutes=4)
    assert caida["fin"] is None
    assert caida["motivo"] == "Conexión rechazada"
    assert "Web no responde" in admin.get("/").text


def test_se_cierra_al_recuperarse_y_puede_haber_otra(servicio, conexion):
    rondas("fffbbfff")
    primera, segunda = todas(conexion)
    assert primera["fin"] == AHORA - timedelta(minutes=4)
    assert segunda["fin"] is None


def test_los_fallos_de_antes_de_un_paron_no_cuentan(servicio, conexion):
    rondas("ff", hasta=3600)
    rondas("f")
    assert todas(conexion) == []


@pytest.mark.parametrize("ruta, datos", [
    ("/servicios/1/pausar", {}),
    ("/servicios/1/editar", {"nombre": "Web", "tipo": "dns", "destino": "b.example"}),
])
def test_pausar_o_cambiar_el_destino_cierra_la_caida(admin, servicio, conexion, ruta, datos):
    rondas("fff")
    enviar(admin, ruta, desde="/", **datos)
    assert todas(conexion)[0]["fin"] is not None


def test_cambiar_solo_el_nombre_no_la_cierra(admin, servicio, conexion):
    rondas("fff")
    enviar(admin, "/servicios/1/editar", nombre="Portal", tipo="dns", destino="a.example")
    assert todas(conexion)[0]["fin"] is None
    assert "Portal" in admin.get("/caidas").text


def test_no_se_guarda_si_se_pausa_durante_la_ronda(admin, servicio, conexion):
    enviar(admin, "/servicios/1/pausar", desde="/")
    rondas("fff")
    assert todas(conexion) == []


def test_no_puede_haber_dos_abiertas(servicio, conexion):
    rondas("fff")
    with pytest.raises(psycopg.errors.UniqueViolation):
        conexion.execute("INSERT INTO caidas (servicio_id, motivo, inicio) VALUES (1, '', now())")


def test_pagina_de_caidas(admin, servicio):
    assert "Ninguna en los últimos 30 días" in admin.get("/caidas").text
    rondas("fffb", hasta=600)
    rondas("fff")
    pagina = admin.get("/caidas").text
    assert "2 en los últimos 30 días, 1 sin resolver" in pagina
    assert "<strong>3 min</strong>" in pagina


def test_pagina_de_caidas_pide_sesion(cliente):
    assert cliente.get("/caidas").headers["location"] == "/entrar"


def test_borra_lo_de_hace_mas_de_30_dias(servicio, conexion):
    rondas("fffb", hasta=31 * 86400)
    rondas("fff", hasta=86400)
    rondas("b", hasta=29 * 86400)
    vigilante.limpiar()
    assert conexion.execute("SELECT count(*) AS n FROM comprobaciones").fetchone()["n"] == 4
    assert len(todas(conexion)) == 1


@pytest.mark.parametrize("tiempo, texto", [
    ({"seconds": 59}, "< 1 min"), ({"minutes": 12}, "12 min"), ({"hours": 2}, "2 h"),
    ({"hours": 2, "minutes": 5}, "2 h 5 min"), ({"days": 3, "hours": 4, "minutes": 9}, "3 d 4 h"),
])
def test_duracion(tiempo, texto):
    assert caidas.duracion(timedelta(**tiempo)) == texto


def test_dia():
    ahora = datetime(2026, 12, 28, 12).astimezone()
    dias = [caidas.dia(ahora - timedelta(days=n), ahora) for n in (0, 1, 2)]
    assert dias == ["Hoy", "Ayer", "26 de diciembre"]
