# Describe the scope of this component: Export measured new-bucket RAG evidence and a small API handoff for Nick.
"""Export measured new-bucket RAG evidence and a small API handoff for Nick."""

import argparse  # Accept the checkout containing the actual runtime records.
from datetime import datetime, timezone  # Identify the collection time in UTC.
import hashlib  # Compare tested source bytes with the checkout being handed off.
import json  # Read and write the existing machine-readable evidence.
from pathlib import Path  # Keep generated evidence beneath the selected repository.
import shutil  # Copy only the explicitly selected small JSON records.
import subprocess  # Record Git identity without reading credentials or environment values.
import rag_handoff  # Check all source files that determined the actual built image.

# Pin the digest of the archive validated for the handoff.
EXPECTED_SHA = "592d0a60a01fd2cf4ea64f6f0a03eff88bb3dfa038970c44cf78238debbdda56"
# Require the build ID of the tested Chroma index.
EXPECTED_BUILD = "rag-20261101-174719-62c46847"
# Require the known totals for the restored permit and rule entries.
EXPECTED_COUNTS = {"rule": 1127, "permit": 20000, "total": 21127}
# Track the source files whose contents the HTTP check fingerprinted.
CODE_PATHS = (
    # Include the serving module that owns the API response.
    "services/rag_service/src/app.py",
    # Include the collection lookup used by the service.
    "services/rag_service/src/vector_db.py",
    # Include the snapshot restoration logic that selected the data.
    "services/rag_service/src/rag_restore.py",
    # Include the checker that recorded the observed response.
    "scripts/check_rag_serving.py",
    # Finish constructing CODE_PATHS.
)


# Read a required evidence file; an absent record is a real blocker.
def read_json(path):  # Read a required evidence file; an absent record is a real blocker.
    # Return the result of json.loads(Path(path).read_text(encoding='utf-8')).
    return json.loads(Path(path).read_text(encoding="utf-8"))


# Identify the actual source bytes rather than only a commit label.
def digest(path):  # Identify the actual source bytes rather than only a commit label.
    # Return the result of hashlib.sha256(Path(path).read_bytes()).hexdigest().
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# Limit evidence collection to this checkout's runtime folder.
def runtime_path(repo, value):  # Limit evidence collection to this checkout's runtime folder.
    # For path, normalize this path against the filesystem.
    path = Path(value).resolve()
    # Detect the case reported as “An evidence path points outside this checkout's RAG handoff runtime”.
    if not path.is_relative_to((repo / "var/rag-handoff").resolve()):
        # Stop this operation and report An evidence path points outside this checkout's RAG handoff runtime.
        raise ValueError("An evidence path points outside this checkout's RAG handoff runtime")
    # Return the result of path.
    return path


