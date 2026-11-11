#!/usr/bin/env bash
# Commit this helper and the reviewed startup wrapper, then run local before deploy.
# Uses the caller's existing gcloud session and only rag-service-test-liam.
set +x
set -euo pipefail
umask 077

project=apcomp-215-508000
region=us-central1
service=rag-service-test-liam
runtime_identity=orchestrator-sa@apcomp-215-508000.iam.gserviceaccount.com
registry="$region-docker.pkg.dev"
image_repo="$registry/$project/landmarkersai/$service"
manifest="gs://landmarkersai/rag-indexes/data-2026-10-26_v3/rag-20261101-174719-62c46847/manifest.json"
generation=1794127841762576
base_commit=2881c56
wrapper=services/rag_service/start-cloud-run.sh
wrapper_sha=c539887be14fe7601a1dfc9047988ad6800d9037d7da05f5c4ec0efd6f1170c6
helper=scripts/m3-rag-test-liam-check.sh
entrypoint=/app/rag_service/start-cloud-run.sh
scope=(--project="$project" --quiet)
repo=$(git rev-parse --show-toplevel)
cd "$repo"
repo=$(pwd -P)
token=

check_source() {
    git merge-base --is-ancestor "$base_commit" HEAD ||
        { echo "Stop: HEAD must contain reviewed commit $base_commit." >&2; return 1; }
    [[ -z $(git status --porcelain --untracked-files=no) ]] ||
        { echo "Stop: commit or preserve tracked changes before testing." >&2; return 1; }
    git ls-files --error-unmatch "$wrapper" "$helper" >/dev/null ||
        { echo "Stop: commit the startup wrapper and this helper first." >&2; return 1; }
    [[ $(sha256sum "$wrapper" | cut -d ' ' -f 1) == "$wrapper_sha" ]] ||
        { echo "Stop: the startup wrapper differs from the reviewed version." >&2; return 1; }
    sh -n "$wrapper"
}

rag_curl() {
    if [[ -n "$token" ]]; then
        printf 'Authorization: Bearer %s\n' "$token" | curl --header @- "$@"
    else
        curl "$@"
    fi
}

request_rag() {
    local method=$1 url=$2 stem=$3 payload=${4:-} code rc=0
    if [[ "$method" == GET ]]; then
        code=$(rag_curl --fail-with-body -sS --max-time 30 \
            --output "$stem.json" --write-out '%{http_code}' "$url" 2> "$stem.curl.stderr") || rc=$?
    else
        code=$(rag_curl --fail-with-body -sS --max-time 150 \
            --header 'Content-Type: application/json' --data-binary "@$payload" \
            --output "$stem.json" --write-out '%{http_code}' "$url" 2> "$stem.curl.stderr") || rc=$?
    fi
    printf '%s\n' "$code" > "$stem.http-status.txt"
    printf '%s %s HTTP_STATUS=%s\n' "$method" "$url" "$code"
    if (( rc != 0 )) || [[ "$code" != 200 ]]; then
        cat "$stem.curl.stderr" >&2
        echo "Stop: response body and HTTP status retained at $stem.*" >&2
        return 1
    fi
}

check_rag() {
    local base=$1 evidence=$2
    mkdir -p "$evidence"
    cat > "$evidence/request.json" <<'JSON'
{"query":"historic wood window replacement with aluminum double hung windows","property_context":{},"prediction":{}}
JSON
    cat > "$evidence/failed-prediction-request.json" <<'JSON'
{"query":"historic wood window replacement with aluminum double hung windows","property_context":{},"prediction":{"model_status":"FAILED","predicted_pathway":"STAFF","commission_probability":0.0}}
JSON
    request_rag GET "$base/health" "$evidence/health" || return
    request_rag POST "$base/retrieve" "$evidence/retrieve" "$evidence/request.json" || return
    request_rag POST "$base/query" "$evidence/query-empty" "$evidence/request.json" || return
    request_rag POST "$base/query" "$evidence/query-failed" "$evidence/failed-prediction-request.json" || return

    python3 - "$evidence" <<'PY'
import json
import sys
from pathlib import Path

folder = Path(sys.argv[1])
expected = {
    "status": "ok",
    "collection": "nyc_landmarks",
    "connection_mode": "embedded",
    "count": 21127,
    "data_version": "data-2026-10-26_v3",
    "index_build_id": "rag-20261101-174719-62c46847",
}
unavailable = "Prediction unavailable. See the retrieved LPC rules and permit precedents."

def present(value):
    return isinstance(value, str) and value.strip().lower() not in {"", "n/a", "none", "null"}

for name in ("health", "retrieve", "query-empty", "query-failed"):
    response = json.loads((folder / f"{name}.json").read_text())
    index = response if name == "health" else response["index"]
    if any(index.get(key) != value for key, value in expected.items()):
        sys.exit(f"FAIL {name}: unexpected index identity: {index}")
    if name != "health":
        matches = response.get("matches") or {}
        permits = matches.get("permit") or []
        rendered = response.get("retrieved_permits") or ""
        if not matches.get("rule") or not present(response.get("retrieved_rules")):
            sys.exit(f"FAIL {name}: expected at least one retrieved rule")
        if len(permits) != 2:
            sys.exit(f"FAIL {name}: expected two permit matches for the control query")
        for permit in permits:
            metadata = permit.get("metadata") or {}
            if not all(present(metadata.get(field)) for field in ("docket", "address")):
                sys.exit(f"FAIL {name}: missing docket or address in {permit.get('id')}")
            document = permit.get("document") or ""
            if (not document or document not in rendered
                    or f"Docket Number: {metadata['docket']}" not in document
                    or f"Address: {metadata['address']}" not in document):
                sys.exit(f"FAIL {name}: rendered docket or address differs for {permit.get('id')}")
            print(f"{name} permit {permit['id']} | {metadata['docket']} | {metadata['address']}")
    if name == "retrieve" and response.get("generation_performed") is not False:
        sys.exit("FAIL /retrieve: expected retrieval only")
    if name.startswith("query-") and response.get("report") != unavailable:
        sys.exit(f"FAIL {name}: expected the exact deterministic prediction-unavailable report")
    print(f"PASS {name} | embedded | {index['count']:,} | {index['index_build_id']}")
print("PASS /query with empty prediction and FAILED stale fields | deterministic unavailable response")
PY
}

