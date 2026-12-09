FROM python:3.12-slim

# Install curl for health checks
RUN apt-get update && \
    apt-get install -y --no-install-recommends curl && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    PYTHONPATH=/app \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

COPY services/property_resolver/pyproject.toml services/property_resolver/uv.lock ./
RUN uv sync --locked --no-install-project

# Install test & lint utilities in container virtualenv
RUN uv pip install black flake8 pytest pytest-cov httpx requests pandas

COPY data/ ./data/

# Copy only this service; other services do not affect the Resolver image.
COPY services/__init__.py ./services/
COPY services/property_resolver/ ./services/property_resolver/
RUN ln -s /app/services/property_resolver /app/property_resolver
COPY tests/__init__.py ./tests/
COPY tests/property_resolver/ ./tests/property_resolver/
COPY pytest.ini ./

# Run as a non-root user
RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app

USER appuser

# Cloud Run injects the PORT environment variable (defaults to 8080 if testing locally)
ENV PORT=8080
EXPOSE 8080

# Use sh -c so that the $PORT environment variable expands correctly at runtime
CMD ["sh", "-c", "uv run --no-sync uvicorn property_resolver.app:app --host 0.0.0.0 --port ${PORT}"]
