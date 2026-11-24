#!/usr/bin/env bash
# Run the historical local and Cloud Run verification helper with Bash.
# Commit this helper and the reviewed startup wrapper, then run local before deploy.
# Uses the caller's existing gcloud session and only rag-service-test-liam.
# Disable command tracing before working with local or cloud credentials.
set +x
# Propagate command errors, unbound variables and pipeline failures.
set -euo pipefail
# Restrict permissions on newly created evidence and temporary credential files.
umask 077

# Identify the isolated M3 deployment, pinned corpus and reviewed startup inputs.
# Select the Google project that owns the isolated RAG deployment.
project=apcomp-215-508000
# Select the deployment region and its Artifact Registry hostname prefix.
region=us-central1
# Restrict this workflow to Liam's named Cloud Run test service.
service=rag-service-test-liam
# Select the team's runtime service account for the isolated Cloud Run revision.
runtime_identity=orchestrator-sa@apcomp-215-508000.iam.gserviceaccount.com
# Build the regional Artifact Registry hostname for image operations.
registry="$region-docker.pkg.dev"
# Construct the full registry repository path used for tagging test images.
image_repo="$registry/$project/landmarkersai/$service"
# Pin the published RAG index manifest to a specific dataset and build path.
manifest="gs://landmarkersai/rag-indexes/data-2026-10-26_v3/rag-20261101-174719-62c46847/manifest.json"
# Pin the GCS object generation for that manifest.
generation=1794127841762576
# Require the local source history to include this reviewed base commit.
base_commit=2881c56
# Identify the repository path of the startup wrapper subject to checksum verification.
wrapper=services/rag_service/start-cloud-run.sh
# Store the SHA-256 digest of the reviewed wrapper.
wrapper_sha=c539887be14fe7601a1dfc9047988ad6800d9037d7da05f5c4ec0efd6f1170c6
# Identify this test helper as another tracked input to the test evidence.
helper=scripts/m3-rag-test-liam-check.sh
# Select the wrapper's path inside the built container.
entrypoint=/app/rag_service/start-cloud-run.sh
# Store common Google CLI arguments together so each command uses the same project and quiet mode.
scope=(--project="$project" --quiet)
# Find the checkout containing the project under test.
repo=$(git rev-parse --show-toplevel)
# Run the remaining checks from the repository root.
cd "$repo"
# Record its canonical physical path for later evidence-directory validation.
repo=$(pwd -P)
# Initialize the optional per-request cloud identity token as empty for local calls.
token=

# Check that source lineage, tracked files and the reviewed entrypoint match the test prerequisites.
# Define the source verification used by local build and deployment.
check_source() {
    # Line 1 of 2 below: Test whether the reviewed historical commit is an ancestor of the current HEAD.
    # Line 2 of 2 below: Reject a different source lineage and explain the required base.
    git merge-base --is-ancestor "$base_commit" HEAD ||
        { echo "Stop: HEAD must contain reviewed commit $base_commit." >&2; return 1; }
    # Line 1 of 2 below: Look for tracked working-tree or index changes that would be omitted from git archive.
    # Line 2 of 2 below: Stop if the test could diverge from the committed sources being packaged.
    [[ -z $(git status --porcelain --untracked-files=no) ]] ||
        { echo "Stop: commit or preserve tracked changes before testing." >&2; return 1; }
    # Line 1 of 2 below: Confirm that both the startup wrapper and test helper are tracked.
    # Line 2 of 2 below: Describe the missing tracked inputs and return failure.
    git ls-files --error-unmatch "$wrapper" "$helper" >/dev/null ||
        { echo "Stop: commit the startup wrapper and this helper first." >&2; return 1; }
    # Line 1 of 2 below: Compare the wrapper's current bytes to the recorded digest.
    # Line 2 of 2 below: Stop if the file differs from the reviewed wrapper.
    [[ $(sha256sum "$wrapper" | cut -d ' ' -f 1) == "$wrapper_sha" ]] ||
        { echo "Stop: the startup wrapper differs from the reviewed version." >&2; return 1; }
    # Syntax-check the verified startup wrapper with its intended POSIX shell.
    sh -n "$wrapper"
# Finish defining the source guard.
}

# Issue local or private Cloud Run requests with the same status-capture routine.
# Define the HTTP client wrapper that adds credentials only for authenticated checks.
rag_curl() {
    # Detect whether the cloud verification has supplied an identity token.
    if [[ -n "$token" ]]; then
        # Pass the bearer header to curl through standard input and forward the request arguments.
        printf 'Authorization: Bearer %s\n' "$token" | curl --header @- "$@"
    # Select a plain HTTP call when the token is empty.
    else
        # Invoke curl with the caller's arguments for the local test endpoint.
        curl "$@"
    # Finish selecting the request's authentication mode.
    fi
# End the shared curl wrapper.
}

