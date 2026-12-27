import psycopg
import pytest
from conftest import CONTRASENA, enviar

from centinela import db
from centinela.__main__ import guardar_admin
from centinela.main import app


@pytest.mark.parametrize("ruta", ["/", "/servicios/nuevo", "/servicios/1/editar", "/servicios/1/borrar"])
def test_sin_sesion_lleva_a_entrar(cliente, ruta):
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/entrar"


@pytest.mark.parametrize("accion", ["editar", "pausar", "reanudar", "borrar"])
def test_sin_sesion_no_se_puede_cambiar_nada(cliente, conexion, accion):
    conexion.execute("INSERT INTO servicios (nombre, tipo, destino) VALUES ('Web', 'dns', 'a.example')")
    conexion.commit()
    respuesta = enviar(cliente, f"/servicios/1/{accion}", desde="/entrar")
    assert respuesta.headers["location"] == "/entrar"
    assert conexion.execute("SELECT count(*) AS n FROM servicios WHERE NOT pausado").fetchone()["n"] == 1


@pytest.mark.parametrize("usuario, contrasena", [("admin", "otra"), ("otro", CONTRASENA), ("", "")])
def test_datos_incorrectos(cliente, usuario, contrasena):
    respuesta = enviar(cliente, "/entrar", usuario=usuario, contrasena=contrasena)
    assert respuesta.status_code == 401
    assert "no son correctos" in respuesta.text
    assert cliente.get("/").status_code == 303


def test_entrar_y_salir(admin):
    assert admin.get("/").status_code == 200
    assert enviar(admin, "/salir", desde="/").status_code == 303
    assert admin.get("/").status_code == 303


def test_la_contrasena_no_se_guarda_legible(cliente, conexion):
    guardada = conexion.execute("SELECT contrasena FROM administrador").fetchone()["contrasena"]
    assert CONTRASENA not in guardada


def test_solo_hay_una_cuenta(cliente, conexion):
    guardar_admin(conexion, "nuevo", "otra-clave-larga")
    cuentas = conexion.execute("SELECT usuario FROM administrador").fetchall()
    assert cuentas == [{"usuario": "nuevo"}]
    with pytest.raises(psycopg.errors.CheckViolation):
        conexion.execute("INSERT INTO administrador VALUES (2, 'otro', 'x')")


@pytest.mark.parametrize("datos", [{}, {"csrf": "falso"}, {"csrf": "ñ"}])
def test_sin_codigo_csrf_se_rechaza(admin, conexion, datos):
    respuesta = admin.post(
        "/servicios/nuevo", data={"nombre": "A", "tipo": "dns", "destino": "a.example", **datos}
    )
    assert respuesta.status_code == 400
    assert conexion.execute("SELECT count(*) AS n FROM servicios").fetchone()["n"] == 0


def test_sin_base_de_datos(admin):
    def sin_conexion():
        raise psycopg.OperationalError

    app.dependency_overrides[db.get_db] = sin_conexion
    try:
        respuesta = admin.get("/")
    finally:
        app.dependency_overrides.clear()
    assert respuesta.status_code == 503
    assert "No hay conexión" in respuesta.text
