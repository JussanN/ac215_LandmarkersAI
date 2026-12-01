#!/usr/bin/env bash
# Compare the generation-pinned input and current commit with the last accepted release.
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${GITHUB_SHA:?}" "${GITHUB_OUTPUT:?}"
current_head=$(git ls-remote --exit-code origin refs/heads/main | cut -f1)
if [[ $current_head != "$GITHUB_SHA" ]]; then
  echo 'A newer commit is on main. Its workflow owns the next rollout.'
  echo 'release=false' >> "$GITHUB_OUTPUT"
  exit 0
fi
source_hash=$(bash scripts/ms5_ml/source-version.sh)
if [[ ! $source_hash =~ ^[0-9a-f]{64}$ ]]; then
  echo 'Expected a SHA-256 for the selected input generations' >&2
  exit 1
fi
accepted=$(kubectl -n landmarkers-ms5 get deployment classifier --ignore-not-found \
  -o 'jsonpath={.metadata.annotations.ms5\.ac215\.io/accepted-input}')
identity="$GITHUB_SHA:$source_hash"
if [[ $accepted == "$identity" && ${GITHUB_EVENT_NAME:-} != workflow_dispatch ]]; then
  echo 'The deployed release already matches the current code and data.'
  echo 'release=false' >> "$GITHUB_OUTPUT"
else
  echo "Release input: $identity"
  echo 'release=true' >> "$GITHUB_OUTPUT"
  echo "identity=$identity" >> "$GITHUB_OUTPUT"
fi
