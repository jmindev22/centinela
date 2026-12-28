import ipaddress
import re
from urllib.parse import urlsplit

TIPOS = {
    "web": "Web",
    "puerto": "Puerto",
    "dns": "DNS",
    "certificado": "Certificado",
}

PRIORIDADES = {1: "Crítica", 2: "Alta", 3: "Media", 4: "Baja"}

PARTE = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?", re.IGNORECASE)


def es_nombre(texto):
    return len(texto) <= 253 and all(PARTE.fullmatch(p) for p in texto.split("."))


def es_ip(texto):
    try:
        ipaddress.ip_address(texto)
    except ValueError:
        return False
    return True


def es_url(texto):
    try:
        url = urlsplit(texto)
        url.port  # Falla si el puerto no es válido.
    except ValueError:
        return False
    return (
        url.scheme in ("http", "https")
        and not url.username
        and not re.search(r"\s", texto)
        and bool(url.hostname)
        and (es_nombre(url.hostname) or es_ip(url.hostname))
    )


def validar(nombre, tipo, destino, puerto, prioridad):
    """Devuelve los datos limpios y la lista de errores."""
    datos = {
        "nombre": nombre.strip(),
        "tipo": tipo,
        "destino": destino.strip(),
        "puerto": None,
        "prioridad": None,
    }
    destino = datos["destino"]
    errores = []

    if not 1 <= len(datos["nombre"]) <= 80:
        errores.append("Escribe un nombre de 80 caracteres como máximo.")

    if tipo not in TIPOS:
        errores.append("Elige un tipo de la lista.")
    elif tipo == "web" and not (len(destino) <= 500 and es_url(destino)):
        errores.append("Escribe la dirección completa, por ejemplo https://www.ejemplo.com.")
    elif tipo == "puerto" and not (es_nombre(destino) or es_ip(destino)):
        errores.append("Escribe el nombre o la IP del equipo, sin http:// ni puerto.")
    elif tipo in ("dns", "certificado") and (es_ip(destino) or not es_nombre(destino)):
        errores.append("Escribe solo el dominio, por ejemplo www.ejemplo.com.")

    if tipo == "puerto":
        puerto = puerto.strip()
        if re.fullmatch(r"[0-9]{1,5}", puerto) and 1 <= int(puerto) <= 65535:
            datos["puerto"] = int(puerto)
        else:
            errores.append("Escribe un puerto entre 1 y 65535.")

    if prioridad in map(str, PRIORIDADES):
        datos["prioridad"] = int(prioridad)
    else:
        errores.append("Elige una prioridad de la lista.")

    return datos, errores