# Define the helper that records one request's body, status and errors.
request_rag() {
    # Bind the HTTP method, destination, evidence filename, optional request file and return status.
    local method=$1 url=$2 stem=$3 payload=${4:-} code rc=0
    # Choose the shorter-deadline path for a GET request.
    if [[ "$method" == GET ]]; then
        # Line 1 of 2 below: Request a quiet GET with response-body retention on errors and a thirty-second limit.
        # Line 2 of 2 below: Save the body and stderr separately, capture the HTTP status and remember any curl failure.
        code=$(rag_curl --fail-with-body -sS --max-time 30 \
            --output "$stem.json" --write-out '%{http_code}' "$url" 2> "$stem.curl.stderr") || rc=$?
    # Use the longer deadline for a JSON submission.
    else
        # Line 1 of 3 below: Allow up to 150 seconds for a retrieval or query response, retaining its body on failure.
        # Line 2 of 3 below: Mark the body as JSON and stream the exact bytes of the prepared request file.
        # Line 3 of 3 below: Save this response and diagnostic output and retain the curl exit status.
        code=$(rag_curl --fail-with-body -sS --max-time 150 \
            --header 'Content-Type: application/json' --data-binary "@$payload" \
            --output "$stem.json" --write-out '%{http_code}' "$url" 2> "$stem.curl.stderr") || rc=$?
    # Finish selecting the HTTP request form.
    fi
    # Record the HTTP status beside the response file for later inspection.
    printf '%s\n' "$code" > "$stem.http-status.txt"
    # Print the method, destination and returned status to the check log.
    printf '%s %s HTTP_STATUS=%s\n' "$method" "$url" "$code"
    # Treat a transport failure or any status other than 200 as a failed check.
    if (( rc != 0 )) || [[ "$code" != 200 ]]; then
        # Copy curl's saved diagnostic to standard error.
        cat "$stem.curl.stderr" >&2
        # Identify the retained evidence files for inspecting the failure.
        echo "Stop: response body and HTTP status retained at $stem.*" >&2
        # Return an error to the caller.
        return 1
    # End HTTP status validation.
    fi
# End the request capture helper.
}

