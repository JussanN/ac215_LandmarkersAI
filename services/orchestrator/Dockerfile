
FROM python:3.12-slim

# Install uv package manager
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    PYTHONPATH=/app

WORKDIR /app

# Make the virtual environment executables available
ENV PATH="/app/.venv/bin:$PATH"

# Copy dependency manifests and install locked dependencies
COPY services/orchestrator/pyproject.toml services/orchestrator/uv.lock ./
RUN uv sync --locked --no-install-project

# Copy project files needed for proposal preparation
COPY data/ ./data/
COPY modeling/ ./modeling/
COPY artifacts/models/ ./artifacts/models/
COPY services/property_resolver/ ./services/property_resolver/
COPY services/orchestrator/ ./services/orchestrator/

# Copy automated tests into the container
COPY tests/orchestrator/ /app/tests/orchestrator/

# Run as a non-root user
RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app

USER appuser

ENV PORT=8080
EXPOSE 8080

# Use PYTHONPATH=/app so Uvicorn discovers services.orchestrator.app:app
CMD ["sh", "-c", "uvicorn services.orchestrator.app:app --host 0.0.0.0 --port ${PORT}"]
