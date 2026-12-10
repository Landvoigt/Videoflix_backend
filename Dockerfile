FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DJANGO_SETTINGS_MODULE=videoflix.settings \
    DEBUG=False

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg gettext nano \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home app
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=app:app . .
RUN mkdir -p media static && chown app:app media static
USER app

EXPOSE 8002

ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
CMD ["web"]