# Exercise the restored index and missing-prediction responses using the same fixtures locally and in Cloud Run.
# Define a contract check parameterized by service URL and evidence directory.
check_rag() {
    # Bind the base URL and output directory for this run.
    local base=$1 evidence=$2
    # Ensure the output directory exists before writing control requests.
    mkdir -p "$evidence"
    # Line 1 of 3 below: Write the normal missing-prediction control request as literal JSON.
    # Line 2 of 3 below: Select a historic-window query with empty property context and no prediction.
    # Line 3 of 3 below: End the literal JSON body for the empty-prediction control.
    cat > "$evidence/request.json" <<'JSON'
{"query":"historic wood window replacement with aluminum double hung windows","property_context":{},"prediction":{}}
JSON
    # Line 1 of 3 below: Write a separate request that contains a failed classification and stale-looking fields.
    # Line 2 of 3 below: Supply a FAILED prediction with a staff label and zero score to exercise failure handling.
    # Line 3 of 3 below: Finish the failed-prediction input file.
    cat > "$evidence/failed-prediction-request.json" <<'JSON'
{"query":"historic wood window replacement with aluminum double hung windows","property_context":{},"prediction":{"model_status":"FAILED","predicted_pathway":"STAFF","commission_probability":0.0}}
JSON
    # Capture service health and stop further checks when the request fails.
    request_rag GET "$base/health" "$evidence/health" || return
    # Submit the control to the retrieval-only route and retain its response.
    request_rag POST "$base/retrieve" "$evidence/retrieve" "$evidence/request.json" || return
    # Query the RAG app with the empty prediction.
    request_rag POST "$base/query" "$evidence/query-empty" "$evidence/request.json" || return
    # Query it again with the failed prediction so handling of stale fields can be verified.
    request_rag POST "$base/query" "$evidence/query-failed" "$evidence/failed-prediction-request.json" || return

    # Line 1 of 49 below: Run validation against the captured response files in the evidence directory.
    # Line 2 of 49 below: Import JSON parsing for the stored responses.
    # Line 3 of 49 below: Use command-line arguments and readable exit messages in the fixture validator.
    # Line 4 of 49 below: Import path construction for the response-file names.
    # Line 6 of 49 below: Select the directory of the four captured responses.
    # Line 7 of 49 below: Begin the expected identity fields for the pinned local index.
    # Line 8 of 49 below: Require the service to identify itself as healthy.
    # Line 9 of 49 below: Require the collection of New York City landmark records.
    # Line 10 of 49 below: Require this service to use an embedded Chroma index.
    # Line 11 of 49 below: Check that the restored collection contains the expected 21,127 records.
    # Line 12 of 49 below: Check that the index belongs to the named v3 data release.
    # Line 13 of 49 below: Check that the snapshot reports the verified November build identifier.
    # Line 14 of 49 below: Finish defining the expected index identity.
    # Line 15 of 49 below: Store the exact fallback report expected when no usable prediction exists.
    # Line 17 of 49 below: Define a predicate for nonempty, substantive docket, address and rule text.
    # Line 18 of 49 below: Accept strings with content other than the listed blank or missing-value markers.
    # Line 20 of 49 below: Visit each health, retrieval and failed/empty-prediction response.
    # Line 21 of 49 below: Read the selected response JSON from the current evidence directory.
    # Line 22 of 49 below: Use top-level health metadata or the response's nested index description as appropriate.
    # Line 23 of 49 below: Compare every expected service and index identity field with the response.
    # Line 24 of 49 below: Exit with the failing request name if any index identity field differs.
    # Line 25 of 49 below: Run the rule and permit checks for endpoints that actually return evidence.
    # Line 26 of 49 below: Select the typed match groups or use an empty mapping when missing.
    # Line 27 of 49 below: Take the matched permit list for this control.
    # Line 28 of 49 below: Read the combined permit text actually returned to the caller.
    # Line 29 of 49 below: Require rule records and substantive rendered rule text.
    # Line 30 of 49 below: Report which response is missing usable rule evidence.
    # Line 31 of 49 below: Require exactly two permit hits for the chosen control query.
    # Line 32 of 49 below: Exit with the response name if that expected count changes.
    # Line 33 of 49 below: Check each individual retrieved permit.
    # Line 34 of 49 below: Read this permit's metadata mapping.
    # Line 35 of 49 below: Require substantive docket and address values in that metadata.
    # Line 36 of 49 below: Identify the permit where metadata is missing.
    # Line 37 of 49 below: Extract the evidence text belonging to the permit.
    # Line 38 of 49 below: Check that the permit document exists and appears in the combined response.
    # Line 39 of 49 below: Also verify that the displayed docket agrees with its metadata.
    # Line 40 of 49 below: Also verify that the rendered address agrees with its metadata.
    # Line 41 of 49 below: Report the permit whose displayed evidence diverges from its metadata.
    # Line 42 of 49 below: Print the verified permit ID, docket and address as an evidence record.
    # Line 43 of 49 below: Check that the retrieval-only endpoint explicitly reports no generation.
    # Line 44 of 49 below: Reject a retrieval response that cannot establish that generation was skipped.
    # Line 45 of 49 below: Compare each query response to the fixed prediction-unavailable report text.
    # Line 46 of 49 below: Report a query response that used an unexpected report for missing or failed prediction.
    # Line 47 of 49 below: Print the successful endpoint check with its verified build and count.
    # Line 48 of 49 below: Summarize the deterministic behavior checked across both missing-prediction cases.
    # Line 49 of 49 below: End the Python fixture validator.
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
# End the shared RAG endpoint check.
}

