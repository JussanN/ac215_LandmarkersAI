FROM python:3.12-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    PYTHONPATH=/app

WORKDIR /app

COPY services/property_resolver/pyproject.toml services/property_resolver/uv.lock ./
RUN uv sync --locked --no-install-project

COPY data/ ./data/

# Create and copy application source code into the property_resolver package directory
RUN mkdir -p /app/property_resolver
COPY services/property_resolver/ /app/property_resolver/

RUN uv sync --locked

# Run as a non-root user
RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app

USER appuser

# Cloud Run injects the PORT environment variable (defaults to 8080 if testing locally)
ENV PORT=8080
EXPOSE 8080

# Use sh -c so that the $PORT environment variable expands correctly at runtime
CMD ["sh", "-c", "uv run --no-sync uvicorn property_resolver.app:app --host 0.0.0.0 --port ${PORT}"]