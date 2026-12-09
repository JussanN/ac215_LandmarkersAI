#!/usr/bin/env bash
# Run the same pinned deployment CLI image locally or in GitHub Actions.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
image=landmarkers-deployment-toolchain:593.0.0
if [[ ${1:-} == --build ]]; then
  docker build -f "$root/deployment/toolchain.Dockerfile" -t "$image" "$root"
  shift
fi
[[ $# -gt 0 ]] || { echo "Usage: $0 [--build] deployment/scripts/<command>.sh [args...]" >&2; exit 2; }
args=(--rm -v "$root:/workspace" -w /workspace -v /var/run/docker.sock:/var/run/docker.sock)
# GitHub auth action writes a short-lived external_account credential config in the workspace.
# It contains no service-account private key and stays at the same path in the container.
if [[ -n ${GOOGLE_APPLICATION_CREDENTIALS:-} ]]; then
  case "$GOOGLE_APPLICATION_CREDENTIALS" in
    "$root"/*)
      credential_path="/workspace/${GOOGLE_APPLICATION_CREDENTIALS#"$root"/}"
      args+=(-e "GOOGLE_APPLICATION_CREDENTIALS=$credential_path" -e "CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE=$credential_path")
      for name in ACTIONS_ID_TOKEN_REQUEST_URL ACTIONS_ID_TOKEN_REQUEST_TOKEN; do
        if [[ -n ${!name:-} ]]; then args+=(-e "$name"); fi
      done
      ;;
    *) echo "OIDC credential config must be inside the mounted checkout" >&2; exit 2 ;;
  esac
fi
if [[ -n ${CLOUDSDK_CONFIG:-} ]]; then
  args+=(-v "$CLOUDSDK_CONFIG:/gcloud-config" -e CLOUDSDK_CONFIG=/gcloud-config)
elif [[ -d ${HOME}/.config/gcloud ]]; then
  args+=(-v "${HOME}/.config/gcloud:/gcloud-config" -e CLOUDSDK_CONFIG=/gcloud-config)
fi
if [[ -n ${KUBECONFIG:-} ]]; then
  args+=(-v "$KUBECONFIG:/kubeconfig" -e KUBECONFIG=/kubeconfig)
else
  args+=(-v "${HOME}/.kube:/root/.kube")
fi
if [[ -n ${RUNNER_TEMP:-} ]]; then args+=(-e RUNNER_TEMP=/tmp); fi
if [[ -n ${GOOGLE_APPLICATION_CREDENTIALS:-} ]]; then
  exec docker run "${args[@]}" "$image" bash deployment/scripts/use-oidc.sh "$@"
fi
exec docker run "${args[@]}" "$image" "$@"
