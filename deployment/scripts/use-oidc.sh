#!/usr/bin/env bash
# Activate the keyless GitHub credential for gke-gcloud-auth-plugin in this container.
set -euo pipefail
[[ $# -gt 0 ]] || { echo 'Expected a toolchain command' >&2; exit 2; }
[[ -r ${GOOGLE_APPLICATION_CREDENTIALS:-} ]] || { echo 'OIDC credential config is missing' >&2; exit 1; }
gcloud auth login --cred-file="$GOOGLE_APPLICATION_CREDENTIALS" --quiet >/dev/null
gcloud config config-helper --format=json >/dev/null
exec "$@"