# Require one consistent restored artifact and successful HTTP check.
def validate(repo, state):  # Require one consistent restored artifact and successful HTTP check.
    # Detect the case reported as “This final-configuration handoff requires the team's apcomp-215-508000 project”.
    if state.get("project") != "apcomp-215-508000":
        # Stop this operation and report This final-configuration handoff requires the team's apcomp-215-508000 project.
        raise ValueError("This final-configuration handoff requires the team's apcomp-215-508000 project")
    # Detect the case reported as “Image source changed after build; rebuild and verify the selected service before collecting evidence”.  # noqa: E501
    if rag_handoff.json_hash(rag_handoff.source_hashes(repo)) != state.get("image_code_sha256"):
        # Stop this operation and report Image source changed after build; rebuild and verify the selected service before collecting evidence.  # noqa: E501
        raise ValueError(
            "Image source changed after build; rebuild and verify the selected service before collecting evidence"
        )
    # For receipt_path, call runtime_path with repo.
    receipt_path = runtime_path(repo, state["restore_receipt"])
    # For verification_path, call runtime_path with repo.
    verification_path = runtime_path(repo, state["verification_file"])
    # For check_dir, call runtime_path with repo.
    check_dir = runtime_path(repo, state["last_check_dir"])
    # For receipt, read structured evidence from receipt_path.
    receipt = read_json(receipt_path)
    # For verification, read structured evidence from verification_path.
    verification = read_json(verification_path)
    # For check, read structured evidence from check_dir / 'serving-check.json'.
    check = read_json(check_dir / "serving-check.json")
    # Detect the case reported as “The selected consumer is not the known completed RAG build”.
    if receipt.get("status") != "RESTORED" or receipt.get("index_build_id") != EXPECTED_BUILD:
        # Stop this operation and report The selected consumer is not the known completed RAG build.
        raise ValueError("The selected consumer is not the known completed RAG build")
    # Detect the case reported as “The restored data version or expected counts changed”.
    if receipt.get("data_version") != "data-2026-10-26_v3" or receipt.get("expected_counts") != EXPECTED_COUNTS:
        # Stop this operation and report The restored data version or expected counts changed.
        raise ValueError("The restored data version or expected counts changed")
    # Process each item from (receipt['manifest'], receipt['snapshot']).
    for item in (receipt["manifest"], receipt["snapshot"]):
        # Detect the case reported as “This record still uses another bucket; restore the new-bucket artifact first”.
        if not item["uri"].startswith("gs://landmarkersai/rag-indexes/"):
            # Stop this operation and report This record still uses another bucket; restore the new-bucket artifact first.  # noqa: E501
            raise ValueError("This record still uses another bucket; restore the new-bucket artifact first")
        # Detect the case reported as “The artifact record lacks an exact GCS generation”.
        if type(item.get("generation")) is not int or item["generation"] <= 0:
            # Stop this operation and report The artifact record lacks an exact GCS generation.
            raise ValueError("The artifact record lacks an exact GCS generation")
    # Detect the case reported as “The restored snapshot is not byte-identical to the tested RAG snapshot”.
    if receipt["snapshot"].get("sha256") != EXPECTED_SHA:
        # Stop this operation and report The restored snapshot is not byte-identical to the tested RAG snapshot.
        raise ValueError("The restored snapshot is not byte-identical to the tested RAG snapshot")
    # Detect the case reported as “The actual restored database counts/query check has not passed”.
    if verification.get("status") != "verified" or verification.get("counts") != EXPECTED_COUNTS:
        # Stop this operation and report The actual restored database counts/query check has not passed.
        raise ValueError("The actual restored database counts/query check has not passed")
    # Detect the case reported as “The database verification refers to another data version”.
    if verification.get("data_version") != receipt["data_version"]:
        # Stop this operation and report The database verification refers to another data version.
        raise ValueError("The database verification refers to another data version")
    # Detect the case reported as “A real successful --generate check is required; readiness alone is insufficient”.
    if check.get("status") != "RAG_SERVING_SMOKE_PASSED":
        # Stop this operation and report A real successful --generate check is required; readiness alone is insufficient.  # noqa: E501
        raise ValueError("A real successful --generate check is required; readiness alone is insufficient")
    # Detect the case reported as “The HTTP check and consumer receipt describe different artifacts”.
    if check.get("artifact") != receipt:
        # Stop this operation and report The HTTP check and consumer receipt describe different artifacts.
        raise ValueError("The HTTP check and consumer receipt describe different artifacts")
    # For expected_ready, assemble fields data_version, index_build_id, count.
    expected_ready = {"data_version": receipt["data_version"], "index_build_id": EXPECTED_BUILD, "count": 21127}
    # Detect the case reported as “The HTTP check did not use the intended restored index”.
    if any(check.get("readiness", {}).get(key) != value for key, value in expected_ready.items()):
        # Stop this operation and report The HTTP check did not use the intended restored index.
        raise ValueError("The HTTP check did not use the intended restored index")
    # Process each name from CODE_PATHS.
    for name in CODE_PATHS:
        # Detect the case reported as “Source changed after HTTP verification:”.
        if check.get("implementation_sha256", {}).get(name) != digest(repo / name):
            # Stop this operation and report Source changed after HTTP verification:.
            raise ValueError(f"Source changed after HTTP verification: {name}")
    # Detect the case reported as “The saved check does not identify the currently selected Docker image”.
    if not state.get("image_id") or state.get("last_check_image_id") != state["image_id"]:
        # Stop this operation and report The saved check does not identify the currently selected Docker image.
        raise ValueError("The saved check does not identify the currently selected Docker image")
    # For response, read structured evidence from check_dir / 'response.json'.
    response = read_json(check_dir / "response.json")
    # Detect the case reported as “The saved HTTP response is not a successful RAG result”.
    if response.get("http_status") != 200 or response.get("body", {}).get("error"):
        # Stop this operation and report The saved HTTP response is not a successful RAG result.
        raise ValueError("The saved HTTP response is not a successful RAG result")
    # Process each name from ('retrieved_rules', 'retrieved_permits', 'report').
    for name in ("retrieved_rules", "retrieved_permits", "report"):
        # Detect the case reported as “The saved HTTP response is missing”.
        if not isinstance(response.get("body", {}).get(name), str) or not response["body"][name].strip():
            # Stop this operation and report The saved HTTP response is missing.
            raise ValueError(f"The saved HTTP response is missing {name}")
    # For files, assemble fields restore-receipt.json, index-verification.json.
    files = {
        # Supply restore-receipt.json in the structured record that encloses this entry.
        "restore-receipt.json": receipt_path,
        # Supply index-verification.json in the structured record that encloses this entry.
        "index-verification.json": verification_path,
        # Supply **{name: check_dir / name for name in ( when constructing files.
        **{
            name: check_dir / name
            for name in (
                # Supply "serving-check.json", "readiness.json", "request.json", "response.json" when constructing files.  # noqa: E501
                "serving-check.json",
                "readiness.json",
                "request.json",
                "response.json",
                # Finish constructing files.
            )
        },
        # Finish constructing files.
    }
    # Process each (name, path) from files.items().
    for name, path in files.items():
        # Detect the case reported as “Evidence must be a small existing JSON file:”.
        if not path.is_file() or path.stat().st_size > 2_000_000:
            # Stop this operation and report Evidence must be a small existing JSON file:.
            raise ValueError(f"Evidence must be a small existing JSON file: {name}")
    # Return the result of (receipt, verification, check, files).
    return receipt, verification, check, files


