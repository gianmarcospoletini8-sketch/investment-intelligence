FROM python:3.12-slim
WORKDIR /app

# Client PostgreSQL 16 (stessa versione del server, per pg_dump) e GnuPG per i backup cifrati.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl gnupg \
 && install -d /usr/share/postgresql-common/pgdg \
 && curl -fsSL -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc \
      https://www.postgresql.org/media/keys/ACCC4CF8.asc \
 && echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt $(. /etc/os-release && echo $VERSION_CODENAME)-pgdg main" \
      > /etc/apt/sources.list.d/pgdg.list \
 && apt-get update \
 && apt-get install -y --no-install-recommends postgresql-client-16 \
 && apt-get clean

RUN useradd --create-home app
# Cartella dei backup di proprieta' di app: un volume Docker montato qui ne eredita i permessi.
RUN install -d -o app -g app /backups
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir ".[unofficial]"
COPY alembic.ini ./
COPY migrations ./migrations
USER app
EXPOSE 8000
CMD ["uvicorn", "iip.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
