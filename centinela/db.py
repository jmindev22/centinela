import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row


def conectar():
    return psycopg.connect(
        os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=3
    )


def get_db():
    """Da una conexión a cada petición y la cierra al terminar."""
    conexion = conectar()
    try:
        yield conexion
    finally:
        conexion.close()


def crear_tablas(conexion):
    esquema = Path(__file__).with_name("esquema.sql").read_text(encoding="utf-8")
    conexion.execute(esquema)
    conexion.commit()
