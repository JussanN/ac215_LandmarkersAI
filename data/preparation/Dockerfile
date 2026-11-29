FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONPATH=/app \
    PATH="/app/data/preparation/.venv/bin:$PATH"

WORKDIR /app

RUN pip install --no-cache-dir uv

# Copy dependency files first.
COPY data/preparation/pyproject.toml \
     data/preparation/uv.lock \
     data/preparation/

RUN uv sync \
    --project data/preparation \
    --locked \
    --no-install-project

# Preparation uses normalization, query, and ingestion-related code.
COPY data ./data

# The Compose file can override this with the full preparation sequence.
CMD ["python","-m","data.preparation.prepare_buildings"]
