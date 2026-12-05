FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install ".[postgres]"

COPY alembic.ini ./
COPY migraciones ./migraciones
COPY miniapp ./miniapp

EXPOSE 8000

CMD ["uvicorn", "cafetur.servidor:app", "--host", "0.0.0.0", "--port", "8000"]
