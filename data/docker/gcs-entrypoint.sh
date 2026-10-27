#!/bin/sh
# Mount the mutable GCS data prefix at the ordinary repository dataset path.
set -eu

for name in GCS_BUCKET_NAME GCS_DATA_PREFIX GOOGLE_APPLICATION_CREDENTIALS; do
    eval "value=\${$name:-}"
    if [ -z "$value" ]; then
        echo "Missing required environment variable: $name" >&2
        exit 2
    fi
done

case "$GCS_DATA_PREFIX" in
    /*|*..*)
        echo "GCS_DATA_PREFIX must be a relative prefix without '..'" >&2
        exit 2
        ;;
esac

if [ ! -r "$GOOGLE_APPLICATION_CREDENTIALS" ]; then
    echo "Credential file is not readable: $GOOGLE_APPLICATION_CREDENTIALS" >&2
    exit 2
fi

# The mounted file is a developer's Application Default Credentials (ADC),
# created by `gcloud auth application-default login`. gcsfuse and DVC discover
# it through GOOGLE_APPLICATION_CREDENTIALS; do not activate a service account.
mkdir -p /mnt/gcs_data
gcsfuse --implicit-dirs "$GCS_BUCKET_NAME" /mnt/gcs_data

live_dir="/mnt/gcs_data/$GCS_DATA_PREFIX"
mkdir -p "$live_dir/raw" "$live_dir/prepared" "$live_dir/modeling"
mkdir -p /app/data/datasets
mount --bind "$live_dir" /app/data/datasets

# RAG source documents live outside the mutable model-data prefix, but expose
# them below the same pipeline path so DVC can snapshot their content safely.
rag_dir="/mnt/gcs_data/rag"
mkdir -p "$rag_dir/lpc_rules" /app/data/datasets/rag
mount --bind "$rag_dir" /app/data/datasets/rag

if [ "${DVC_DISPOSABLE_CACHE:-}" = "1" ]; then
    mkdir -p /tmp/dvc-cache
    # Global configuration lives in the disposable container filesystem.  Do
    # not create .dvc/config.local in the checkout mounted at /app.
    dvc cache dir --global /tmp/dvc-cache
fi

exec "$@"
