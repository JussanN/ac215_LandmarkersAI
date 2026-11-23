# Use the same Python version for the indexer and serving application.
FROM python:3.12-slim
# Install uv as in the existing tutorial-style service image.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
# Keep Python output immediate, avoid bytecode writes, and copy cached uv files safely.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy
# Preserve the existing import paths for src.chunker and src.rag_index.
WORKDIR /app/rag_service
ENV PATH="/app/rag_service/.venv/bin:$PATH" \
    PYTHONPATH="/app/rag_service"
# Install the complete locked environment before copying frequently changed source files.
COPY services/rag_service/pyproject.toml services/rag_service/uv.lock ./
# Install declared dependencies, including DVC/GCS support, without installing the local project yet.
RUN uv sync --locked --no-install-project
# Preserve existing serving imports; .dockerignore excludes downloaded datasets and credentials.
COPY data/ /app/data/
# Copy RAG code and documentation; generated indexes and legacy inputs are excluded from the context.
COPY services/rag_service/ .
COPY tests/rag_service/ /app/rag_service/tests/rag_service/
# Finish the same locked project setup used by the serving image.
RUN uv sync --locked
# Give the configured non-root indexing UID a writable temporary home outside the application files.
RUN mkdir -p /tmp/rag-home/.cache/chroma && chmod 1777 /tmp/rag-home /tmp/rag-home/.cache
# Keep normal application startup; Compose overrides this only for the one-shot rag-index service.
CMD ["uv", "run", "--no-sync", "python", "-m", "src.app"]
