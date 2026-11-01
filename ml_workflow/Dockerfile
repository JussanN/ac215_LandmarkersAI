FROM python:3.12-slim

# Install uv for reproducible dependency management.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONPATH=/app

WORKDIR /app

# Use the existing modeling project environment.
COPY modeling/pyproject.toml modeling/uv.lock modeling/

RUN uv sync \
    --project modeling \
    --locked \
    --no-install-project

# Copy the existing modeling and data code.
COPY data/ data/
COPY modeling/ modeling/
COPY ml_workflow/ ml_workflow/

# Finish installing the project environment.
RUN uv sync \
    --project modeling \
    --locked

CMD ["python", "-m", "ml_workflow.component_runner"]