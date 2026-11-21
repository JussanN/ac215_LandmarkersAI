"""Export measured new-bucket RAG evidence and a small API handoff for Nick."""

import argparse  # Accept the checkout containing the actual runtime records.
from datetime import datetime, timezone  # Identify the collection time in UTC.
import hashlib  # Compare tested source bytes with the checkout being handed off.
import json  # Read and write the existing machine-readable evidence.
from pathlib import Path  # Keep generated evidence beneath the selected repository.
import shutil  # Copy only the explicitly selected small JSON records.
import subprocess  # Record Git identity without reading credentials or environment values.
import rag_handoff  # Check all source files that determined the actual built image.

EXPECTED_SHA = "592d0a60a01fd2cf4ea64f6f0a03eff88bb3dfa038970c44cf78238debbdda56"
EXPECTED_BUILD = "rag-20261101-174719-62c46847"
EXPECTED_COUNTS = {"rule": 1127, "permit": 20000, "total": 21127}
CODE_PATHS = (
    "services/rag_service/src/app.py",
    "services/rag_service/src/vector_db.py",
    "services/rag_service/src/rag_restore.py",
    "scripts/check_rag_serving.py",
)


def read_json(path):  # Read a required evidence file; an absent record is a real blocker.
    return json.loads(Path(path).read_text(encoding="utf-8"))


def digest(path):  # Identify the actual source bytes rather than only a commit label.
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def runtime_path(repo, value):  # Limit evidence collection to this checkout's runtime folder.
    path = Path(value).resolve()
    if not path.is_relative_to((repo / "var/rag-handoff").resolve()):
        raise ValueError("An evidence path points outside this checkout's RAG handoff runtime")
    return path


def validate(repo, state):  # Require one consistent restored artifact and successful HTTP check.
    if state.get("project") != "apcomp-215-508000":
        raise ValueError("This final-configuration handoff requires the team's apcomp-215-508000 project")
    if rag_handoff.json_hash(rag_handoff.source_hashes(repo)) != state.get("image_code_sha256"):
        raise ValueError("Image source changed after build; rebuild and verify the selected service before collecting evidence")
    receipt_path = runtime_path(repo, state["restore_receipt"])
    verification_path = runtime_path(repo, state["verification_file"])
    check_dir = runtime_path(repo, state["last_check_dir"])
    receipt = read_json(receipt_path)
    verification = read_json(verification_path)
    check = read_json(check_dir / "serving-check.json")
    if receipt.get("status") != "RESTORED" or receipt.get("index_build_id") != EXPECTED_BUILD:
        raise ValueError("The selected consumer is not the known completed RAG build")
    if receipt.get("data_version") != "data-2026-10-26_v3" or receipt.get("expected_counts") != EXPECTED_COUNTS:
        raise ValueError("The restored data version or expected counts changed")
    for item in (receipt["manifest"], receipt["snapshot"]):
        if not item["uri"].startswith("gs://landmarkersai/rag-indexes/"):
            raise ValueError("This record still uses another bucket; restore the new-bucket artifact first")
        if type(item.get("generation")) is not int or item["generation"] <= 0:
            raise ValueError("The artifact record lacks an exact GCS generation")
    if receipt["snapshot"].get("sha256") != EXPECTED_SHA:
        raise ValueError("The restored snapshot is not byte-identical to the tested RAG snapshot")
    if verification.get("status") != "verified" or verification.get("counts") != EXPECTED_COUNTS:
        raise ValueError("The actual restored database counts/query check has not passed")
    if verification.get("data_version") != receipt["data_version"]:
        raise ValueError("The database verification refers to another data version")
    if check.get("status") != "RAG_SERVING_SMOKE_PASSED":
        raise ValueError("A real successful --generate check is required; readiness alone is insufficient")
    if check.get("artifact") != receipt:
        raise ValueError("The HTTP check and consumer receipt describe different artifacts")
    expected_ready = {"data_version": receipt["data_version"], "index_build_id": EXPECTED_BUILD, "count": 21127}
    if any(check.get("readiness", {}).get(key) != value for key, value in expected_ready.items()):
        raise ValueError("The HTTP check did not use the intended restored index")
    for name in CODE_PATHS:
        if check.get("implementation_sha256", {}).get(name) != digest(repo / name):
            raise ValueError(f"Source changed after HTTP verification: {name}")
    if not state.get("image_id") or state.get("last_check_image_id") != state["image_id"]:
        raise ValueError("The saved check does not identify the currently selected Docker image")
    response = read_json(check_dir / "response.json")
    if response.get("http_status") != 200 or response.get("body", {}).get("error"):
        raise ValueError("The saved HTTP response is not a successful RAG result")
    for name in ("retrieved_rules", "retrieved_permits", "report"):
        if not isinstance(response.get("body", {}).get(name), str) or not response["body"][name].strip():
            raise ValueError(f"The saved HTTP response is missing {name}")
    files = {
        "restore-receipt.json": receipt_path,
        "index-verification.json": verification_path,
        **{name: check_dir / name for name in (
            "serving-check.json", "readiness.json", "request.json", "response.json"
        )},
    }
    for name, path in files.items():
        if not path.is_file() or path.stat().st_size > 2_000_000:
            raise ValueError(f"Evidence must be a small existing JSON file: {name}")
    return receipt, verification, check, files


