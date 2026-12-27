import asyncio
import ssl
import time

import pytest

from centinela import comprobaciones
from centinela.comprobaciones import comprobar


def probar(tipo, destino="127.0.0.1", respuesta=b""):
    """Levanta un servidor que contesta `respuesta` y lo comprueba."""

    async def atender(lector, escritor):
        if respuesta is None:
            await asyncio.sleep(1)
        elif respuesta:
            await lector.readuntil(b"\r\n\r\n")
            escritor.write(respuesta)
        escritor.close()

    async def main():
        async with await asyncio.start_server(atender, "127.0.0.1", 0) as servidor:
            puerto = servidor.sockets[0].getsockname()[1]
            url = f"http://127.0.0.1:{puerto}/"
            return await comprobar(
                {"tipo": tipo, "destino": url if tipo == "web" else destino, "puerto": puerto}
            )

    return asyncio.run(main())


def http(codigo):
    return f"HTTP/1.1 {codigo} X\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode()


@pytest.mark.parametrize("codigo, estado", [(200, "bien"), (404, "fallo"), (500, "fallo")])
def test_web(codigo, estado):
    resultado = probar("web", respuesta=http(codigo))
    assert (resultado.estado, resultado.detalle) == (estado, f"Respuesta {codigo}")


def test_web_que_no_contesta(monkeypatch):
    monkeypatch.setattr(comprobaciones, "ESPERA", 0.3)
    resultado = probar("web", respuesta=None)
    assert resultado.estado == "fallo"
    assert "No contesta" in resultado.detalle
    assert 250 <= resultado.ms < 900


def test_web_que_no_habla_http():
    assert probar("web", respuesta=b"hola\r\n\r\n").estado == "fallo"


def test_puerto_abierto():
    assert probar("puerto").estado == "bien"


@pytest.mark.parametrize("tipo, destino", [("puerto", "127.0.0.1"), ("web", "http://127.0.0.1:1")])
def test_puerto_cerrado(tipo, destino):
    resultado = asyncio.run(comprobar({"tipo": tipo, "destino": destino, "puerto": 1}))
    assert (resultado.estado, resultado.detalle) == ("fallo", "Conexión rechazada")


@pytest.mark.parametrize("destino, estado", [("localhost", "bien"), ("no-existe.invalid", "fallo")])
def test_dns(destino, estado):
    assert asyncio.run(comprobar({"tipo": "dns", "destino": destino})).estado == estado


@pytest.mark.parametrize("dias, estado, texto", [
    (0, "aviso", "Caduca hoy"),
    (1, "aviso", "Caduca en 1 día"),
    (14, "aviso", "Caduca en 14 días"),
    (15, "bien", "Caduca en 15 días"),
])
def test_certificado_que_caduca(monkeypatch, dias, estado, texto):
    async def caducidad(dominio):
        return time.time() + dias * 86400 + 60

    monkeypatch.setattr(comprobaciones, "leer_caducidad", caducidad)
    resultado = asyncio.run(comprobar({"tipo": "certificado", "destino": "a.example"}))
    assert (resultado.estado, resultado.detalle) == (estado, texto)


@pytest.mark.parametrize("codigo, texto", [(10, "ha caducado"), (18, "no es de confianza")])
def test_certificado_no_valido(monkeypatch, codigo, texto):
    async def caducidad(dominio):
        error = ssl.SSLCertVerificationError()
        error.verify_code = codigo
        raise error

    monkeypatch.setattr(comprobaciones, "leer_caducidad", caducidad)
    resultado = asyncio.run(comprobar({"tipo": "certificado", "destino": "a.example"}))
    assert resultado.estado == "fallo"
    assert texto in resultado.detalle


def test_un_error_inesperado_no_para_la_vigilancia(monkeypatch):
    async def roto(servicio):
        raise ValueError

    monkeypatch.setitem(comprobaciones.COMPROBACIONES, "dns", roto)
    resultado = asyncio.run(comprobar({"tipo": "dns", "destino": "a.example"}))
    assert resultado.detalle == "No se ha podido comprobar"