# Build an immutable local image from the committed checkout and collect passing evidence before deployment.
# Define the isolated local test in a subshell so cleanup and variables stay scoped.
run_local() (
    # Set aside local names for evidence, build context, container, image, credential, port and commit.
    local out context container image adc port commit
    # Verify the tracked source and wrapper before creating the test image.
    check_source
    # Resolve the exact commit to archive and identify in the evidence.
    commit=$(git rev-parse HEAD)
    # Choose the existing user ADC file from Google configuration or an explicit override.
    adc=${GOOGLE_APPLICATION_CREDENTIALS:-${CLOUDSDK_CONFIG:-$HOME/.config/gcloud}/application_default_credentials.json}
    # Line 1 of 2 below: Require that the credential source has nonzero contents.
    # Line 2 of 2 below: Explain how to select the credential and stop if the source is empty or missing.
    test -s "$adc" ||
        { echo "Set GOOGLE_APPLICATION_CREDENTIALS to your existing local ADC JSON file." >&2; exit 1; }
    # Resolve the host credential path before constructing the Docker bind mount.
    adc=$(realpath "$adc")
    # Select a configurable loopback port distinct from the main service port.
    port=${RAG_TEST_PORT:-18004}

    # Create the local parent directory for evidence from isolated test runs.
    mkdir -p var/integration-checks
    # Allocate a unique evidence subdirectory under the repository.
    out=$(mktemp -d "$repo/var/integration-checks/m3-rag-test-liam-XXXXXXXX")
    # Show where this run's responses and logs will be retained.
    printf 'Evidence directory: %s\n' "$out"
    # Save the commit identifier used for the archived build.
    printf '%s\n' "$commit" > "$out/source-commit.txt"
    # Record both input file hashes alongside the local test evidence.
    sha256sum "$wrapper" "$helper" > "$out/source-files.sha256"
    # Allocate a clean temporary Docker build context.
    context=$(mktemp -d)
    # Initialize the test-container ID before installing its cleanup hook.
    container=
    # Retain logs on success or failure, then remove only this owned test container.
    # On exit, retain this container's log, remove the test container, and remove the temporary build context.
    trap 'if [[ -n ${container:-} ]]; then docker logs "$container" > "$out/local-startup.log" 2>&1 || true; docker rm -f "$container" >/dev/null 2>&1 || true; fi; rm -rf "$context"' EXIT

    # HEAD includes both reviewed files. Untracked files never enter this context.
    # Extract the selected Git commit into the clean build directory.
    git archive "$commit" | tar -x -C "$context"
    # Build a test image tag from the abbreviated commit and UTC timestamp.
    image="$image_repo:m3-${commit:0:7}-$(date -u +%Y%m%d%H%M%S)"
    # Line 1 of 2 below: Target linux/amd64 and select the RAG Dockerfile from the archived checkout.
    # Line 2 of 2 below: Tag the build using the recorded image name and retain combined build output.
    docker build --platform linux/amd64 -f "$context/services/rag_service/Dockerfile" \
        -t "$image" "$context" 2>&1 | tee "$out/build.log"
    # Save the image tag so later cloud steps can locate the tested image.
    printf '%s\n' "$image" > "$out/image-ref.txt"
    # Save its local Docker image ID so a changed tag can be detected.
    docker image inspect --format '{{.Id}}' "$image" > "$out/image-id.txt"

    # Line 1 of 7 below: Start the test container detached with a memory limit and an explicit shell entrypoint.
    # Line 2 of 7 below: Bind its HTTP listener only to the selected host loopback port.
    # Line 3 of 7 below: Mount the ADC file read-only at the test container's credential location.
    # Line 4 of 7 below: Direct Google client libraries to this mounted file.
    # Line 5 of 7 below: Set the listening port, cloud project and provider location.
    # Line 6 of 7 below: Supply the verified manifest and the pinned GCS generation.
    # Line 7 of 7 below: Run the selected startup wrapper and capture the resulting container ID.
    container=$(docker run -d --memory=2g --entrypoint /bin/sh \
        -p "127.0.0.1:$port:8001" \
        --mount "type=bind,source=$adc,target=/tmp/m3-rag-adc.json,readonly" \
        -e GOOGLE_APPLICATION_CREDENTIALS=/tmp/m3-rag-adc.json \
        -e PORT=8001 -e GCP_PROJECT="$project" -e GCP_LOCATION=global \
        -e RAG_MANIFEST_URI="$manifest" -e RAG_MANIFEST_GENERATION="$generation" \
        "$image" "$entrypoint")

    # Build the local base URL for the HTTP contract test.
    local base="http://127.0.0.1:$port"
    # Try readiness up to ninety times while checking the container state.
    for (( attempt=1; attempt<=90; attempt++ )); do
        # Leave the loop once the health endpoint succeeds within a three-second request.
        if curl -fs --max-time 3 "$base/health" >/dev/null; then break; fi
        # Line 1 of 2 below: Confirm the container is still running after an unsuccessful probe.
        # Line 2 of 2 below: Stop and identify the retained startup log when the container exited.
        [[ $(docker inspect --format '{{.State.Running}}' "$container") == true ]] ||
            { echo "Startup exited. See $out/local-startup.log." >&2; exit 1; }
        # Allow two seconds before the next readiness attempt.
        sleep 2
    # End the readiness loop.
    done
    # Execute the four RAG request checks on loopback and save their output.
    check_rag "$base" "$out/local" 2>&1 | tee "$out/local-check.log"
    # Write a local pass marker after successful endpoint validation.
    touch "$out/local.pass"
    # Report the evidence directory accepted by the subsequent deploy step.
    printf 'Local checks passed. Use this evidence directory for deploy: %s\n' "$out"
# Close the subshell that owns the build context and test container.
)

