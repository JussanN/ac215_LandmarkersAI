#!/usr/bin/env bash
# Locate Bash on the caller's PATH so session settings can be emitted with Bash-safe quoting.
# Prepare local settings once; this script does not download data or write to GCS.
# Export source metadata and verify that the selected host credential exists.
set -euo pipefail # Stop on failed setup commands and missing required variables.
RAG_REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)" # Find the checkout containing this script.
cd "$RAG_REPO_ROOT" # Run metadata export and create paths relative to this repository.
python3 scripts/prepare_rag_sources.py # Export the exact v3 tag's two DVC pointers and public remote configuration.
RAG_SETUP_ADC="${RAG_ADC_FILE:-$HOME/.config/gcloud/application_default_credentials.json}" # Use the user's existing ADC file without reading its secret contents.
if [ ! -f "$RAG_SETUP_ADC" ]; then # Require authentication before preparing a Docker mount for the credential file.
  printf 'ADC is missing. Run: gcloud auth application-default login\nThen rerun this setup script.\n' >&2 # Explain the one-time authentication command.
  exit 1 # Leave the successfully exported public metadata in place for the retry.
fi # Finish the credential-file existence check.
# Provision local writeable directories and preserve any previously configured session.
mkdir -p var/rag-model-cache services/rag_service/chroma_db # Create host mounts as the WSL user, avoiding root-owned Docker-created directories.
test -w services/rag_service/chroma_db # Require write access to the existing artifact directory before starting a container.
test -w var/rag-model-cache # Require a writable host cache for the MiniLM model download.
if [ ! -e .env ]; then # Compose also parses the existing serving service's .env reference.
  touch .env # Create an empty ignored file only when absent; existing LLM/project settings remain intact.
fi # Finish the optional Compose environment-file preparation.
if [ -e var/rag-session.env ]; then # Preserve any output prefix or upload choice the user already configured.
  printf 'Existing settings preserved: var/rag-session.env\nRun: source var/rag-session.env\n' # Explain how to reuse the saved settings.
  exit 0 # Avoid resetting an existing session configuration.
fi # Finish the idempotent setup check.
# Write a private, sourceable environment file for the 20,000-permit workflow.
umask 077 # Make the local settings file private to the current user.
{ # Write only non-secret runtime settings using Bash-safe quoting.
  printf '# Local RAG settings; source this file after reopening WSL.\n' # Explain how this ignored configuration is used.
  printf 'export RAG_UID=%q # Run the indexing container as this user.\n' "$(id -u)" # Record the current user's numeric UID.
  printf 'export RAG_GID=%q # Preserve host group ownership.\n' "$(id -g)" # Record the current user's numeric GID.
  printf 'export RAG_SOURCE_DIR=%q # Selected tag metadata only.\n' "$RAG_REPO_ROOT/var/rag-sources" # Select the metadata export prepared above.
  printf 'export RAG_ADC_FILE=%q # User ADC is mounted read-only.\n' "$RAG_SETUP_ADC" # Record the credential path, never the credential contents.
  printf 'export RAG_CACHE_DIR=%q # Reuse the local MiniLM download.\n' "$RAG_REPO_ROOT/var/rag-model-cache" # Keep the model cache outside Git and Docker build contexts.
  printf 'export RAG_GCP_PROJECT=%q # Shared GCP project.\n' 'apcomp-215-508000' # Identify Meghan's existing project.
  printf 'export RAG_MAX_PERMITS=%q # Confirmed operational permit cap.\n' '20000' # Preserve Jussan's 20,000-record limit.
  printf 'export RAG_UPLOAD=%q # Set to 1 for a configured build-and-upload run.\n' '0' # Begin with local verification before the shared output prefix is settled.
  printf 'export RAG_OUTPUT_URI=%q # Set the agreed gs://bucket/prefix before publication.\n' '' # Avoid inventing an approved cloud destination.
  printf 'export RAG_RUN_ID=%q # Leave empty to create a unique run each time.\n' '' # Prevent accidental reuse of an earlier artifact directory.
} > var/rag-session.env # Save settings under the ignored runtime directory.
printf 'Configured data-2026-10-26_v3 for a local 20,000-permit run.\nRun: source var/rag-session.env\n' # Report the chosen release/mode without exposing credentials.
