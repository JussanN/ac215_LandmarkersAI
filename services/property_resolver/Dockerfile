
FROM python:3.12-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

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

EXPOSE 8000

CMD ["uv", "run", "--no-sync", "uvicorn", "property_resolver.app:app", "--host", "0.0.0.0", "--port", "8000"]