# Verify the deployed revision identity and traffic before making health and retrieval requests against it.
# Define the cloud verification function in a subshell so registry cleanup and tokens stay scoped to this check.
verify_cloud() (
    # Reserve local names for evidence files, the expected image, the live URL, the revision and the registry login.
    local out=$1 evidence expected_ref url revision auth_config
    # Read the immutable image reference produced during the push.
    expected_ref=$(cat "$out/image-digest.txt")
    # Line 1 of 2 below: Require the expected repository and a full SHA-256 digest before using this reference in registry queries.
    # Line 2 of 2 below: Stop verification if the saved image reference is malformed.
    [[ "$expected_ref" == "$image_repo@"* && "${expected_ref#"$image_repo@"}" =~ ^sha256:[0-9a-f]{64}$ ]] ||
        { echo "Stop: recorded immutable image reference is invalid." >&2; exit 1; }
    # Create a new directory for this verification attempt inside the original evidence directory.
    evidence=$(mktemp -d "$out/verify-XXXXXXXX")
    # Print the directory so the operator can inspect this particular attempt.
    printf 'Verification directory: %s\n' "$evidence"
    # Carry the tested commit into the new verification record.
    cp "$out/source-commit.txt" "$evidence/source-commit.txt"
    # Record the image reference this attempt expects Cloud Run to serve.
    printf '%s\n' "$expected_ref" > "$evidence/requested-image.txt"
    # Record which gcloud account ran this verification.
    gcloud config get-value account > "$evidence/gcloud-account.txt"
    # Line 1 of 3 below: Describe the selected Cloud Run service under the explicit project and region.
    # Line 2 of 3 below: Limit the service record to its name, URL, traffic split and ready/created revisions.
    # Line 3 of 3 below: Save that service description for the checks below.
    gcloud run services describe "$service" "${scope[@]}" --region="$region" \
        --format='json(metadata.name,status.url,status.traffic,status.latestReadyRevisionName,status.latestCreatedRevisionName)' \
        > "$evidence/service-after.json"
    # Resolve the URL only after proving every request goes to the newly ready revision.
    # Line 1 of 19 below: Feed the service record and expected service name to Python and capture the verified URL.
    # Line 2 of 19 below: Decode the gcloud service record as JSON.
    # Line 3 of 19 below: Read positional arguments, report failed invariants and return a failing process status.
    # Line 4 of 19 below: Read the saved service record from its file path.
    # Line 6 of 19 below: Load the saved service description into a mapping.
    # Line 7 of 19 below: Select the status section containing the serving URL, traffic and revision.
    # Line 8 of 19 below: Read the latest revision that reports ready.
    # Line 9 of 19 below: Compare the returned name with the requested service and verify the latest created revision is ready.
    # Line 10 of 19 below: Stop before querying an unintended service or stale revision.
    # Line 11 of 19 below: Keep only traffic targets that receive a positive percentage of requests.
    # Line 12 of 19 below: Require the positive targets to sum to 100 percent and all point to the latest ready revision.
    # Line 13 of 19 below: Reject a split in which a request could reach another revision.
    # Line 14 of 19 below: Read the URL from service status, using an empty string when absent.
    # Line 15 of 19 below: Require an HTTPS scheme before sending authenticated checks.
    # Line 16 of 19 below: Stop if Cloud Run did not supply a usable HTTPS URL.
    # Line 17 of 19 below: Emit only the verified URL for the enclosing command substitution.
    # Line 18 of 19 below: End the Python program extracted by the shell's heredoc.
    # Line 19 of 19 below: Finish assigning Python's output to the URL variable.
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
    # Show the validated service URL and save it alongside the traffic evidence.
    printf '%s\n' "$url" | tee "$evidence/service-url.txt"
    # Read the latest ready revision from the previously validated service record.
    revision=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["status"]["latestReadyRevisionName"])' "$evidence/service-after.json")
    # Line 1 of 2 below: Query that particular revision in the same project and region.
    # Line 2 of 2 below: Retain its name and image digest as the deployment record.
    gcloud run revisions describe "$revision" "${scope[@]}" --region="$region" \
        --format='json(metadata.name,status.imageDigest)' > "$evidence/deployed-revision.json"

    # Read the pinned registry index and prove that Cloud Run selected its amd64 image.
    # Allocate a temporary Docker configuration for authenticated manifest inspection.
    auth_config=$(mktemp -d)
    # Remove that temporary registry configuration when the verification subshell exits.
    trap 'rm -rf "$auth_config"' EXIT
    # Line 1 of 2 below: Obtain an access token for the registry and pass it directly down the pipe.
    # Line 2 of 2 below: Log Docker into the registry with the temporary configuration and token on stdin.
    gcloud auth print-access-token "${scope[@]}" |
        docker --config "$auth_config" login -u oauth2accesstoken --password-stdin "$registry"
    # Inspect the pinned registry reference and save its manifest or multi-platform index.
    docker --config "$auth_config" manifest inspect "$expected_ref" > "$evidence/pushed-manifest.json"
    # Check the revision digest against either the specified manifest or the unique Linux AMD64 child of its index.
    # Line 1 of 30 below: Give the verifier the two JSON records, expected image reference and output path.
    # Line 2 of 30 below: Read the image records and serialize the verification proof.
    # Line 3 of 30 below: Match and validate the deployed repository and digest format.
    # Line 4 of 30 below: Retrieve the positional inputs and terminate on verification failures.
    # Line 5 of 30 below: Read and write the verification files through their paths.
    # Line 7 of 30 below: Load the deployed revision's name and digest.
    # Line 8 of 30 below: Load the pushed registry manifest or image index.
    # Line 9 of 30 below: Retrieve the expected immutable image reference from the shell.
    # Line 10 of 30 below: Separate its repository name from the parent digest at the last at-sign.
    # Line 11 of 30 below: Read the image Cloud Run reports serving, leaving an empty string if absent.
    # Line 12 of 30 below: Require the same repository and a syntactically valid SHA-256 digest.
    # Line 13 of 30 below: Report the unexpected deployed image and stop the test.
    # Line 14 of 30 below: Isolate the deployed digest for comparison with the parent or child.
    # Line 15 of 30 below: Start the proof with the requested and actually deployed image references.
    # Line 16 of 30 below: Check whether Cloud Run reports the exact digest requested during deployment.
    # Line 17 of 30 below: Mark an exact digest match in the saved proof.
    # Line 18 of 30 below: Handle registries that return a multi-platform index with a separate deployed child digest.
    # Line 19 of 30 below: Iterate through child manifests recorded in the registry index.
    # Line 20 of 30 below: Select children built for Linux.
    # Line 21 of 30 below: Narrow the candidates to the AMD64 architecture used by the deployment.
    # Line 22 of 30 below: Accept an OCI image manifest as one valid child format.
    # Line 23 of 30 below: Also accept the Docker distribution schema-two image manifest format.
    # Line 24 of 30 below: Require a unique candidate whose digest equals the one reported for the revision.
    # Line 25 of 30 below: Check that this child describes a supported image manifest format.
    # Line 26 of 30 below: Reject a different digest, ambiguous set of children or incompatible artifact type.
    # Line 27 of 30 below: Record how the index membership was proven along with the selected platform.
    # Line 28 of 30 below: Save an indented JSON proof with a final newline for later inspection.
    # Line 29 of 30 below: Report the deployed reference and the successful verification method.
    # Line 30 of 30 below: End the embedded digest-verification program.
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
    # Obtain the identity token used by the authenticated Cloud Run requests.
    token=$(gcloud auth print-identity-token "${scope[@]}")
    # Run the same service checks as the local run and save their combined output.
    check_rag "$url" "$evidence/cloud" 2>&1 | tee "$evidence/cloud-check.log"
    # Drop the token variable after the authenticated requests finish.
    unset token
    # Report the URL and verification folder for team review.
    printf 'Cloud RAG checks passed. Send Nick %s and %s/cloud/ results.\n' "$url" "$evidence"
