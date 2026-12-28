import asyncio

import psycopg
import pytest
from conftest import enviar

from centinela import vigilante
from centinela.comprobaciones import Resultado


@pytest.fixture
def respuesta(monkeypatch):
    """Sustituye la red: todos los servicios dan este resultado."""
    valores = {"resultado": Resultado("bien", "Todo en orden", 12), "vistos": []}

    async def comprobar(servicio):
        valores["vistos"].append(servicio["nombre"])
        await asyncio.sleep(valores.get("tarda", 0))
        return valores["resultado"]

    monkeypatch.setattr(vigilante, "comprobar", comprobar)
    return valores


def anadir(admin, nombre, destino="a.example"):
    assert enviar(admin, "/servicios/nuevo", nombre=nombre, tipo="dns", destino=destino).status_code == 303


def cuantas(conexion):
    conexion.commit()
    return conexion.execute("SELECT count(*) AS n FROM comprobaciones").fetchone()["n"]


def test_comprobar_ahora(admin, respuesta):
    anadir(admin, "Uno")
    assert "Sin comprobar" in admin.get("/").text
    assert enviar(admin, "/comprobar", desde="/").status_code == 303
    pagina = admin.get("/").text
    assert "Funciona" in pagina and "Todo en orden" in pagina and "12 <em>ms</em>" in pagina
    respuesta["resultado"] = Resultado("fallo", "Conexión rechazada", 3)
    enviar(admin, "/comprobar", desde="/")
    assert "Ha fallado" in admin.get("/").text


def test_comprobar_ahora_pide_sesion_y_csrf(cliente, respuesta):
    assert enviar(cliente, "/comprobar", desde="/entrar").headers["location"] == "/entrar"
    assert respuesta["vistos"] == []


def test_no_comprueba_los_pausados(admin, conexion, respuesta):
    anadir(admin, "Uno")
    anadir(admin, "Dos")
    enviar(admin, "/servicios/1/pausar", desde="/")
    asyncio.run(vigilante.ronda())
    assert respuesta["vistos"] == ["Dos"]
    assert cuantas(conexion) == 1


def test_comprueba_todos_a_la_vez(admin, respuesta):
    for numero in range(5):
        anadir(admin, f"Servicio {numero}")
    respuesta["tarda"] = 0.5

    async def medir():
        inicio = asyncio.get_running_loop().time()
        await vigilante.ronda()
        return asyncio.get_running_loop().time() - inicio

    assert asyncio.run(medir()) < 1.5  # Uno detrás de otro serían 2,5 segundos.


def test_al_cambiar_el_destino_se_olvida_el_resultado(admin, respuesta):
    anadir(admin, "Uno")
    asyncio.run(vigilante.ronda())
    enviar(admin, "/servicios/1/editar", nombre="Otro nombre", tipo="dns", destino="a.example")
    assert "Funciona" in admin.get("/").text
    enviar(admin, "/servicios/1/editar", nombre="Uno", tipo="dns", destino="b.example")
    assert "Sin comprobar" in admin.get("/").text


def test_servicio_borrado_durante_la_ronda(admin, conexion, respuesta, monkeypatch):
    anadir(admin, "Uno")

    async def borrar_y_responder(servicio):
        conexion.execute("DELETE FROM servicios")
        conexion.commit()
        return Resultado("bien", "", 1)

    monkeypatch.setattr(vigilante, "comprobar", borrar_y_responder)
    asyncio.run(vigilante.ronda())
    assert cuantas(conexion) == 0


def test_sigue_vigilando_si_falla_la_base(monkeypatch):
    rondas = []

    async def ronda():
        rondas.append(1)
        if len(rondas) == 1:
            raise psycopg.OperationalError
        raise asyncio.CancelledError

    async def sin_esperar(segundos):
        pass

    monkeypatch.setattr(vigilante, "ronda", ronda)
    monkeypatch.setattr(vigilante.asyncio, "sleep", sin_esperar)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(vigilante.vigilar())
    assert len(rondas) == 2
