FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

# Las dependencias van antes que el código: si no cambian, no se reinstalan.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY centinela centinela

# La aplicación no necesita permisos de administrador.
RUN useradd --system centinela
USER centinela

EXPOSE 8000
CMD ["sh", "-c", "python -m centinela preparar && exec uvicorn centinela.main:app --host 0.0.0.0"]
