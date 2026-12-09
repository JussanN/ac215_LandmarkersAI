#!/usr/bin/env bash
# Read-only smoke check for GitHub Workload Identity inside the deployment image.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/gke-target.sh"
[[ -r ${GOOGLE_APPLICATION_CREDENTIALS:-} ]] || { echo 'OIDC credential config is missing' >&2; exit 1; }
uv run --project deployment --locked python - <<'PY'
import json, os
with open(os.environ['GOOGLE_APPLICATION_CREDENTIALS']) as handle:
    credential = json.load(handle)
if credential.get('type') != 'external_account' or 'private_key' in credential:
    raise SystemExit('Expected a keyless external_account credential configuration')
PY
gcloud auth print-access-token >/dev/null
# kubectl's GKE plugin invokes config-helper, which also needs an active CLI account.
gcloud config config-helper --format=json >/dev/null
gcloud artifacts repositories describe "$gke_registry" --project "$gke_project" \
  --location "$gke_region" >/dev/null
echo 'Keyless Google OIDC authentication works inside the deployment toolchain.'