run_local() (
    local out context container image adc port commit
    check_source
    commit=$(git rev-parse HEAD)
    adc=${GOOGLE_APPLICATION_CREDENTIALS:-${CLOUDSDK_CONFIG:-$HOME/.config/gcloud}/application_default_credentials.json}
    test -s "$adc" ||
        { echo "Set GOOGLE_APPLICATION_CREDENTIALS to your existing local ADC JSON file." >&2; exit 1; }
    adc=$(realpath "$adc")
    port=${RAG_TEST_PORT:-18004}

    mkdir -p var/integration-checks
    out=$(mktemp -d "$repo/var/integration-checks/m3-rag-test-liam-XXXXXXXX")
    printf 'Evidence directory: %s\n' "$out"
    printf '%s\n' "$commit" > "$out/source-commit.txt"
    sha256sum "$wrapper" "$helper" > "$out/source-files.sha256"
    context=$(mktemp -d)
    container=
    # Retain logs on success or failure, then remove only this owned test container.
    trap 'if [[ -n ${container:-} ]]; then docker logs "$container" > "$out/local-startup.log" 2>&1 || true; docker rm -f "$container" >/dev/null 2>&1 || true; fi; rm -rf "$context"' EXIT

    # HEAD includes both reviewed files. Untracked files never enter this context.
    git archive "$commit" | tar -x -C "$context"
    image="$image_repo:m3-${commit:0:7}-$(date -u +%Y%m%d%H%M%S)"
    docker build --platform linux/amd64 -f "$context/services/rag_service/Dockerfile" \
        -t "$image" "$context" 2>&1 | tee "$out/build.log"
    printf '%s\n' "$image" > "$out/image-ref.txt"
    docker image inspect --format '{{.Id}}' "$image" > "$out/image-id.txt"

    container=$(docker run -d --memory=2g --entrypoint /bin/sh \
        -p "127.0.0.1:$port:8001" \
        --mount "type=bind,source=$adc,target=/tmp/m3-rag-adc.json,readonly" \
        -e GOOGLE_APPLICATION_CREDENTIALS=/tmp/m3-rag-adc.json \
        -e PORT=8001 -e GCP_PROJECT="$project" -e GCP_LOCATION=global \
        -e RAG_MANIFEST_URI="$manifest" -e RAG_MANIFEST_GENERATION="$generation" \
        "$image" "$entrypoint")

    local base="http://127.0.0.1:$port"
    for (( attempt=1; attempt<=90; attempt++ )); do
        if curl -fs --max-time 3 "$base/health" >/dev/null; then break; fi
        [[ $(docker inspect --format '{{.State.Running}}' "$container") == true ]] ||
            { echo "Startup exited. See $out/local-startup.log." >&2; exit 1; }
        sleep 2
    done
    check_rag "$base" "$out/local" 2>&1 | tee "$out/local-check.log"
    touch "$out/local.pass"
    printf 'Local checks passed. Use this evidence directory for deploy: %s\n' "$out"
)

