FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl fuse3 gpg git util-linux \
    && install -d -m 0755 /usr/share/keyrings \
    && curl -fsSL https://packages.cloud.google.com/apt/doc/apt-key.gpg \
       | gpg --dearmor -o /usr/share/keyrings/google-cloud.gpg \
    && echo "deb [signed-by=/usr/share/keyrings/google-cloud.gpg] https://packages.cloud.google.com/apt cloud-sdk main" \
       > /etc/apt/sources.list.d/google-cloud-sdk.list \
    && echo "deb [signed-by=/usr/share/keyrings/google-cloud.gpg] https://packages.cloud.google.com/apt gcsfuse-bookworm main" \
       > /etc/apt/sources.list.d/gcsfuse.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends gcsfuse google-cloud-cli \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv

COPY data/ingestion/pyproject.toml data/ingestion/uv.lock /tmp/ingestion/
RUN uv sync --project /tmp/ingestion --locked --no-install-project

COPY data/preparation/pyproject.toml data/preparation/uv.lock /tmp/preparation/
RUN uv sync --project /tmp/preparation --locked --no-install-project

COPY . /app
# Compose mounts the checkout at /app, so the commands used as the image
# entrypoint must live outside /app and cannot be symlinks back into it.
RUN install -m 0755 /app/data/docker/gcs-entrypoint.sh /usr/local/bin/gcs-entrypoint \
    && install -m 0755 /app/data/docker/data-command.sh /usr/local/bin/data-command

ENTRYPOINT ["gcs-entrypoint"]
CMD ["/bin/sh"]
