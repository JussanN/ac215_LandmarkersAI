#!/usr/bin/env bash
# Preprocess, train, gate and publish. GKE rollout is the subsequent CI step.
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${MODEL_RELEASE_ROOT:?Set the writable gs:// release root}" "${PREPARED_DATA_URI:?Set the prepared gs:// prefix}" "${RELEASE_ID:?Set a fresh release ID}"
[[ "$RELEASE_ID" =~ ^[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}$ ]] || { echo "Invalid RELEASE_ID" >&2; exit 2; }
mkdir -p var/ms5
mode=${1:---all}
case "$mode" in
  --all|--train-only|--publish-only) ;;
  *) echo "Usage: train-release.sh [--train-only|--publish-only]" >&2; exit 2 ;;
esac
if [[ "$mode" != --publish-only ]]; then
  if [[ ! -f var/ms5/model-source.json ]]; then
    bash scripts/ms5_ml/source-version.sh
  fi
  work="$(mktemp -d "$PWD/var/ms5/candidate.XXXXXXXX")"
  printf 'Candidate directory: %s\n' "$work"
  rm -f var/ms5/model-uri.txt var/ms5/model-gate.json var/ms5/candidate-dir.txt
  python3 scripts/ms5_ml/storage.py download "$work"
  tag="landmarkers-ms5-trainer:$(printf %s "$RELEASE_ID" | tr '[:upper:]' '[:lower:]')"
  docker build --file modeling/Dockerfile --tag "$tag" .
  commit="${GITHUB_SHA:-$(git rev-parse HEAD)}"
  status=0
  docker run --rm --user "$(id -u):$(id -g)" \
    --env HOME=/tmp --env WANDB_MODE=disabled --env "GIT_COMMIT=$commit" \
    --env "RELEASE_ID=$RELEASE_ID" --env CANDIDATE_DIR=/candidate \
    --volume "$work:/candidate" --volume "$PWD/scripts/ms5_ml:/app/scripts/ms5_ml:ro" \
    "$tag" python -m scripts.ms5_ml.train_candidate || status=$?
  if [[ -f "$work/model-gate.json" ]]; then
    cp "$work/model-gate.json" var/ms5/model-gate.json
  fi
  if ((status != 0)); then exit "$status"; fi
  printf '%s\n' "$work" > var/ms5/candidate-dir.txt
fi
if [[ "$mode" == --train-only ]]; then exit 0; fi
work="$(cat var/ms5/candidate-dir.txt)"
[[ -d "$work" && "$work" == "$PWD"/var/ms5/candidate.* ]] || { echo "Missing candidate directory" >&2; exit 1; }
python3 scripts/ms5_ml/storage.py publish "$work"
cp "$work/model-uri.txt" var/ms5/model-uri.txt
if [[ -n "${GITHUB_ENV:-}" ]]; then
  printf 'MODEL_URI=%s\n' "$(cat var/ms5/model-uri.txt)" >> "$GITHUB_ENV"
fi
cat var/ms5/model-uri.txt
