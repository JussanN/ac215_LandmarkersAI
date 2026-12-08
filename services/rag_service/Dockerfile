# Use the same Python version for the indexer and serving application.
# Build the RAG dependencies first so edits to frequently changing service code can reuse the dependency layer.
FROM python:3.12-slim
# Install uv as in the existing tutorial-style service image.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
# Keep Python output immediate, avoid bytecode writes, and copy cached uv files safely.
# Line 1 of 3 below: Prevent the Python process from writing bytecode files into the working tree.
# Line 2 of 3 below: Stream Python output immediately so container logs show restoration and query progress.
# Line 3 of 3 below: Copy dependency files when uv populates its environment.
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
# Add the data helpers and RAG modules to the image and define the default service command.
COPY data/ /app/data/
# Copy RAG code and documentation; generated indexes and legacy inputs are excluded from the context.
COPY services/rag_service/ .
COPY tests/rag_service/ /app/rag_service/tests/rag_service/
# Finish the same locked project setup used by the serving image.
RUN uv sync --locked
# Give the configured non-root indexing UID a writable temporary home outside the application files.
RUN useradd --uid 10001 --create-home --home-dir /tmp/rag-home raguser \
    && mkdir -p /tmp/rag-home/.cache/chroma \
    && chown -R raguser:raguser /tmp/rag-home \
    && chmod 1777 /tmp/rag-home /tmp/rag-home/.cache /tmp/rag-home/.cache/chroma
ENV HOME=/tmp/rag-home \
    XDG_CACHE_HOME=/tmp/rag-home/.cache
USER 10001:10001
# Keep normal application startup; Compose overrides this only for the one-shot rag-index service.
CMD ["uv", "run", "--no-sync", "python", "-m", "src.app"]
