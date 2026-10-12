FROM ghcr.io/astral-sh/uv:0.12.23 AS uv
FROM python:3.12-slim

COPY --from=uv /uv /uvx /bin/
ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    RAG_DATA_DIR=/app/var
WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY . .
RUN uv sync --locked --no-dev && mkdir -p /app/var /app/input-datasets

EXPOSE 8000
ENTRYPOINT ["landmarkers-rag"]
CMD ["serve", "--host", "0.0.0.0", "--port", "8000"]