verify_cloud() (
    local out=$1 evidence expected_ref url revision auth_config
    expected_ref=$(cat "$out/image-digest.txt")
    [[ "$expected_ref" == "$image_repo@"* && "${expected_ref#"$image_repo@"}" =~ ^sha256:[0-9a-f]{64}$ ]] ||
        { echo "Stop: recorded immutable image reference is invalid." >&2; exit 1; }
    evidence=$(mktemp -d "$out/verify-XXXXXXXX")
    printf 'Verification directory: %s\n' "$evidence"
    cp "$out/source-commit.txt" "$evidence/source-commit.txt"
    printf '%s\n' "$expected_ref" > "$evidence/requested-image.txt"
    gcloud config get-value account > "$evidence/gcloud-account.txt"
    gcloud run services describe "$service" "${scope[@]}" --region="$region" \
        --format='json(metadata.name,status.url,status.traffic,status.latestReadyRevisionName,status.latestCreatedRevisionName)' \
        > "$evidence/service-after.json"
    url=$(python3 - "$evidence/service-after.json" "$service" <<'PY'
import json
import sys
from pathlib import Path

data = json.loads(Path(sys.argv[1]).read_text())
status = data["status"]
revision = status.get("latestReadyRevisionName")
if data.get("metadata", {}).get("name") != sys.argv[2] or revision != status.get("latestCreatedRevisionName"):
    sys.exit("Stop: the new test revision is not ready.")
live = [item for item in status.get("traffic", []) if item.get("percent", 0) > 0]
if sum(item["percent"] for item in live) != 100 or any(item.get("revisionName") != revision for item in live):
    sys.exit("Stop: the isolated test URL does not route entirely to the new revision.")
url = status.get("url", "")
if not url.startswith("https://"):
    sys.exit("Stop: no HTTPS test service URL was returned.")
print(url)
PY
)
    printf '%s\n' "$url" | tee "$evidence/service-url.txt"
    revision=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["status"]["latestReadyRevisionName"])' "$evidence/service-after.json")
    gcloud run revisions describe "$revision" "${scope[@]}" --region="$region" \
        --format='json(metadata.name,status.imageDigest)' > "$evidence/deployed-revision.json"

    # Read the pinned registry index and prove that Cloud Run selected its amd64 image.
    auth_config=$(mktemp -d)
    trap 'rm -rf "$auth_config"' EXIT
    gcloud auth print-access-token "${scope[@]}" |
        docker --config "$auth_config" login -u oauth2accesstoken --password-stdin "$registry"
    docker --config "$auth_config" manifest inspect "$expected_ref" > "$evidence/pushed-manifest.json"
    python3 - "$evidence/deployed-revision.json" "$evidence/pushed-manifest.json" "$expected_ref" "$evidence/image-verification.json" <<'PYTHON'
import json
import re
import sys
from pathlib import Path

revision = json.loads(Path(sys.argv[1]).read_text())
manifest = json.loads(Path(sys.argv[2]).read_text())
expected = sys.argv[3]
repository, parent_digest = expected.rsplit("@", 1)
actual = revision.get("status", {}).get("imageDigest", "")
if not re.fullmatch(re.escape(repository) + r"@sha256:[0-9a-f]{64}", actual):
    sys.exit(f"Stop: deployed image uses an unexpected repository or digest: {actual!r}")
actual_digest = actual.rsplit("@", 1)[1]
proof = {"requested_image": expected, "deployed_image": actual}
if actual_digest == parent_digest:
    proof["verification"] = "exact_digest"
else:
    candidates = [item for item in manifest.get("manifests", [])
                  if item.get("platform", {}).get("os") == "linux"
                  and item.get("platform", {}).get("architecture") == "amd64"]
    image_types = {"application/vnd.oci.image.manifest.v1+json",
                   "application/vnd.docker.distribution.manifest.v2+json"}
    if (len(candidates) != 1 or candidates[0].get("digest") != actual_digest
            or candidates[0].get("mediaType") not in image_types):
        sys.exit("Stop: deployed image is not the pinned index's unique linux/amd64 image manifest.")
    proof.update(verification="linux_amd64_index_member", platform={"os": "linux", "architecture": "amd64"})
Path(sys.argv[4]).write_text(json.dumps(proof, indent=2) + "\n")
print(f"Verified deployed image: {actual} ({proof['verification']})")
PYTHON
    token=$(gcloud auth print-identity-token "${scope[@]}")
    check_rag "$url" "$evidence/cloud" 2>&1 | tee "$evidence/cloud-check.log"
    unset token
    printf 'Cloud RAG checks passed. Send Nick %s and %s/cloud/ results.\n' "$url" "$evidence"
)

