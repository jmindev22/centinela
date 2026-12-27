# Oficina inventada. El dominio .example está reservado para ejemplos.
SERVICIOS = [
    ("Web de la empresa", "web", "https://www.oficina.example", None),
    ("Servidor de archivos", "puerto", "archivos.oficina.example", 445),
    ("Impresora de recepción", "puerto", "impresora.oficina.example", 9100),
    ("Nombre de la web en el DNS", "dns", "www.oficina.example", None),
    ("Certificado de la web", "certificado", "www.oficina.example", None),
]


def cargar(conexion):
    """Añade los servicios de ejemplo que falten y dice cuántos ha añadido."""
    añadidos = 0
    for servicio in SERVICIOS:
        añadidos += conexion.execute(
            "INSERT INTO servicios (nombre, tipo, destino, puerto)"
            " VALUES (%s, %s, %s, %s) ON CONFLICT (nombre) DO NOTHING",
            servicio,
        ).rowcount
    conexion.commit()
    return añadidos
