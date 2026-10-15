#!/usr/bin/env bash
set -e

# Required for Git Bash on Windows
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" ]]; then
    export MSYS_NO_PATHCONV=1
fi

# GCP configuration
export GCP_PROJECT="ac215-2542"
export GOOGLE_APPLICATION_CREDENTIALS="/secrets/llm-service-account.json"

# Open a shell inside the RAG container
docker compose run --rm --entrypoint /bin/bash rag