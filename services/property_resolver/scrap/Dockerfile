FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONPATH=/app \
    PATH="/app/services/property_resolver/.venv/bin:$PATH"

WORKDIR /app

RUN pip install --no-cache-dir uv

# Copy dependency files first.
COPY services/property_resolver/pyproject.toml \
     services/property_resolver/uv.lock \
     services/property_resolver/

RUN uv sync \
    --project services/property_resolver \
    --locked \
    --no-install-project

# Copy the resolver source code.
COPY services/property_resolver ./services/property_resolver

EXPOSE 8000

CMD ["uvicorn","services.property_resolver.app:app","--host","0.0.0.0","--port","8000"]
