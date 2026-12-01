FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONPATH=/app \
    PATH="/app/data/ingestion/.venv/bin:$PATH"

WORKDIR /app

RUN pip install --no-cache-dir uv

# Copy dependency files first.
COPY data/ingestion/pyproject.toml \
     data/ingestion/uv.lock \
     data/ingestion/

RUN uv sync \
    --project data/ingestion \
    --locked \
    --no-install-project

# Ingestion uses the shared data package.
COPY data ./data

# One-time job: download the raw LPC datasets.
CMD ["python","-m","data.ingestion.run_ingestion"]
