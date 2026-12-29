# Centinela

[![Pruebas](https://github.com/jmindev22/centinela/actions/workflows/pruebas.yml/badge.svg?branch=main)](https://github.com/jmindev22/centinela/actions/workflows/pruebas.yml)

Monitor de red y servicios para una oficina pequeña. Comprueba cada minuto que las webs, los equipos, los nombres DNS y los certificados funcionan. Cuando algo se cae, abre una incidencia en mi [Gestor de incidencias](https://github.com/jmindev22/gestor-incidencias).

Es un proyecto personal para practicar redes, Python y la conexión entre aplicaciones. No está publicado en internet: se instala en local.

![Portada de Centinela: un faro vigila cinco barcos, uno por servicio, y la impresora está caída](capturas/portada.png)

Cada servicio es un barco. El faro ilumina el mar y, si un servicio se cae, su barco lanza una bengala. Debajo, el anillo de cada ojo de buey muestra las últimas 24 horas, y el agua, el tiempo que ha estado disponible. Las capturas usan datos de ejemplo.

## Qué comprueba

| Tipo | Funciona si |
|---|---|
| Web | Responde con un código menor que 400 |
| Puerto | Acepta conexiones TCP |
| DNS | El nombre apunta a una dirección |
| Certificado | Es válido; avisa si caduca en 14 días o menos |

- Cada comprobación espera 5 segundos como máximo, y todas se hacen a la vez.
- Un fallo suelto no da la alarma: hay caída cuando falla 3 veces seguidas.
- La página se actualiza sola, y un servicio se puede pausar mientras se arregla.
- El historial se guarda durante 30 días.

<details>
<summary>Ver el historial de caídas</summary>

![Historial de caídas, con su duración, su motivo y el enlace a su incidencia](capturas/caidas.png)

</details>

## Conexión con el gestor de incidencias

Al confirmarse una caída, Centinela crea una incidencia por la API del gestor, con la prioridad que se haya elegido para ese servicio.

![Incidencia abierta por Centinela, vista en el gestor](capturas/incidencia.png)

- **Si el gestor está apagado,** la caída queda pendiente y se reintenta cada minuto mientras siga abierta.
- **Si se pierde la respuesta,** no se crea dos veces: cada caída lleva una referencia y antes se busca en el gestor.
- **Al recuperarse el servicio,** la incidencia sigue abierta para que la revise un técnico.

La conexión es opcional. Sin ella, Centinela vigila igual.

## Tecnologías

- **Aplicación:** Python, FastAPI, asyncio y HTTPX
- **Base de datos:** PostgreSQL, con SQL escrito a mano y psycopg
- **Interfaz:** plantillas Jinja, CSS y SVG propios, y JavaScript sin librerías
- **Pruebas y despliegue:** pytest, Docker y GitHub Actions

## Instalación con Docker

Los comandos son para PowerShell.

1. Copia `.env.example` como `.env` y cambia `SECRET_KEY` por un texto largo y aleatorio:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Arranca Centinela y su base de datos:

   ```powershell
   docker compose up --build -d
   ```

3. Crea la cuenta de administrador:

   ```powershell
   docker compose exec web python -m centinela crear-admin
   ```

La aplicación queda disponible en http://127.0.0.1:8000, solo desde ese equipo.

## Instalación sin Docker

Necesitas Python 3.14 y PostgreSQL 17, con su carpeta `bin` en el PATH.

1. Crea el entorno virtual e instala las dependencias:

   ```powershell
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   ```

2. Crea el usuario y las bases de datos de desarrollo:

   ```powershell
   psql -U postgres -h localhost -f sql/crear_bd.sql
   ```

3. Copia `.env.example` como `.env` y cambia `SECRET_KEY` por un texto largo y aleatorio:

   ```powershell
   Copy-Item .env.example .env
   ```

4. Crea las tablas y la cuenta de administrador:

   ```powershell
   .venv\Scripts\python -m centinela crear-tablas
   .venv\Scripts\python -m centinela crear-admin
   ```

5. Arranca la aplicación y abre http://127.0.0.1:8000:

   ```powershell
   .venv\Scripts\python -m uvicorn centinela.main:app
   ```

## Probarlo con una oficina simulada

El proyecto incluye una oficina de mentira, con una web, un servidor de archivos y una impresora que se pueden apagar y encender:

```powershell
.venv\Scripts\python -m centinela cargar-ejemplos
.venv\Scripts\python -m centinela.oficina
```

Con Docker, los mismos comandos empiezan por `docker compose exec web python` en lugar de `.venv\Scripts\python`.

Al apagar la impresora, Centinela tarda unos 3 minutos en confirmar la caída. El botón «Comprobar ahora» lo adelanta.

## Conectar el gestor

1. En el gestor, crea una cuenta de empleado para Centinela y, desde ella, un token en «Mi cuenta».
2. Escribe el token en `GESTOR_TOKEN`, dentro de `.env`, y reinicia Centinela.
3. Comprueba la conexión, sin crear ninguna incidencia:

   ```powershell
   .venv\Scripts\python -m centinela probar-gestor
   ```

## Seguridad

- La contraseña se guarda con scrypt, y cambiarla cierra las sesiones abiertas.
- Tras 5 intentos fallidos desde la misma IP hay que esperar 15 minutos.
- Los formularios llevan un código contra CSRF, y la política de contenido (CSP) solo permite archivos propios.
- El contenedor no se ejecuta como administrador y la base de datos no se abre al exterior.
- La cuenta de Centinela en el gestor es de empleado: no puede ver ni gestionar las incidencias de los demás.

## Pruebas

GitHub Actions las pasa en cada subida a `main` y en cada pull request, y además arranca la aplicación con Docker. En local usan la base de datos `centinela_test`, así que no tocan los datos de desarrollo.

```powershell
.venv\Scripts\python -m pytest
```

## Limitaciones

- Solo vigila mientras está encendido, y no avisa si se apaga él mismo.
- Hay una sola cuenta de administrador.
- Los avisos llegan al gestor; no envía correos.
- Funciona por HTTP: para usarlo desde otros equipos habría que ponerle HTTPS delante.
- Con Docker, el límite de intentos puede ver todas las conexiones con la misma IP.