# Close the verification subshell and run its registry-config cleanup.
)

# Deploy the exact locally tested image to the isolated Cloud Run service and then verify what it serves.
# Start the deployment function in its own subshell to scope registry state and traps.
run_deploy() (
    # Allocate variables for the run directory, image name, registry digest and Docker connection.
    local out image digest auth_config docker_host
    # Verify the current repository and reviewed startup wrapper before doing deployment work.
    check_source
    # Resolve the required passing local run directory to its canonical absolute path.
    out=$(realpath "${1:?Give the evidence directory printed by the local run}")
    # Line 1 of 2 below: Require this project's expected evidence directory pattern and a recorded local pass.
    # Line 2 of 2 below: Stop before pushing when the local-run evidence is missing or outside the expected location.
    [[ "$out" == "$repo"/var/integration-checks/m3-rag-test-liam-* && -f "$out/local.pass" ]] ||
        { echo "Stop: a passing local run is required." >&2; exit 1; }
    # Line 1 of 2 below: Compare the current Git commit with the commit used by the passing local test.
    # Line 2 of 2 below: Reject deployment if the checkout has moved since that local build.
    [[ $(git rev-parse HEAD) == "$(cat "$out/source-commit.txt")" ]] ||
        { echo "Stop: HEAD changed since the passing local run. Repeat local." >&2; exit 1; }
    # Recompute the source checksums recorded by the local run and fail on differences.
    sha256sum --check --quiet "$out/source-files.sha256"
    # Read the locally tested image tag from the evidence directory.
    image=$(cat "$out/image-ref.txt")
    # Line 1 of 2 below: Check the tag's repository/prefix and confirm Docker still has the tested image ID.
    # Line 2 of 2 below: Stop if a tag now names a different image or the tested image is missing.
    [[ "$image" == "$image_repo":m3-* && $(docker image inspect --format '{{.Id}}' "$image") == "$(cat "$out/image-id.txt")" ]] ||
        { echo "Stop: local image no longer matches the tested image." >&2; exit 1; }
    # Print the evidence location and target Cloud Run service for the operator.
    printf 'Evidence directory: %s\nCloud Run service: %s\n' "$out" "$service"
    # Record the currently selected gcloud account in the deployment evidence.
    gcloud config get-value account > "$out/gcloud-account.txt"

    # An existing isolated test service may be updated. Its IAM policy is untouched.
    # Line 1 of 3 below: Inspect the isolated service and distinguish an existing deployment from a new one.
    # Line 2 of 3 below: Request the service identity, URL, traffic and configured runtime service account.
    # Line 3 of 3 below: Save the successful response and diagnostic stderr separately for the following branch.
    if gcloud run services describe "$service" "${scope[@]}" --region="$region" \
        --format='json(metadata.name,status.url,status.traffic,spec.template.spec.serviceAccountName)' \
        > "$out/service-before.json" 2> "$out/service-before.stderr"; then
        # Line 1 of 9 below: Pass the saved service description and proposed runtime identity to a short inspection program.
        # Line 2 of 9 below: Read gcloud's service description as JSON.
        # Line 3 of 9 below: Access the service-record path and selected runtime identity supplied by the shell.
        # Line 4 of 9 below: Open the saved service description for reading.
        # Line 5 of 9 below: Parse its JSON content before retrieving the service template.
        # Line 6 of 9 below: Look up the existing runtime service account in the revision template.
        # Line 7 of 9 below: Print the existing runtime identity for the operator to review.
        # Line 8 of 9 below: Print the runtime identity selected for the upcoming deploy.
        # Line 9 of 9 below: End the runtime identity inspection program.
        python3 - "$out/service-before.json" "$runtime_identity" <<'PY'
import json
import sys
with open(sys.argv[1]) as stream:
    data = json.load(stream)
identity = data["spec"]["template"]["spec"].get("serviceAccountName")
print(f"Existing test runtime identity: {identity}")
print(f"Selected test runtime identity: {sys.argv[2]}")
PY
    # Handle lookup failures other than an absent test service.
    elif ! grep -qE 'NOT_FOUND|Cannot find service' "$out/service-before.stderr"; then
        # Surface the actual service-inspection diagnostic.
        cat "$out/service-before.stderr" >&2
        # Explain why deployment cannot proceed without understanding the current service.
        echo "Stop: unable to inspect the isolated test service." >&2
        # Return a failure before changing the service.
        exit 1
    # Finish the existing-service inspection branch.
    fi

    # Keep registry credentials in an isolated temporary Docker config.
    # Create a temporary home for the registry login used during this push.
    auth_config=$(mktemp -d)
    # Remove that temporary Docker configuration when the deployment subshell exits.
    trap 'rm -rf "$auth_config"' EXIT
    # Use the configured Docker daemon or resolve the active context's host before switching client configuration.
    docker_host=${DOCKER_HOST:-$(docker context inspect --format '{{.Endpoints.docker.Host}}' "$(docker context show)")}
    # Line 1 of 2 below: Ask gcloud for the registry access token and pipe it directly to Docker.
    # Line 2 of 2 below: Log in to the selected registry with temporary credentials read on stdin.
    gcloud auth print-access-token "${scope[@]}" |
        docker --config "$auth_config" login -u oauth2accesstoken --password-stdin "$registry"
    # Push the tested image to the registry using the original Docker daemon and save the output.
    docker --config "$auth_config" --host "$docker_host" push "$image" 2>&1 | tee "$out/push.log"
    # Extract the final SHA-256 digest printed by the image push.
    digest=$(sed -nE 's/.*digest: (sha256:[0-9a-f]{64}).*/\1/p' "$out/push.log" | tail -n 1)
    # Line 1 of 2 below: Require a complete hexadecimal SHA-256 digest before deploying.
    # Line 2 of 2 below: Stop if Docker did not return a usable digest for this push.
    [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]] ||
        { echo "Stop: could not verify the pushed image digest." >&2; exit 1; }
    # Combine repository and digest into the immutable reference and save it for later verification.
    printf '%s@%s\n' "$image_repo" "$digest" | tee "$out/image-digest.txt"

    # Explicit startup override applies only to the isolated test service.
    # Omitting authentication flags preserves existing IAM; a new service keeps its default.
    # Line 1 of 6 below: Deploy the isolated test service in the configured project and region.
    # Line 2 of 6 below: Pin the pushed image by digest and run the reviewed wrapper via the shell.
    # Line 3 of 6 below: Use the selected runtime service account for this test revision.
    # Line 4 of 6 below: Set the service port, per-instance memory and concurrency, scale-to-zero minimum and single-instance cap.
    # Line 5 of 6 below: Set the project, model location, manifest generation and embedded Chroma mode on the test service.
    # Line 6 of 6 below: Record both the deployment output and errors in the evidence directory.
    gcloud run deploy "$service" "${scope[@]}" --region="$region" \
        --image="$image_repo@$digest" --command=/bin/sh --args="$entrypoint" \
        --service-account="$runtime_identity" \
        --port=8001 --memory=2Gi --concurrency=1 --min-instances=0 --max-instances=1 \
        --update-env-vars="GCP_PROJECT=$project,GCP_LOCATION=global,RAG_MANIFEST_URI=$manifest,RAG_MANIFEST_GENERATION=$generation,CHROMA_SERVER_HOST=,CHROMA_REQUIRE_HTTP=0" \
        2>&1 | tee "$out/deploy.log"

    # Verify image identity, routing, health and retrieval for the deployed revision.
    verify_cloud "$out"
