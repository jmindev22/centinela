import asyncio
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from conftest import enviar

from centinela import __main__ as comandos
from centinela import gestor, vigilante
from centinela.comprobaciones import Resultado


class GestorFalso:
    """Imita la API del gestor y guarda lo que recibe."""

    def __init__(self):
        self.incidencias = []
        self.peticiones = []
        self.falla = None

    def __call__(self, peticion):
        self.peticiones.append(peticion)
        if isinstance(self.falla, Exception):
            raise self.falla
        if self.falla:
            return self.falla
        if peticion.method == "GET":
            texto = peticion.url.params.get("buscar", "")
            lista = [i for i in self.incidencias if texto in i["descripcion"]]
            return httpx.Response(200, json={"incidencias": lista})
        incidencia = json.loads(peticion.content) | {"id": len(self.incidencias) + 41}
        self.incidencias.append(incidencia)
        return httpx.Response(201, json=incidencia)


@pytest.fixture
def falso(monkeypatch):
    monkeypatch.setenv("GESTOR_URL", "http://gestor.example/")
    monkeypatch.setenv("GESTOR_TOKEN", "token-de-pruebas")
    falso = GestorFalso()
    original = httpx.AsyncClient

    def cliente(**opciones):
        return original(transport=httpx.MockTransport(falso), **opciones)

    monkeypatch.setattr(gestor.httpx, "AsyncClient", cliente)
    return falso


def caer(conexion, nombre="Web", prioridad=3, tipo="dns", puerto=None):
    servicio = conexion.execute(
        "INSERT INTO servicios (nombre, tipo, destino, puerto, prioridad, cambiado)"
        " VALUES (%s, %s, 'a.example', %s, %s, now() - interval '1 day') RETURNING id",
        (nombre, tipo, puerto, prioridad),
    ).fetchone()["id"]
    conexion.commit()
    ahora = datetime.now(timezone.utc)
    for minutos in (2, 1, 0):
        momento = ahora - timedelta(minutes=minutos)
        vigilante.guardar([(servicio, momento, Resultado("fallo", "Conexión rechazada", 1))])
    return servicio


def avisar():
    asyncio.run(gestor.avisar())


def caidas(conexion):
    conexion.commit()
    return conexion.execute("SELECT * FROM caidas ORDER BY id").fetchall()


def test_abre_una_sola_incidencia_por_caida(admin, conexion, falso):
    caer(conexion, tipo="puerto", puerto=445)
    avisar()
    avisar()
    [incidencia] = falso.incidencias
    assert incidencia["titulo"] == "Web no responde"
    assert "Conexión rechazada" in incidencia["descripcion"]
    assert "a.example, puerto 445" in incidencia["descripcion"]
    assert falso.peticiones[0].headers["authorization"] == "Bearer token-de-pruebas"
    assert str(falso.peticiones[-1].url) == "http://gestor.example/api/incidencias"
    assert caidas(conexion)[0]["incidencia"] == 41
    for ruta in ("/", "/caidas"):
        assert 'href="http://gestor.example/incidencias/41"' in admin.get(ruta).text


@pytest.mark.parametrize("prioridad", [1, 2, 3, 4])
def test_el_gestor_calcula_la_misma_prioridad(conexion, falso, prioridad):
    caer(conexion, prioridad=prioridad)
    avisar()
    [incidencia] = falso.incidencias
    assert incidencia["impacto"] + incidencia["urgencia"] - 1 == prioridad


@pytest.mark.parametrize("falla, motivo", [
    (httpx.ConnectError("apagado"), "El gestor no responde"),
    (httpx.ReadTimeout("lento"), "El gestor no responde"),
    (httpx.Response(401, json={}), "El gestor no acepta el token"),
    (httpx.Response(500), "El gestor ha dado un error 500"),
    (httpx.Response(302, headers={"location": "http://otro.example"}), "El gestor ha dado un error 302"),
    (httpx.Response(200, text="<h1>Otra web</h1>"), "La dirección del gestor no parece correcta"),
    (httpx.Response(200, json=[]), "La dirección del gestor no parece correcta"),
])
def test_si_no_puede_lo_dice_y_lo_reintenta(admin, conexion, falso, falla, motivo):
    caer(conexion, "Uno")
    caer(conexion, "Dos")
    falso.falla = falla
    avisar()
    assert len(falso.peticiones) == 1  # No insiste con la segunda.
    assert [c["pendiente"] for c in caidas(conexion)] == [motivo, motivo]
    assert motivo in admin.get("/caidas").text
    falso.falla = None
    avisar()
    assert [(c["incidencia"], c["pendiente"]) for c in caidas(conexion)] == [(41, None), (42, None)]


