"""Comandos de Centinela: python -m centinela <comando>."""

import argparse
import getpass
import sys

import psycopg
from dotenv import load_dotenv

from . import db, ejemplos, seguridad

MINIMO = 10


def crear_tablas(conexion):
    try:
        db.crear_tablas(conexion)
    except psycopg.errors.DuplicateTable:
        sys.exit("Las tablas ya existen.")
    print("Tablas creadas.")


def guardar_admin(conexion, usuario, contrasena):
    conexion.execute(
        "INSERT INTO administrador (usuario, contrasena) VALUES (%s, %s)"
        " ON CONFLICT (id) DO UPDATE"
        " SET usuario = excluded.usuario, contrasena = excluded.contrasena",
        (usuario, seguridad.crear_hash(contrasena)),
    )
    conexion.commit()


def crear_admin(conexion):
    if conexion.execute("SELECT 1 FROM administrador").fetchone():
        print("Ya hay una cuenta: se cambiarán su usuario y su contraseña.")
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


COMANDOS = {
    "crear-tablas": crear_tablas,
    "crear-admin": crear_admin,
    "cargar-ejemplos": cargar_ejemplos,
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
