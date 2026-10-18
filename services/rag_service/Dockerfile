FROM python:3.12-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

WORKDIR /app/rag_service

# Copy manifests and sync dependencies
COPY services/rag_service/pyproject.toml services/rag_service/uv.lock ./
RUN uv sync --locked --no-install-project

# Copy data and code
COPY data/ /app/data/
COPY services/rag_service/ .

# Final project sync
RUN uv sync --locked

RUN echo "Building RAG service container..."

# Default execution command
CMD ["uv", "run", "--no-sync", "python", "-m", "src.app"]