def collect(repo):  # Create a new evidence folder; never relabel historical old-bucket evidence.
    repo = repo.expanduser().resolve()
    state = read_json(repo / "var/rag-handoff/session.json")
    receipt, verification, check, files = validate(repo, state)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    destination = repo / "docs/evidence/milestone3/rag-handoff" / f"nick-{stamp}"
    destination.mkdir(parents=True, exist_ok=False)
    for name, path in files.items():
        shutil.copy2(path, destination / name)
    publication_dir = state.get("last_publish_dir")
    if publication_dir:
        publication_dir = runtime_path(repo, publication_dir)
        upload_receipt = read_json(publication_dir / "upload-receipt.json")
        if upload_receipt.get("manifest") != receipt["manifest"]:
            raise ValueError("Producer and consumer manifest identities differ; keep records for inspection")
        for name in ("publication.json", "upload-receipt.json", "remote-verification.json"):
            source = publication_dir / name
            if source.stat().st_size > 2_000_000:
                raise ValueError("A producer evidence record is unexpectedly large")
            shutil.copy2(source, destination / name)
    commit = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    handoff = {
        "format_version": 1,
        "status": "NEW_BUCKET_LOCAL_RAG_HTTP_VERIFIED",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "project": "apcomp-215-508000",
        "integration_target": "milestone3-stage3-v3",
        "data_version": receipt["data_version"],
        "index_build_id": receipt["index_build_id"],
        "manifest": receipt["manifest"],
        "snapshot": receipt["snapshot"],
        "counts": verification["counts"],
        "embedding": {"model": "all-MiniLM-L6-v2", "dimension": 384, "chroma_version": "1.5.9"},
        "api": {
            "tested_serving_mode": state.get("serving_mode", "standalone"),
            "internal_port": 8001,
            "health_method": "GET", "health_path": "/health",
            "query_method": "POST", "query_path": "/query",
            "query_performs": "Chroma retrieval and Gemini report generation",
            "standalone_docker_alias": "rag_handoff",
            "root_compose_service_alias": "rag_service",
            "tested_local_base_url": check["base_url"],
            "deployed_https_url": None,
        },
        "validation": {
            "new_bucket_restore": True, "actual_database_query": True,
            "direct_rag_http_and_gemini": True,
            "full_orchestrator_analyze": "not_established_by_this_check",
            "cloud_run_deployment": "not_established_by_this_check",
            "retrieval_quality_benchmark": "not_established_by_this_check",
        },
        "code": {
            "checkout_commit": commit,
            "tested_checkout_commit": check["checkout_commit"],
            "tested_working_tree_changed": check["working_tree_changed"],
            "implementation_sha256": check["implementation_sha256"],
            "local_docker_image_id": state["image_id"],
            "image_source_sha256": state["image_code_sha256"],
            "image_source_hashes": state["image_source_hashes"],
            "published_container_image": None,
        },
    }
    (destination / "handoff.json").write_text(json.dumps(handoff, indent=2, sort_keys=True) + "\n", encoding="utf-8")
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
    (destination / "README.md").write_text(readme, encoding="utf-8")
    print(json.dumps({"status": "HANDOFF_EVIDENCE_READY", "directory": str(destination), "manifest": receipt["manifest"], "api_port": 8001}, indent=2))
    return destination


def main():  # Expose evidence collection as an explicit operation after real validation.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    args = parser.parse_args()
    try:
        collect(args.repo)
    except (ValueError, KeyError, FileNotFoundError) as error:
        raise SystemExit(f"STOP: {error}") from error


if __name__ == "__main__":
    main()
