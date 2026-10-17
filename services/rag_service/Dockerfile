FROM python:3.12-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

    # Run as a non-root security user
RUN useradd --create-home --uid 10001 appuser
WORKDIR /app/rag_service
RUN chown -R appuser:appuser /app

USER appuser

# Copy manifests and sync dependencies
COPY --chown=appuser:appuser services/rag_service/pyproject.toml services/rag_service/uv.lock ./
RUN uv sync --locked --no-install-project

# Copy data and code with ownership already set
COPY --chown=appuser:appuser data/ /app/data/
COPY --chown=appuser:appuser services/rag_service/ .

# Final project sync
RUN uv sync --locked

RUN echo "Building RAG service container..."

# Default execution command
CMD ["uv", "run", "--no-sync", "python", "-m", "src.app"]