run_deploy() (
    local out image digest auth_config docker_host
    check_source
    out=$(realpath "${1:?Give the evidence directory printed by the local run}")
    [[ "$out" == "$repo"/var/integration-checks/m3-rag-test-liam-* && -f "$out/local.pass" ]] ||
        { echo "Stop: a passing local run is required." >&2; exit 1; }
    [[ $(git rev-parse HEAD) == "$(cat "$out/source-commit.txt")" ]] ||
        { echo "Stop: HEAD changed since the passing local run. Repeat local." >&2; exit 1; }
    sha256sum --check --quiet "$out/source-files.sha256"
    image=$(cat "$out/image-ref.txt")
    [[ "$image" == "$image_repo":m3-* && $(docker image inspect --format '{{.Id}}' "$image") == "$(cat "$out/image-id.txt")" ]] ||
        { echo "Stop: local image no longer matches the tested image." >&2; exit 1; }
    printf 'Evidence directory: %s\nCloud Run service: %s\n' "$out" "$service"
    gcloud config get-value account > "$out/gcloud-account.txt"

    # An existing isolated test service may be updated. Its IAM policy is untouched.
    if gcloud run services describe "$service" "${scope[@]}" --region="$region" \
        --format='json(metadata.name,status.url,status.traffic,spec.template.spec.serviceAccountName)' \
        > "$out/service-before.json" 2> "$out/service-before.stderr"; then
        python3 - "$out/service-before.json" "$runtime_identity" <<'PY'
import json
import sys
with open(sys.argv[1]) as stream:
    data = json.load(stream)
identity = data["spec"]["template"]["spec"].get("serviceAccountName")
print(f"Existing test runtime identity: {identity}")
print(f"Selected test runtime identity: {sys.argv[2]}")
PY
    elif ! grep -qE 'NOT_FOUND|Cannot find service' "$out/service-before.stderr"; then
        cat "$out/service-before.stderr" >&2
        echo "Stop: unable to inspect the isolated test service." >&2
        exit 1
    fi

    # Keep registry credentials in an isolated temporary Docker config.
    auth_config=$(mktemp -d)
    trap 'rm -rf "$auth_config"' EXIT
    docker_host=${DOCKER_HOST:-$(docker context inspect --format '{{.Endpoints.docker.Host}}' "$(docker context show)")}
    gcloud auth print-access-token "${scope[@]}" |
        docker --config "$auth_config" login -u oauth2accesstoken --password-stdin "$registry"
    docker --config "$auth_config" --host "$docker_host" push "$image" 2>&1 | tee "$out/push.log"
    digest=$(sed -nE 's/.*digest: (sha256:[0-9a-f]{64}).*/\1/p' "$out/push.log" | tail -n 1)
    [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]] ||
        { echo "Stop: could not verify the pushed image digest." >&2; exit 1; }
    printf '%s@%s\n' "$image_repo" "$digest" | tee "$out/image-digest.txt"

    # Explicit startup override applies only to the isolated test service.
    # Omitting authentication flags preserves existing IAM; a new service keeps its default.
    gcloud run deploy "$service" "${scope[@]}" --region="$region" \
        --image="$image_repo@$digest" --command=/bin/sh --args="$entrypoint" \
        --service-account="$runtime_identity" \
        --port=8001 --memory=2Gi --concurrency=1 --min-instances=0 --max-instances=1 \
        --update-env-vars="GCP_PROJECT=$project,GCP_LOCATION=global,RAG_MANIFEST_URI=$manifest,RAG_MANIFEST_GENERATION=$generation,CHROMA_SERVER_HOST=,CHROMA_REQUIRE_HTTP=0" \
        2>&1 | tee "$out/deploy.log"

    verify_cloud "$out"
)

run_verify() (
    local out source_commit image
    out=$(realpath "${1:?Give the evidence directory printed by the passing local run}")
    [[ "$out" == "$repo"/var/integration-checks/m3-rag-test-liam-* && -f "$out/local.pass" ]] ||
        { echo "Stop: a passing local run is required." >&2; exit 1; }
    source_commit=$(cat "$out/source-commit.txt")
    [[ "$source_commit" =~ ^[0-9a-f]{40}$ ]] ||
        { echo "Stop: the original source commit is missing or invalid." >&2; exit 1; }
    git merge-base --is-ancestor "$base_commit" "$source_commit"
    [[ $(git show "$source_commit:$wrapper" | sha256sum | cut -d ' ' -f 1) == "$wrapper_sha" ]] ||
        { echo "Stop: the original source does not contain the reviewed startup wrapper." >&2; exit 1; }
    git cat-file -e "$source_commit:$helper"
    image=$(cat "$out/image-ref.txt")
    [[ "$image" == "$image_repo":m3-"${source_commit:0:7}"-* ]] ||
        { echo "Stop: the original image tag does not match its source commit." >&2; exit 1; }
    verify_cloud "$out"
)

case "${1:-}" in
    local) run_local ;;
    deploy) run_deploy "${2:-}" ;;
    verify) run_verify "${2:-}" ;;
    *) printf 'Usage: bash scripts/m3-rag-test-liam-check.sh local | deploy EVIDENCE_DIRECTORY | verify EVIDENCE_DIRECTORY\n' >&2; exit 2 ;;
esac
