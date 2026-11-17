#!/usr/bin/env bash
# Build and serve Liam's actual RAG code using the selected published M3 snapshot.
set -euo pipefail

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$repo"

adc_file=${M4_ADC_FILE:-"$HOME/.config/gcloud/application_default_credentials.json"}
if [[ ! -f "$adc_file" ]]; then
    printf '%s\n' 'Application Default Credentials are missing. Run gcloud auth application-default login, then rerun this command.' >&2
    exit 1
fi
command -v docker >/dev/null
docker info >/dev/null

image=${M4_RAG_IMAGE:-landmarkersai/m4-liam-rag:local}
name=${M4_RAG_CONTAINER:-m4-liam-rag}
port=${M4_RAG_PORT:-18001}
project=${GCP_PROJECT:-apcomp-215-508000}
manifest=${RAG_MANIFEST_URI:-gs://landmarkersai/rag-indexes/data-2026-10-26_v3/rag-20261101-174719-62c46847/manifest.json}
generation=${RAG_MANIFEST_GENERATION:-1794127841762576}

docker build -f services/rag_service/Dockerfile -t "$image" .
printf 'Serving actual RAG code on http://127.0.0.1:%s after snapshot restoration.\n' "$port"
printf '%s\n' 'Keep this terminal running. Use a second terminal for the capture command. Ctrl+C stops this container.'
exec docker run --rm --init --name "$name" \
    --publish "127.0.0.1:$port:8001" \
    --mount "type=bind,source=$adc_file,target=/credentials/adc.json,readonly" \
    --env GOOGLE_APPLICATION_CREDENTIALS=/credentials/adc.json \
    --env GCP_PROJECT="$project" \
    --env GCP_LOCATION="${GCP_LOCATION:-global}" \
    --env GENERATIVE_MODEL="${GENERATIVE_MODEL:-gemini-3.1-flash-lite}" \
    --env RAG_MANIFEST_URI="$manifest" \
    --env RAG_MANIFEST_GENERATION="$generation" \
    --env CHROMA_SERVER_HOST= \
    --env CHROMA_REQUIRE_HTTP=0 \
    --env PORT=8001 \
    --entrypoint /bin/sh "$image" /app/rag_service/start-cloud-run.sh