# End the deployment subshell and remove its temporary registry credentials.
)

# Allow a saved passing run to be checked again against Cloud Run without pushing or deploying an image.
# Begin the verification-only function in its own subshell.
run_verify() (
    # Reserve local names for the evidence directory, original commit and tested image tag.
    local out source_commit image
    # Resolve the required path to the original passing run.
    out=$(realpath "${1:?Give the evidence directory printed by the passing local run}")
    # Line 1 of 2 below: Require the expected test-evidence directory naming and its local pass marker.
    # Line 2 of 2 below: Stop when the provided run has no acceptable local pass record.
    [[ "$out" == "$repo"/var/integration-checks/m3-rag-test-liam-* && -f "$out/local.pass" ]] ||
        { echo "Stop: a passing local run is required." >&2; exit 1; }
    # Read the source commit associated with the tested image.
    source_commit=$(cat "$out/source-commit.txt")
    # Line 1 of 2 below: Require a full hexadecimal Git commit ID in the evidence file.
    # Line 2 of 2 below: Reject an absent or malformed source commit before inspecting Git objects.
    [[ "$source_commit" =~ ^[0-9a-f]{40}$ ]] ||
        { echo "Stop: the original source commit is missing or invalid." >&2; exit 1; }
    # Verify that the original commit includes the required base commit in its history.
    git merge-base --is-ancestor "$base_commit" "$source_commit"
    # Line 1 of 2 below: Hash the reviewed wrapper from that original commit and compare it with the pinned digest.
    # Line 2 of 2 below: Stop when the historical source does not contain the exact reviewed wrapper.
    [[ $(git show "$source_commit:$wrapper" | sha256sum | cut -d ' ' -f 1) == "$wrapper_sha" ]] ||
        { echo "Stop: the original source does not contain the reviewed startup wrapper." >&2; exit 1; }
    # Ensure the historical commit includes the integration-check helper.
    git cat-file -e "$source_commit:$helper"
    # Read the original image tag from the run evidence.
    image=$(cat "$out/image-ref.txt")
    # Line 1 of 2 below: Check the repository and compare the tag's commit prefix against the historical source.
    # Line 2 of 2 below: Reject an image tag that cannot be linked to this run's source commit.
    [[ "$image" == "$image_repo":m3-"${source_commit:0:7}"-* ]] ||
        { echo "Stop: the original image tag does not match its source commit." >&2; exit 1; }
    # Recheck the live cloud revision and collect fresh verification evidence.
    verify_cloud "$out"
# Close the verification-only subshell.
)

# Select exactly one workflow according to the first command-line argument.
# Dispatch on the requested mode or an empty string if omitted.
case "${1:-}" in
    # Run the local integration checks for the local subcommand.
    local) run_local ;;
    # Deploy the previously tested image using the evidence path supplied as the second argument.
    deploy) run_deploy "${2:-}" ;;
    # Recheck the deployed test revision against the selected evidence directory.
    verify) run_verify "${2:-}" ;;
    # Print valid modes to stderr and return a usage error for an unrecognized or missing mode.
    *) printf 'Usage: bash scripts/m3-rag-test-liam-check.sh local | deploy EVIDENCE_DIRECTORY | verify EVIDENCE_DIRECTORY\n' >&2; exit 2 ;;
# End the command dispatcher.
esac
