FROM python:3.12-slim
WORKDIR /app
RUN useradd --create-home app
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir .
COPY alembic.ini ./
COPY migrations ./migrations
USER app
EXPOSE 8000
CMD ["uvicorn", "iip.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
