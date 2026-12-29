from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from conftest import CONTRASENA, enviar
from fastapi.testclient import TestClient

from centinela import db, intentos
from centinela.__main__ import guardar_admin, preparar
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


def probar(cliente, contrasena="mala"):
    return enviar(cliente, "/entrar", usuario="admin", contrasena=contrasena)


def test_cinco_fallos_y_hay_que_esperar(cliente, conexion):
    assert [probar(cliente).status_code for _ in range(6)] == [401] * 5 + [429]
    respuesta = probar(cliente, CONTRASENA)  # Ni siquiera con la buena.
    assert respuesta.status_code == 429
    assert "Vuelve a probar en 15 minutos" in respuesta.text
    conexion.execute("UPDATE intentos SET momento = momento - interval '14 minutes 30 seconds'")
    conexion.commit()
    assert "en 1 minuto." in probar(cliente).text
    conexion.execute("UPDATE intentos SET momento = momento - interval '1 minute'")
    conexion.commit()
    assert probar(cliente, CONTRASENA).status_code == 303


def test_el_limite_es_de_cada_ip(cliente):
    for _ in range(6):
        probar(cliente)
    otro = TestClient(app, follow_redirects=False, client=("192.0.2.7", 5000))
    assert probar(otro, CONTRASENA).status_code == 303


def test_al_entrar_se_olvidan_los_fallos(cliente):
    for _ in range(2):
        for _ in range(4):
            assert probar(cliente).status_code == 401
        assert probar(cliente, CONTRASENA).status_code == 303
        enviar(cliente, "/salir", desde="/")


def test_intentos_a_la_vez_no_saltan_el_limite(conexion):
    def intento(_):
        with db.conectar() as propia:
            return intentos.apuntar(propia, "192.0.2.7")

    with ThreadPoolExecutor(8) as hilos:
        esperas = list(hilos.map(intento, range(12)))
    assert esperas.count(0) == intentos.MAXIMO


def test_cambiar_la_contrasena_cierra_las_sesiones(admin, conexion):
    guardar_admin(conexion, "admin", "otra-clave-larga")
    respuesta = admin.get("/")
    assert respuesta.headers["location"] == "/entrar"
    assert admin.get("/entrar").status_code == 200  # Sin dar vueltas entre las dos páginas.
    assert probar(admin, "otra-clave-larga").status_code == 303
    assert admin.get("/").status_code == 200


def test_cambiar_la_contrasena_quita_la_espera(cliente, conexion):
    for _ in range(6):
        probar(cliente)
    guardar_admin(conexion, "admin", CONTRASENA)
    assert probar(cliente, CONTRASENA).status_code == 303


def test_preparar_crea_las_tablas_solo_si_faltan(cliente, conexion, capsys):
    preparar(conexion)
    assert conexion.execute("SELECT count(*) AS n FROM administrador").fetchone()["n"] == 1
    conexion.execute("CREATE SCHEMA vacio")
    conexion.execute("SET LOCAL search_path TO vacio")
    try:
        conexion.commit = lambda: None  # Para poder deshacerlo todo al final.
        preparar(conexion)
        assert conexion.execute("SELECT count(*) AS n FROM servicios").fetchone()["n"] == 0
    finally:
        del conexion.commit
        conexion.rollback()
    assert capsys.readouterr().out == "Las tablas ya estaban creadas.\nTablas creadas.\n"
