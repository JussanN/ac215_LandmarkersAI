#!/bin/sh
# Cloud Run selects this entrypoint explicitly. Local Compose keeps its default.
set -eu

: "${GCP_PROJECT:?Set the project for GCS and Gemini}"
: "${RAG_MANIFEST_URI:?Set the published GCS manifest URI}"
: "${RAG_MANIFEST_GENERATION:?Set the exact published manifest generation}"
if [ "${LANDMARKERS_DEPLOYMENT:-}" = kubernetes ]; then
    : "${RAG_EXPECTED_INDEX_BUILD_ID:?Set the pinned index build ID}"
    : "${RAG_EXPECTED_SNAPSHOT_SHA256:?Set the pinned snapshot checksum}"
fi

if [ -n "${CHROMA_SERVER_HOST:-}" ] || [ "${CHROMA_REQUIRE_HTTP:-0}" = 1 ]; then
    printf '%s\n' "Cloud Run RAG startup requires embedded Chroma." >&2
    exit 1
fi

# The restore CLI requires a fresh destination and verifies the pinned archive.
work_dir=$(mktemp -d /tmp/landmarkers-rag.XXXXXXXX)
trap 'rm -rf "$work_dir"' 0
restore_dir="$work_dir/restored"
uv run --no-sync python -m src.rag_restore \
    --manifest-uri "$RAG_MANIFEST_URI" \
    --manifest-generation "$RAG_MANIFEST_GENERATION" \
    --project "$GCP_PROJECT" \
    --output-dir "$restore_dir"

# Set the persisted path before importing the app, which reads it at import time.
export CHROMA_PERSIST_DIR="$restore_dir/index/chroma"
export CHROMA_INDEX_MANIFEST="$restore_dir/index/manifest.json"
export RAG_REQUIRE_INDEX=1
exec uv run --no-sync python -m src.app
