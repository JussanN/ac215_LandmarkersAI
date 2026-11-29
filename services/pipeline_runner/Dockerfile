FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONPATH=/app \
    PATH="/app/services/pipeline_runner/.venv/bin:$PATH"

WORKDIR /app

RUN pip install --no-cache-dir uv

# Copy dependency files first for Docker layer caching.
COPY services/pipeline_runner/pyproject.toml \
     services/pipeline_runner/uv.lock \
     services/pipeline_runner/

RUN uv sync \
    --project services/pipeline_runner \
    --locked \
    --no-install-project

# Copy the code and model dependencies used by the orchestrator.
COPY data ./data
COPY modeling ./modeling
COPY services/property_resolver ./services/property_resolver
COPY services/pipeline_runner ./services/pipeline_runner

# The trained model is mounted by Compose, but copying it here also
# allows the image to work when the artifact is present at build time.
COPY artifacts/models ./artifacts/models

RUN uv sync \
    --project services/pipeline_runner \
    --locked

EXPOSE 8000

CMD ["uvicorn", "services.pipeline_runner.app:app", "--host", "0.0.0.0", "--port", "8000"]