# Create a new evidence folder; never relabel historical old-bucket evidence.
def collect(repo):  # Create a new evidence folder; never relabel historical old-bucket evidence.
    # For repo, normalize this path against the filesystem.
    repo = repo.expanduser().resolve()
    # For state, read structured evidence from repo / 'var/rag-handoff/session.json'.
    state = read_json(repo / "var/rag-handoff/session.json")
    # For (receipt, verification, check, files), call validate with repo.
    receipt, verification, check, files = validate(repo, state)
    # For stamp, format the timestamp consistently for identifying the evidence directory.
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    # For destination, resolve the relative path repo / 'docs/evidence/milestone3/rag-handoff' / f'nick-{stamp}'.
    destination = repo / "docs/evidence/milestone3/rag-handoff" / f"nick-{stamp}"
    # Create the destination directory destination.
    destination.mkdir(parents=True, exist_ok=False)
    # Process each (name, path) from files.items().
    for name, path in files.items():
        # Copy the selected evidence file while preserving filesystem metadata.
        shutil.copy2(path, destination / name)
    # For publication_dir, read the 'last_publish_dir' setting with the supplied fallback when present.
    publication_dir = state.get("last_publish_dir")
    # Select this path when publication_dir.
    if publication_dir:
        # For publication_dir, call runtime_path with repo.
        publication_dir = runtime_path(repo, publication_dir)
        # For upload_receipt, read structured evidence from publication_dir / 'upload-receipt.json'.
        upload_receipt = read_json(publication_dir / "upload-receipt.json")
        # Detect the case reported as “Producer and consumer manifest identities differ; keep records for inspection”.
        if upload_receipt.get("manifest") != receipt["manifest"]:
            # Stop this operation and report Producer and consumer manifest identities differ; keep records for inspection.  # noqa: E501
            raise ValueError("Producer and consumer manifest identities differ; keep records for inspection")
        # Process each name from ('publication.json', 'upload-receipt.json', 'remote-verification.json').
        for name in ("publication.json", "upload-receipt.json", "remote-verification.json"):
            # For source, resolve the relative path publication_dir / name.
            source = publication_dir / name
            # Detect the case reported as “A producer evidence record is unexpectedly large”.
            if source.stat().st_size > 2_000_000:
                # Stop this operation and report A producer evidence record is unexpectedly large.
                raise ValueError("A producer evidence record is unexpectedly large")
            # Copy the selected evidence file while preserving filesystem metadata.
            shutil.copy2(source, destination / name)
    # For commit, call subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip to complete this step.  # noqa: E501
    commit = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    # For handoff, assemble fields format_version, status, created_utc, project, integration_target, data_version, index_build_id,.  # noqa: E501
    handoff = {
        # Version the handoff record format so consumers can interpret its fields.
        "format_version": 1,
        # Describe the scope of the successful local verification.
        "status": "NEW_BUCKET_LOCAL_RAG_HTTP_VERIFIED",
        # Record when this export was collected, in UTC.
        "created_utc": datetime.now(timezone.utc).isoformat(),
        # Record the cloud project against which the artifact was tested.
        "project": "apcomp-215-508000",
        # Identify the branch intended to consume this integration.
        "integration_target": "milestone3-stage3-v3",
        # Use the input dataset version from the verified restore receipt.
        "data_version": receipt["data_version"],
        # Keep the precise index-build ID alongside the source data version.
        "index_build_id": receipt["index_build_id"],
        # Include the restored manifest’s storage URI and generation.
        "manifest": receipt["manifest"],
        # Include the restored snapshot’s identity and checksum.
        "snapshot": receipt["snapshot"],
        # Include measured database cardinalities from the verification output.
        "counts": verification["counts"],
        # Record the selected embedding model, vector dimension and Chroma version.
        "embedding": {"model": "all-MiniLM-L6-v2", "dimension": 384, "chroma_version": "1.5.9"},
        # Describe exactly how the verified service was reached.
        "api": {
            # Record which local serving method produced the receipt.
            "tested_serving_mode": state.get("serving_mode", "standalone"),
            # Give callers the port inside the RAG container.
            "internal_port": 8001,
            # List the method and path for local readiness checks.
            "health_method": "GET",
            "health_path": "/health",
            # List the method and path for report generation.
            "query_method": "POST",
            "query_path": "/query",
            # Explain that this test endpoint includes both retrieval and generation.
            "query_performs": "Chroma retrieval and Gemini report generation",
            # Give other containers the DNS alias used by the standalone handoff.
            "standalone_docker_alias": "rag_handoff",
            # Identify the service name used by Compose callers.
            "root_compose_service_alias": "rag_service",
            # Record the URL this specific test actually contacted.
            "tested_local_base_url": check["base_url"],
            # Leave the cloud endpoint empty because this run verified local serving.
            "deployed_https_url": None,
            # Finish recording how clients reached the service.
        },
        # Record which checks this particular handoff actually establishes.
        "validation": {
            # Record that restoration and a real database query were exercised.
            "new_bucket_restore": True,
            "actual_database_query": True,
            # Record that the HTTP exchange included Gemini generation.
            "direct_rag_http_and_gemini": True,
            # Keep full orchestrator integration outside this component-level result.
            "full_orchestrator_analyze": "not_established_by_this_check",
            # Leave managed deployment validation to its own run.
            "cloud_run_deployment": "not_established_by_this_check",
            # Reserve retrieval quality claims for a separate benchmark.
            "retrieval_quality_benchmark": "not_established_by_this_check",
            # Finish constructing handoff.
        },
        # Supply code in the structured record that encloses this entry.
        "code": {
            # Supply checkout commit in the structured record that encloses this entry.
            "checkout_commit": commit,
            # Supply tested checkout commit in the structured record that encloses this entry.
            "tested_checkout_commit": check["checkout_commit"],
            # Supply tested working tree changed in the structured record that encloses this entry.
            "tested_working_tree_changed": check["working_tree_changed"],
            # Supply implementation sha256 in the structured record that encloses this entry.
            "implementation_sha256": check["implementation_sha256"],
            # Supply local docker image id in the structured record that encloses this entry.
            "local_docker_image_id": state["image_id"],
            # Supply image source sha256 in the structured record that encloses this entry.
            "image_source_sha256": state["image_code_sha256"],
            # Supply image source hashes in the structured record that encloses this entry.
            "image_source_hashes": state["image_source_hashes"],
            # Supply published container image in the structured record that encloses this entry.
            "published_container_image": None,
            # Finish constructing handoff.
        },
        # Finish constructing handoff.
    }
    # Write the assembled text to (destination / 'handoff.json').
    (destination / "handoff.json").write_text(json.dumps(handoff, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    # The following notes describe the literal in order and preserve the exact text passed to its reader.
    # Literal line 1. Open the Markdown summary generated for the integration handoff.
    # Literal line 3. Summarize the operations that succeeded in the local verified run.
    # Literal line 5. Insert the data and index build identifiers from the receipt.
    # Literal line 6. Report the two component counts and their total.
    # Literal line 7. Insert the exact GCS manifest URI.
    # Literal line 8. Identify the immutable manifest generation from the receipt.
    # Literal line 9. Record the digest for reproducing the selected archive.
    # Literal line 11. Describe how the embedding bytes were carried over.
    # Literal line 12. Distinguish destination-specific object generations from the verified snapshot content.
    # Literal line 14. Give the API methods, paths and container port.
    # Literal line 15. Explain which work the query endpoint performs.
    # Literal line 16. Explain how network visibility differs for embedded Chroma and the local host URL.
    # Literal line 18. Describe the model inputs that this component test actually exercised.
    # Literal line 19. Identify the deployment and quality claims that require their own checks.
    # Literal line 20. Point the integrating developer to the connection instructions.
    # Literal line 22. Identify the record containing the tested source hashes and image identity.
    # Literal line 23. Explain when the separate evidence commit can be recorded.
    # Literal line 24. List the limited artifacts intended for version control.
    # Literal line 25. Explain where the much larger local runtime assets remain.
    # Literal line 26. Close the Markdown output before writing it to disk.
    readme = f"""# New-bucket RAG handoff for Nick

Status: **new-bucket restore, database query, direct HTTP query and Gemini passed locally**.

Data version: `{receipt['data_version']}`. Build: `{EXPECTED_BUILD}`.
Counts: 1,127 rule chunks + 20,000 permit records = 21,127.
Manifest: `{receipt['manifest']['uri']}`.
Manifest generation: `{receipt['manifest']['generation']}`.
Snapshot SHA-256: `{EXPECTED_SHA}`.

The existing embeddings were reused. The archive is byte-identical; destination
object generations and the external publication manifest are specific to the new bucket.

The application API is GET `/health` and POST `/query` on internal port **8001**.
POST `/query` includes both retrieval and Gemini synthesis. Embedded Chroma has
no separate network port. A local host URL is not reachable from Nick's computer.

This check used no real CatBoost prediction. It establishes the RAG boundary,
not complete `/analyze` integration, deployed Cloud Run access, or answer accuracy.
See `docs/M3_RAG_NICK_HANDOFF.md` for startup, networking, and Nick's next check.

`handoff.json` records the tested source hashes and local image identity. Report
the eventual evidence commit separately; it does not exist at collection time.
Only selected JSON evidence is committed. Runtime databases, archives, credentials,
model caches, and logs remain under ignored runtime directories.
"""
    # Write the assembled text to (destination / 'README.md').
    (destination / "README.md").write_text(readme, encoding="utf-8")
    # Display the current command’s result.
    print(
        json.dumps(
            {
                "status": "HANDOFF_EVIDENCE_READY",
                "directory": str(destination),
                "manifest": receipt["manifest"],
                "api_port": 8001,
            },
            indent=2,
        )
    )
    # Return the result of destination.
    return destination


# Expose evidence collection as an explicit operation after real validation.
def main():  # Expose evidence collection as an explicit operation after real validation.
    # For parser, call argparse.ArgumentParser to complete this step.
    parser = argparse.ArgumentParser(description=__doc__)
    # Accept --repo for this command.
    parser.add_argument("--repo", type=Path, required=True)
    # For args, read the command-line choices.
    args = parser.parse_args()
    # Attempt the following operation within its explicit error-handling scope.
    try:
        # Call collect with args.repo.
        collect(args.repo)
    # Handle (ValueError, KeyError, FileNotFoundError) as error while preserving the documented failure path.
    except (ValueError, KeyError, FileNotFoundError) as error:
        # Stop this operation and report STOP:.
        raise SystemExit(f"STOP: {error}") from error


# Run the command only when this file is invoked as a script.
if __name__ == "__main__":
    # Call main to complete this step.
    main()
