import pytest
from conftest import enviar

from centinela import ejemplos

WEB = {"nombre": "Web", "tipo": "web", "destino": "https://www.oficina.example"}


def todos(conexion):
    conexion.commit()
    return conexion.execute("SELECT * FROM servicios ORDER BY id").fetchall()


@pytest.mark.parametrize("tipo, destino, puerto, guardado", [
    ("web", "https://www.oficina.example:8443/estado?a=1", "", None),
    ("web", "http://192.0.2.10", "80", None),
    ("puerto", "archivos", "445", 445),
    ("puerto", "192.0.2.10", " 65535 ", 65535),
    ("dns", "www.oficina.example", "", None),
    ("certificado", " www.oficina.example ", "", None),
])
def test_anadir(admin, conexion, tipo, destino, puerto, guardado):
    respuesta = enviar(admin, "/servicios/nuevo", nombre="Prueba", tipo=tipo, destino=destino, puerto=puerto)
    assert respuesta.status_code == 303
    [servicio] = todos(conexion)
    assert (servicio["tipo"], servicio["destino"], servicio["puerto"]) == (tipo, destino.strip(), guardado)
    assert "Prueba" in admin.get("/").text


@pytest.mark.parametrize("tipo, destino, puerto", [
    ("web", "www.oficina.example", ""),
    ("web", "ftp://oficina.example", ""),
    ("web", "https://", ""),
    ("web", "https://oficina.example:99999", ""),
    ("web", "https://ana:clave@oficina.example", ""),
    ("web", "https://oficina.example/a b", ""),
    ("puerto", "archivos", ""),
    ("puerto", "archivos", "0"),
    ("puerto", "archivos", "65536"),
    ("puerto", "archivos", "abc"),
    ("puerto", "http://archivos", "445"),
    ("dns", "192.0.2.10", ""),
    ("dns", "-mal.example", ""),
    ("certificado", "https://oficina.example", ""),
    ("otro", "oficina.example", ""),
    ("dns", "", ""),
])
def test_rechaza_datos_incorrectos(admin, conexion, tipo, destino, puerto):
    respuesta = enviar(admin, "/servicios/nuevo", nombre="Prueba", tipo=tipo, destino=destino, puerto=puerto)
    assert respuesta.status_code == 422
    assert 'role="alert"' in respuesta.text
    assert 'value="Prueba"' in respuesta.text
    assert todos(conexion) == []


@pytest.mark.parametrize("nombre", ["", "   ", "a" * 81])
def test_rechaza_nombres_incorrectos(admin, conexion, nombre):
    assert enviar(admin, "/servicios/nuevo", **WEB | {"nombre": nombre}).status_code == 422
    assert todos(conexion) == []


def test_nombre_repetido(admin, conexion):
    enviar(admin, "/servicios/nuevo", **WEB)
    respuesta = enviar(admin, "/servicios/nuevo", **WEB)
    assert respuesta.status_code == 422
    assert "Ya hay un servicio" in respuesta.text
    enviar(admin, "/servicios/nuevo", **WEB | {"nombre": "Otra"})
    otra = todos(conexion)[1]["id"]
    assert enviar(admin, f"/servicios/{otra}/editar", **WEB).status_code == 422
    assert sorted(s["nombre"] for s in todos(conexion)) == ["Otra", "Web"]


def test_editar_quita_el_puerto_si_cambia_el_tipo(admin, conexion):
    enviar(admin, "/servicios/nuevo", nombre="Archivos", tipo="puerto", destino="archivos", puerto="445")
    assert 'value="445"' in admin.get("/servicios/1/editar").text
    assert enviar(admin, "/servicios/1/editar", **WEB, puerto="445").status_code == 303
    [servicio] = todos(conexion)
    assert (servicio["nombre"], servicio["tipo"], servicio["puerto"]) == ("Web", "web", None)


def test_pausar_y_reanudar(admin, conexion):
    enviar(admin, "/servicios/nuevo", **WEB)
    enviar(admin, "/servicios/1/pausar", desde="/")
    assert todos(conexion)[0]["pausado"]
    assert "En pausa" in admin.get("/").text
    enviar(admin, "/servicios/1/reanudar", desde="/")
    assert not todos(conexion)[0]["pausado"]


def test_borrar_pide_confirmacion(admin, conexion):
    enviar(admin, "/servicios/nuevo", **WEB)
    assert "No se puede deshacer" in admin.get("/servicios/1/borrar").text
    assert len(todos(conexion)) == 1
    enviar(admin, "/servicios/1/borrar")
    assert todos(conexion) == []


@pytest.mark.parametrize("numero", ["99", "0", "-1", "99999999999", "abc"])
def test_servicio_que_no_existe(admin, numero):
    assert admin.get(f"/servicios/{numero}/editar").status_code == 404


def test_el_texto_no_se_interpreta_como_html(admin):
    enviar(admin, "/servicios/nuevo", **WEB | {"nombre": "<script>x</script>"})
    assert "<script>" not in admin.get("/").text


def test_ejemplos(conexion):
    assert ejemplos.cargar(conexion) == 5
    assert ejemplos.cargar(conexion) == 0
