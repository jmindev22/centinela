"""Comandos de Centinela: python -m centinela <comando>."""

import argparse
import asyncio
import getpass
import sys

import psycopg
from dotenv import load_dotenv

from . import db, ejemplos, gestor, seguridad

MINIMO = 10


def crear_tablas(conexion):
    try:
        db.crear_tablas(conexion)
    except psycopg.errors.DuplicateTable:
        sys.exit("Las tablas ya existen.")
    print("Tablas creadas.")


def preparar(conexion):
    """Crea las tablas solo si faltan: se puede ejecutar en cada arranque."""
    if conexion.execute("SELECT to_regclass('administrador') AS tabla").fetchone()["tabla"]:
        print("Las tablas ya estaban creadas.")
    else:
        crear_tablas(conexion)


def guardar_admin(conexion, usuario, contrasena):
    conexion.execute(
        "INSERT INTO administrador (usuario, contrasena) VALUES (%s, %s)"
        " ON CONFLICT (id) DO UPDATE"
        " SET usuario = excluded.usuario, contrasena = excluded.contrasena,"
        " sesion = excluded.sesion",
        (usuario, seguridad.crear_hash(contrasena)),
    )
    # Quien puede usar este comando es el dueño: se le quita la espera.
    conexion.execute("DELETE FROM intentos")
    conexion.commit()


def crear_admin(conexion):
    if conexion.execute("SELECT 1 FROM administrador").fetchone():
        print("Ya hay una cuenta: se cambiarán su usuario y su contraseña.")
        print("Las sesiones abiertas se cerrarán.")
    usuario = input("Usuario: ").strip()
    if not usuario:
        sys.exit("El usuario no puede estar vacío.")
    contrasena = getpass.getpass("Contraseña (no se ve al escribir): ")
    if len(contrasena) < MINIMO:
        sys.exit(f"La contraseña debe tener al menos {MINIMO} caracteres.")
    if contrasena != getpass.getpass("Repite la contraseña: "):
        sys.exit("Las contraseñas no coinciden.")
    guardar_admin(conexion, usuario, contrasena)
    print("Cuenta de administrador guardada.")


def cargar_ejemplos(conexion):
    print(f"Servicios de ejemplo añadidos: {ejemplos.cargar(conexion)}.")


def probar_gestor(conexion):
    if not gestor.activo():
        sys.exit("Faltan GESTOR_URL o GESTOR_TOKEN en el archivo .env.")
    try:
        asyncio.run(gestor.probar())
    except (gestor.SinConexion, gestor.Rechazada) as error:
        sys.exit(f"{error}.")
    print("Conexión correcta con el gestor.")


COMANDOS = {
    "crear-tablas": crear_tablas,
    "preparar": preparar,
    "crear-admin": crear_admin,
    "cargar-ejemplos": cargar_ejemplos,
    "probar-gestor": probar_gestor,
}


def main():
    argumentos = argparse.ArgumentParser(prog="python -m centinela")
    argumentos.add_argument("comando", choices=COMANDOS)
    comando = argumentos.parse_args().comando
    load_dotenv()
    try:
        with db.conectar() as conexion:
            COMANDOS[comando](conexion)
    except psycopg.OperationalError:
        sys.exit("No se puede conectar con la base de datos.")


if __name__ == "__main__":
    main()
