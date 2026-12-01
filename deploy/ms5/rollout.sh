#!/usr/bin/env bash
# Apply only the approved, uniquely tagged release. Restore prior revisions on a failed update.
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p var/ms5/evidence
exec > >(tee var/ms5/evidence/rollout.log) 2>&1
k=(kubectl -n landmarkers-ms5)
names=(classifier rag-service property-resolver orchestrator research-desk)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export MODEL_SOURCE_FILE=${MODEL_SOURCE_FILE:-var/ms5/model-source.json}
[[ -s "$MODEL_SOURCE_FILE" ]] || { echo "Missing training input manifest: $MODEL_SOURCE_FILE" >&2; exit 1; }
python3 deploy/ms5/render.py > "$work/release.json"
"${k[@]}" apply --dry-run=server -f "$work/release.json" > /dev/null
declare -A previous
for name in "${names[@]}"; do
    state=$("${k[@]}" get deployment "$name" --ignore-not-found \
        -o 'jsonpath={.spec.replicas}/{.metadata.annotations.deployment\.kubernetes\.io/revision}')
    previous[$name]=
    if [[ -n "$state" && "${state%/*}" != 0 ]]; then previous[$name]=${state##*/}; fi
done

rollback() {
    local status=$?
    trap - ERR
    set +e
    echo "Release failed. Capturing rollout state and restoring earlier app revisions where available." >&2
    "${k[@]}" get deployments,pods,service -o wide >&2
    for name in "${names[@]}"; do
        if [[ -n "${previous[$name]}" ]]; then
            "${k[@]}" rollout undo "deployment/$name" --to-revision="${previous[$name]}" >&2
        else
            # A failed first release has no healthy predecessor to serve.
            "${k[@]}" scale "deployment/$name" --replicas=0 >&2
        fi
    done
    for name in "${names[@]}"; do
        if [[ -n "${previous[$name]}" ]]; then
            "${k[@]}" rollout status "deployment/$name" --timeout=20m >&2 || echo "Verify $name manually." >&2
        fi
    done
    exit "$status"
}
trap rollback ERR
"${k[@]}" apply -f "$work/release.json"
for name in "${names[@]}"; do
    # A prior failed first install leaves its deployments paused at zero.
    if [[ $("${k[@]}" get deployment "$name" -o 'jsonpath={.spec.replicas}') == 0 ]]; then
        "${k[@]}" scale "deployment/$name" --replicas=1
    fi
    "${k[@]}" rollout status "deployment/$name" --timeout=25m
done
url=$(bash deploy/ms5/public-url.sh)
# GKE may allocate its IP before the forwarding rule and node health checks accept traffic.
curl --fail --silent --show-error --output /dev/null --retry 30 --retry-connrefused \
    --retry-delay 5 --max-time 12 --retry-max-time 200 "$url/api/config"
model_path=${MODEL_URI%/model}
export EXPECTED_MODEL_VERSION=${model_path##*/}
python3 scripts/ms5_integration/check.py --url "$url" --live
printf 'Public showcase URL: %s\n' "$url"
if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
    printf '### Live release\n\n- App: %s\n- Images: %s\n- Validated model: %s\n' \
        "$url" "$IMAGE_TAG" "$MODEL_URI" >> "$GITHUB_STEP_SUMMARY"
fi
