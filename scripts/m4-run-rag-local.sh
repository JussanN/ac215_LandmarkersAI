#!/usr/bin/env bash
# Use Bash for the host-side launcher for the standalone RAG container.
# Build and serve Liam's actual RAG code using the selected published M3 snapshot.
# Propagate errors during setup, image build and container startup.
set -euo pipefail

# Locate the build context and check the host prerequisites for restoring the index.
# Resolve the repository directory relative to the launcher.
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# Make the full checkout the working directory for the RAG Docker build.
cd "$repo"

# Choose the operator's ADC file, defaulting to gcloud's local credential location.
adc_file=${M4_ADC_FILE:-"$HOME/.config/gcloud/application_default_credentials.json"}
# Check whether there is a regular credential file available to mount.
if [[ ! -f "$adc_file" ]]; then
    # Print the gcloud command that creates the required application credential.
    printf '%s\n' 'Application Default Credentials are missing. Run gcloud auth application-default login, then rerun this command.' >&2
    # Stop before doing the Docker build when the file is missing.
    exit 1
# End the credential check.
fi
# Confirm the Docker CLI is on PATH.
command -v docker >/dev/null
# Contact the Docker daemon before starting a potentially lengthy build.
docker info >/dev/null

# Select the local image identity and the exact published retrieval snapshot.
# Name the locally built RAG image, unless the caller supplied a different tag.
image=${M4_RAG_IMAGE:-landmarkersai/m4-liam-rag:local}
# Select the container name used by the standalone diagnostics.
name=${M4_RAG_CONTAINER:-m4-liam-rag}
# Select the host-side loopback port that forwards to the RAG HTTP server.
port=${M4_RAG_PORT:-18001}
# Choose the Google project used by cloud clients in the container.
project=${GCP_PROJECT:-apcomp-215-508000}
# Identify the manifest for the default published Chroma snapshot.
manifest=${RAG_MANIFEST_URI:-gs://landmarkersai/rag-indexes/data-2026-10-26_v3/rag-20261101-174719-62c46847/manifest.json}
# Pin the manifest's GCS generation unless the user supplies a different selection.
generation=${RAG_MANIFEST_GENERATION:-1794127841762576}

# Build the service image and start the container with local Chroma and a read-only ADC mount.
# Build the RAG Dockerfile against repository-root inputs and tag its image.
docker build -f services/rag_service/Dockerfile -t "$image" .
# Print the host URL where the restored index will be served.
printf 'Serving actual RAG code on http://127.0.0.1:%s after snapshot restoration.\n' "$port"
# Explain how to keep this foreground service available for requests from another terminal.
printf '%s\n' 'Keep this terminal running. Use a second terminal for the capture command. Ctrl+C stops this container.'
# Line 1 of 13 below: Start the named container with signal handling and automatic removal when it exits.
# Line 2 of 13 below: Publish container port 8001 only on the requested loopback host port.
# Line 3 of 13 below: Mount the host ADC file read-only at the container's credential path.
# Line 4 of 13 below: Tell Google client libraries where to read the mounted credential.
# Line 5 of 13 below: Supply the project selected above to the RAG client.
# Line 6 of 13 below: Choose the configured provider location, defaulting to global.
# Line 7 of 13 below: Choose the report-generation model, defaulting to the project’s Flash Lite model.
# Line 8 of 13 below: Pass the snapshot manifest location to the restoration script.
# Line 9 of 13 below: Pass the manifest generation so restoration can identify the selected version.
# Line 10 of 13 below: Clear the remote Chroma server hostname to use embedded storage.
# Line 11 of 13 below: Disable the requirement for an HTTP Chroma backend.
# Line 12 of 13 below: Tell the RAG HTTP server to listen on container port 8001.
# Line 13 of 13 below: Launch the image's restoration and serving script with the shell entrypoint.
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
