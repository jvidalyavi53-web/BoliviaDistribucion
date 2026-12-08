# Imagen de la API de BoliviaDistribucion (FastAPI). La usa docker/compose.prod.yml.
# Corre como usuario sin privilegios. Al iniciar, crear_usuarios.py crea los usuarios en el
# volumen /srv/datos, cada uno con su clave aleatoria (solo la primera vez; nunca en la imagen).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    API_USUARIOS=/srv/datos/usuarios.json

WORKDIR /srv/api
RUN useradd --create-home --uid 10001 api && mkdir -p /srv/datos && chown api:api /srv/datos

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY crear_usuarios.py ./

USER api
EXPOSE 8000
CMD ["sh", "-c", "python crear_usuarios.py && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=*"]
