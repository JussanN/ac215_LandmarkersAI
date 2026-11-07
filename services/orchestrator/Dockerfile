FROM python:3.12-slim

# Install uv package manager
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    PYTHONPATH=/app

WORKDIR /app

# Copy dependency manifest and install system-wide
COPY services/orchestrator/pyproject.toml ./
RUN uv pip install --system --no-cache -r pyproject.toml

# Copy project files needed for proposal preparation & CatBoost inference
COPY data/ ./data/
COPY modeling/ ./modeling/
COPY artifacts/models/ ./artifacts/models/
COPY services/property_resolver/ ./services/property_resolver/
COPY services/orchestrator/ ./services/orchestrator/

# Run as a non-root user
RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app

USER appuser

ENV PORT=8080
EXPOSE 8080

# Use PYTHONPATH=/app so Uvicorn cleanly discovers services.orchestrator.app:app
CMD ["sh", "-c", "uvicorn services.orchestrator.app:app --host 0.0.0.0 --port ${PORT}"]