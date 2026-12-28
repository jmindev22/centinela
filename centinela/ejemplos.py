# Los tres primeros los imita oficina.py. example.com es una web real,
# mantenida para usarse en ejemplos.
SERVICIOS = [
    ("Web de la empresa", "web", "http://127.0.0.1:8081", None, 1),
    ("Servidor de archivos", "puerto", "127.0.0.1", 8082, 2),
    ("Impresora de recepción", "puerto", "127.0.0.1", 8083, 4),
    ("Nombre de la web en el DNS", "dns", "example.com", None, 2),
    ("Certificado de la web", "certificado", "example.com", None, 3),
]


def cargar(conexion):
    """Añade los servicios de ejemplo que falten y dice cuántos ha añadido."""
    añadidos = 0
    for servicio in SERVICIOS:
        añadidos += conexion.execute(
            "INSERT INTO servicios (nombre, tipo, destino, puerto, prioridad)"
            " VALUES (%s, %s, %s, %s, %s) ON CONFLICT (nombre) DO NOTHING",
            servicio,
        ).rowcount
    conexion.commit()
    return añadidos
