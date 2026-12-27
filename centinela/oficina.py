"""Oficina simulada para probar Centinela: python -m centinela.oficina."""

import asyncio

EQUIPOS = [
    ("Web de la empresa", 8081),
    ("Servidor de archivos", 8082),
    ("Impresora de recepción", 8083),
]

PAGINA = b"<!doctype html><title>Oficina</title><h1>Web de la empresa</h1>"
RESPUESTA = (
    b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n"
    b"Content-Length: %d\r\nConnection: close\r\n\r\n" % len(PAGINA)
) + PAGINA


async def atender(lector, escritor):
    try:
        if escritor.get_extra_info("sockname")[1] == EQUIPOS[0][1]:
            await asyncio.wait_for(lector.readuntil(b"\r\n\r\n"), 5)
            escritor.write(RESPUESTA)
            await escritor.drain()
    except (OSError, EOFError, TimeoutError, asyncio.LimitOverrunError):
        pass
    finally:
        escritor.close()


async def cambiar(encendidos, puerto):
    if puerto in encendidos:
        servidor = encendidos.pop(puerto)
        servidor.close()
    else:
        encendidos[puerto] = await asyncio.start_server(atender, "127.0.0.1", puerto)


def mostrar(encendidos):
    print()
    for numero, (nombre, puerto) in enumerate(EQUIPOS, 1):
        print(f"  {numero}. {nombre}: {'encendido' if puerto in encendidos else 'APAGADO'}")
    print("Escribe un número para apagar o encender, o «salir».")


async def main():
    encendidos = {}
    for _, puerto in EQUIPOS:
        await cambiar(encendidos, puerto)
    while True:
        mostrar(encendidos)
        orden = (await asyncio.to_thread(input, "> ")).strip().lower()
        if orden == "salir":
            break
        if orden in ("1", "2", "3"):
            await cambiar(encendidos, EQUIPOS[int(orden) - 1][1])


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, EOFError):
        pass
    except OSError:
        print("No se puede abrir la oficina: puede que ya esté en marcha en otra ventana.")
