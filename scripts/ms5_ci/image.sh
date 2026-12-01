#!/usr/bin/env bash
# Build an image, run its service tests, and optionally push that exact local image.
set -euo pipefail
cd "$(dirname "$0")/../.."
service=${1:?Usage: bash scripts/ms5_ci/image.sh SERVICE [--push]}
mode=${2:-}
if [[ $# -gt 2 || ( -n $mode && $mode != --push ) ]]; then
  echo 'Expected only an optional --push flag' >&2
  exit 2
fi
if [[ $mode == --push ]]; then
  : "${IMAGE_PREFIX:?Set the full Artifact Registry repository path}" "${IMAGE_TAG:?Set a unique release tag}"
fi
image="${IMAGE_PREFIX:-ms5-local}/${service}:${IMAGE_TAG:-test}"
context=.
python_bin=python
workdir=/tmp
pythonpath=/app
mounts=( --volume "$PWD:/checkout:ro" )
# Pytest's importlib mode supports the two test_gateway.py-style names across source trees.
pytest=( -m pytest -c /dev/null --import-mode=importlib -q -p no:cacheprovider )
case "$service" in
  research-desk)
    context=services/research_desk; dockerfile=$context/Dockerfile
    args=( -m unittest discover -s /checkout/services/research_desk/tests -p 'test_*.py' -v )
    ;;
  orchestrator)
    dockerfile=services/orchestrator/Dockerfile
    args=( "${pytest[@]}" /checkout/tests/orchestrator/unit /checkout/tests/orchestrator/integration )
    ;;
  property-resolver)
    dockerfile=services/property_resolver/Dockerfile
    args=( "${pytest[@]}" /checkout/tests/property_resolver/unit /checkout/tests/property_resolver/integration )
    ;;
  rag-service)
    dockerfile=services/rag_service/Dockerfile
    pythonpath="/app/rag_service:/app:/checkout"; workdir=/app/rag_service
    args=( "${pytest[@]}" /checkout/tests/rag_service/unit /checkout/tests/rag_service/integration
           /checkout/tests/rag_service/system/test_local_rag_process.py )
    ;;
  classifier)
    dockerfile=model-deploy/Dockerfile; python_bin=/app/modeling/.venv/bin/python
    mounts=( --volume "$PWD/tests/model-deploy:/app/tests/model-deploy:ro"
             --volume "$PWD/model-deploy/deploy_model.py:/app/model-deploy/deploy_model.py:ro" )
    args=( "${pytest[@]}" /app/tests/model-deploy/unit /app/tests/model-deploy/integration )
    ;;
  trainer)
    dockerfile=modeling/Dockerfile; pythonpath=/app:/checkout
    args=( "${pytest[@]}" /checkout/modeling/tests/test_pathway_model.py
           /checkout/modeling/tests/test_dataset_manifest.py /checkout/modeling/tests/test_feature_selection.py
           /checkout/data/preparation/tests /checkout/scripts/ms5_ml )
    ;;
  data-runner)
    dockerfile=data/docker/Dockerfile
    args=( "${pytest[@]}" /checkout/data/preparation/tests /checkout/data/ingestion/tests )
    ;;
  *) echo "Unknown MS5 image: $service" >&2; exit 2 ;;
esac
docker build --file "$dockerfile" --tag "$image" "$context"
docker run --rm --network none --workdir "$workdir" \
  --env "PYTHONPATH=$pythonpath" --env PYTHONDONTWRITEBYTECODE=1 \
  --env WANDB_MODE=disabled --env HOME=/tmp \
  "${mounts[@]}" --entrypoint "$python_bin" "$image" "${args[@]}"
if [[ $mode == --push ]]; then docker push "$image"; fi
