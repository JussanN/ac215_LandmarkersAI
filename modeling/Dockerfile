FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONPATH=/app \
    PATH="/app/modeling/.venv/bin:$PATH"

WORKDIR /app
RUN pip install --no-cache-dir uv

COPY modeling/pyproject.toml modeling/uv.lock modeling/
RUN uv sync --project modeling --locked --no-install-project

COPY data ./data
COPY modeling ./modeling
COPY artifacts/feature_selection ./artifacts/feature_selection
RUN uv sync --project modeling --locked

CMD ["python", "-m", "modeling.train_pathway_model", "all"]
