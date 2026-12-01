FROM python:3.12-slim

# Use the same locked modeling dependencies as the training pipeline.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app

WORKDIR /app

COPY modeling/pyproject.toml modeling/uv.lock modeling/
RUN uv sync --project modeling --locked --no-install-project

COPY modeling/ modeling/
COPY model-deploy/model_server.py model-deploy/model_server.py
RUN uv sync --project modeling --locked

EXPOSE 8080

CMD ["uv", "run", "--project", "modeling", "--locked", "python", "model-deploy/model_server.py"]