def test_una_rechazada_no_frena_a_las_demas(conexion, falso, monkeypatch):
    caer(conexion, "Uno")
    caer(conexion, "Dos")
    original = gestor.preparar
    monkeypatch.setattr(gestor, "preparar", lambda c: original(c) | {"mal": c["nombre"] == "Uno"})
    normal = falso.__call__

    def responder(peticion):
        if peticion.method == "POST" and json.loads(peticion.content)["mal"]:
            return httpx.Response(400, json={"error": "No"})
        return normal(peticion)

    monkeypatch.setattr(GestorFalso, "__call__", lambda self, peticion: responder(peticion))
    avisar()
    assert [c["incidencia"] for c in caidas(conexion)] == [None, 41]
    assert caidas(conexion)[0]["pendiente"] == "El gestor ha rechazado los datos"


def test_si_se_perdio_la_respuesta_no_la_repite(conexion, falso):
    caer(conexion)
    avisar()
    conexion.execute("UPDATE caidas SET incidencia = NULL")
    conexion.commit()
    avisar()
    assert len(falso.incidencias) == 1
    assert caidas(conexion)[0]["incidencia"] == 41


def test_no_avisa_de_una_caida_ya_resuelta(admin, conexion, falso):
    enviar(admin, f"/servicios/{caer(conexion)}/pausar", desde="/")
    avisar()
    assert falso.peticiones == []


def test_sin_configurar_no_hace_nada(conexion, falso, monkeypatch):
    monkeypatch.setenv("GESTOR_TOKEN", "")
    caer(conexion)
    avisar()
    assert falso.peticiones == []
    assert caidas(conexion)[0]["pendiente"] is None


@pytest.mark.parametrize("variable, valor", [("GESTOR_TOKEN", "contraseña"), ("GESTOR_URL", "http://a:b")])
def test_configuracion_no_valida(conexion, falso, monkeypatch, variable, valor):
    monkeypatch.setenv(variable, valor)
    caer(conexion)
    avisar()
    assert "no son válidos" in caidas(conexion)[0]["pendiente"]


def test_la_ronda_avisa(conexion, falso, monkeypatch):
    async def comprobar(servicio):
        return Resultado("fallo", "Conexión rechazada", 1)

    monkeypatch.setattr(vigilante, "comprobar", comprobar)
    caer(conexion)
    asyncio.run(vigilante.ronda())
    assert len(falso.incidencias) == 1


def test_comando_probar_gestor(conexion, falso, capsys, monkeypatch):
    comandos.probar_gestor(conexion)
    assert "Conexión correcta" in capsys.readouterr().out
    assert falso.incidencias == []
    falso.falla = httpx.Response(401)
    with pytest.raises(SystemExit, match="no acepta el token"):
        comandos.probar_gestor(conexion)
    monkeypatch.setenv("GESTOR_TOKEN", "")
    with pytest.raises(SystemExit, match="Faltan"):
        comandos.probar_gestor(conexion)


def test_guarda_y_cambia_la_prioridad(admin, conexion):
    datos = {"nombre": "Web", "tipo": "dns", "destino": "a.example"}
    enviar(admin, "/servicios/nuevo", prioridad="1", **datos)
    assert '<option value="1" selected>Crítica' in admin.get("/servicios/1/editar").text
    enviar(admin, "/servicios/1/editar", prioridad="4", **datos)
    assert '<option value="4" selected>Baja' in admin.get("/servicios/1/editar").text
    for mala in ("0", "5", "alta"):
        respuesta = enviar(admin, "/servicios/1/editar", prioridad=mala, **datos)
        assert respuesta.status_code == 422 and "Elige una prioridad" in respuesta.text


def test_los_enlaces_pueden_usar_otra_direccion(falso, monkeypatch):
    assert gestor.enlace(7) == "http://gestor.example/incidencias/7"
    monkeypatch.setenv("GESTOR_ENLACES", "http://127.0.0.1:5000/")
    assert gestor.enlace(7) == "http://127.0.0.1:5000/incidencias/7"
