import os
import re

# Antes de importar la aplicación, para no usar nunca la base de desarrollo.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://centinela:centinela@localhost:5432/centinela_test"
)
os.environ["SECRET_KEY"] = "solo-para-las-pruebas"
# Vacíos para que las pruebas no usen el gestor configurado en .env.
os.environ["GESTOR_URL"] = os.environ["GESTOR_TOKEN"] = os.environ["GESTOR_ENLACES"] = ""

import pytest
from fastapi.testclient import TestClient

from centinela import db, seguridad
from centinela.__main__ import guardar_admin
from centinela.main import app

# Un hash barato: el normal es lento a propósito y se repite en cada prueba.
seguridad.SCRYPT["n"] = 2**4

CONTRASENA = "clave-de-pruebas"


def csrf(cliente, ruta):
    return re.search(r'name="csrf" value="([^"]+)"', cliente.get(ruta).text)[1]


def enviar(cliente, ruta, desde=None, **datos):
    """Envía un formulario con el código CSRF de la página donde está."""
    datos["csrf"] = csrf(cliente, desde or ruta)
    return cliente.post(ruta, data=datos)


@pytest.fixture(scope="session")
def tablas():
    with db.conectar() as conexion:
        nombre = conexion.execute("SELECT current_database() AS bd").fetchone()["bd"]
        assert nombre.endswith("_test"), "Las pruebas borran las tablas."
        conexion.execute("DROP TABLE IF EXISTS administrador, caidas, comprobaciones, intentos, servicios")
        db.crear_tablas(conexion)


@pytest.fixture
def conexion(tablas):
    with db.conectar() as conexion:
        conexion.execute("TRUNCATE administrador, caidas, comprobaciones, intentos, servicios RESTART IDENTITY")
        conexion.commit()
        yield conexion


@pytest.fixture
def cliente(conexion):
    guardar_admin(conexion, "admin", CONTRASENA)
    return TestClient(app, follow_redirects=False)


@pytest.fixture
def admin(cliente):
    respuesta = enviar(cliente, "/entrar", usuario="admin", contrasena=CONTRASENA)
    assert respuesta.status_code == 303
    return cliente
