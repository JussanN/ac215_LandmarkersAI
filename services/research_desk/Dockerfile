# Assemble a Python image with the same uv release used to generate the service lock.
# Start from a slim Python 3.12 base image.
FROM python:3.12-slim
# Copy the pinned uv executable into the runtime image.
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /bin/uv

# Configure Python and uv to run the Desk from its locked virtual environment.
# Line 1 of 5 below: Suppress Python bytecode writes in the container filesystem.
# Line 2 of 5 below: Flush Python logs promptly for the Compose log viewer.
# Line 3 of 5 below: Default to the saved demo unless Compose selects live mode.
# Line 4 of 5 below: Copy installed files when uv links packages into this image.
# Line 5 of 5 below: Put the Desk's virtual environment first in the executable search path.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DESK_MODE=demo \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"
# Make /app the destination for dependency files and the runtime working directory.
WORKDIR /app
# Copy dependency metadata first so source edits can reuse the dependency layer.
COPY pyproject.toml uv.lock ./
# Sync locked runtime packages including the live provider SDK, omitting dev packages and project installation.
RUN uv sync --locked --extra live --no-dev --no-install-project
# Copy the source and browser data, then run a single ASGI worker for session-local results.
# Place the Python modules and saved sample under the service's import path.
COPY *.py sample.json ./services/research_desk/
# Include the curated comparison data loaded by the application.
COPY data/ ./services/research_desk/data/
# Include the proposal page, chat window and other browser assets.
COPY ui/ ./services/research_desk/ui/
# Set the image's default runtime user and group to the unprivileged numeric ID 65534.
USER 65534:65534
# Document the HTTP port used by the service.
EXPOSE 18100
# Start the Desk ASGI app on all container interfaces with a single worker owning its in-memory result store.
CMD ["python", "-m", "uvicorn", "services.research_desk.app:app", "--host", "0.0.0.0", "--port", "18100", "--workers", "1"]
