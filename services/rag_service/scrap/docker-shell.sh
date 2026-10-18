#!/bin/bash
set -e

# Activer la protection de chemin uniquement si exécuté sur Windows (Git Bash)
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" ]]; then
    export MSYS_NO_PATHCONV=1
fi

export GCP_PROJECT="ac215-2542"
export GOOGLE_APPLICATION_CREDENTIALS="/secrets/llm-service-account.json"
export IMAGE_NAME="llm-rag-service"

# Build and run interactive shell via Compose
docker compose run --rm $IMAGE_NAME