"""Restore the selected M3 snapshot, then run Chroma as a separate HTTP server."""

import argparse  # Give local preparation and actual serving separate commands.
from importlib.metadata import version  # Check the installed package without opening a database.
import json  # Read the producer manifest and the consumer restore receipt.
import os  # Honor the cloud platform's listening port and replace this process.
from pathlib import Path  # Keep the server's working database in a dedicated directory.
import shutil  # Locate the locked environment's Chroma executable.
import sys  # Find the executable belonging to the current Python environment.

CHROMA_VERSION = "1.5.9"  # Match the implementation that produced this persisted index.
COLLECTION = "nyc_landmarks"  # Open the collection recorded by the original builder.
DATA_VERSION = "data-2026-10-26_v3"  # Preserve the input release used for the completed build.
BUILD_ID = "rag-20261101-174719-62c46847"  # Identify the existing index instead of creating another one.
EMBEDDING_MODEL = "all-MiniLM-L6-v2"  # Query with the same model used to embed the documents.
EMBEDDING_DIMENSION = 384  # Reject vectors from a different embedding space.
EXPECTED_COUNTS = {"rule": 1127, "permit": 20000, "total": 21127}  # Preserve the verified collection contents.
SNAPSHOT_SHA256 = "592d0a60a01fd2cf4ea64f6f0a03eff88bb3dfa038970c44cf78238debbdda56"  # Pin the known archive bytes.
# Select the team's new bucket publication.
MANIFEST_URI = "gs://landmarkersai/rag-indexes/data-2026-10-26_v3/rag-20261101-174719-62c46847/manifest.json"
MANIFEST_GENERATION = 1794127841762576  # Pin the published manifest revision.
SNAPSHOT_GENERATION = 1794127841479918  # Pin the archive revision referenced by that publication.
SNAPSHOT_BYTES = 60428230  # Check the expected downloaded archive size.


def read_object(path):  # Require ordinary JSON objects for both provenance records.
    if path.is_symlink() or not path.is_file():  # Avoid selecting an unrelated record through a symlink.
        raise ValueError(f"Required ordinary file is missing: {path}")  # Preserve the directory for inspection.
    value = json.loads(path.read_text(encoding="utf-8"))  # Decode the existing small metadata record.
    if not isinstance(value, dict):  # Do not accept a list or scalar in place of an artifact identity.
        raise ValueError(f"Expected a JSON object: {path}")  # Explain the invalid metadata boundary.
    return value  # Return only a decoded object.


def validate_prepared(restore_dir, manifest_uri=MANIFEST_URI, manifest_generation=MANIFEST_GENERATION):
    """Check provenance and layout without opening Chroma or claiming a successful HTTP query."""
    root = Path(restore_dir).expanduser().absolute()  # Keep paths stable across the subsequent process replacement.
    for directory in (root, root / "index", root / "index" / "chroma"):  # Inspect each directory owned by this server.
        if directory.is_symlink() or not directory.is_dir():  # Require an actual restored directory tree.
            raise ValueError(
                f"Missing or linked server directory: {directory}"
            )  # Stop instead of initializing an empty database.
    receipt = read_object(
        root / "restore-receipt.json"
    )  # Read the record from the existing checksum-verifying restore command.
    manifest = read_object(root / "index" / "manifest.json")  # Read the producer record beside the restored database.
    expected_receipt = {
        "status": "RESTORED",
        "data_version": DATA_VERSION,
        "index_build_id": BUILD_ID,
        "manifest": {"uri": manifest_uri, "generation": manifest_generation},
        "expected_counts": EXPECTED_COUNTS,
    }  # Define the required consumer identity.
    for key, expected in expected_receipt.items():  # Compare each independently meaningful provenance field.
        if receipt.get(key) != expected:  # Reject an older bucket selection or a different build.
            raise ValueError(
                f"Restore receipt mismatch: {key}"
            )  # Do not silently replace an existing server directory.
    snapshot = receipt.get("snapshot", {})  # Inspect the immutable archive identity retained by the restore command.
    expected_snapshot = {
        "sha256": SNAPSHOT_SHA256,
        "generation": SNAPSHOT_GENERATION,
        "bytes": SNAPSHOT_BYTES,
        "uri": manifest_uri.rsplit("/", 1)[0] + "/chroma.tar.gz",
    }  # Require the published archive, not just its filename.
    if not isinstance(snapshot, dict) or any(
        snapshot.get(key) != value for key, value in expected_snapshot.items()
    ):  # Compare the pinned bytes and storage revision.
        raise ValueError("Restore receipt identifies another snapshot")  # Reject a mismatched handoff before serving.
    expected_manifest = {
        "format_version": 1,
        "status": "complete",
        "data_version": DATA_VERSION,
        "index_build_id": BUILD_ID,
        "collection": COLLECTION,
        "chroma_version": CHROMA_VERSION,
        "counts": EXPECTED_COUNTS,
    }  # Keep the data and database format selection explicit.
    if any(
        manifest.get(key) != value for key, value in expected_manifest.items()
    ):  # Check every required producer identity field.
        raise ValueError(
            "Producer index manifest does not match the selected M3 artifact"
        )  # Stop on an incompatible or incomplete build.
    embedding = manifest.get("embedding", {})  # Inspect the embedding space used by this index.
    if (
        not isinstance(embedding, dict)
        or embedding.get("model") != EMBEDDING_MODEL
        or embedding.get("dimension") != EMBEDDING_DIMENSION
    ):  # Prevent an incompatible query embedding configuration.
        raise ValueError(
            "Producer embedding model or dimension does not match the selected index"
        )  # Require a deliberate separately versioned rebuild to change embeddings.
    database = root / "index" / "chroma" / "chroma.sqlite3"  # Locate the main database in the archived layout.
    if (
        database.is_symlink() or not database.is_file() or database.stat().st_size == 0
    ):  # Avoid Chroma creating an empty replacement.
        raise ValueError(
            "Prepared server directory has no nonempty Chroma database"
        )  # Preserve the failure for inspection.
    return {
        "status": "CHROMA_INPUT_PREPARED",
        "data_version": DATA_VERSION,
        "index_build_id": BUILD_ID,
        "manifest": receipt["manifest"],
        "snapshot": snapshot,
        "expected_counts": EXPECTED_COUNTS,
        "chroma_dir": str(database.parent),
    }  # Report preparation only; the HTTP check measures actual contents later.


def prepare(
    restore_dir,
    manifest_uri=MANIFEST_URI,
    manifest_generation=MANIFEST_GENERATION,
    project="apcomp-215-508000",
    require_prepared=False,
):
    """Restore once into a new directory; reuse matching completed preparation on restarts."""
    root = Path(restore_dir).expanduser().absolute()  # Resolve the server's dedicated consumer location.
    if root.is_symlink():  # Refuse a dangling link as well as a link to an existing directory.
        raise ValueError(
            "The dedicated restore directory must not be a symlink"
        )  # Keep the server's data ownership explicit.
    if not root.exists():  # Download only when this particular consumer has never been prepared.
        if require_prepared:  # Local serving can use a prepared volume without receiving cloud credentials.
            raise ValueError(
                "Prepare the selected snapshot before starting this server"
            )  # Keep cloud reads in the explicit local preparation step.
        from src.rag_restore import (
            restore_snapshot,
        )  # Reuse the existing pinned download, checksum, and safe extraction implementation.

        restore_snapshot(
            manifest_uri, root, manifest_generation, project
        )  # Create the new consumer directory only after a successful restore.
    return validate_prepared(
        root, manifest_uri, manifest_generation
    )  # Never treat a partial or unrelated directory as reusable.


def server_command(chroma_dir, port):  # Keep the real server invocation explicit and testable.
    if type(port) is not int or not 1 <= port <= 65535:  # Validate the listening port before launching anything.
        raise ValueError("Chroma port must be an integer from 1 to 65535")  # Report an invalid deployment setting.
    if version("chromadb") != CHROMA_VERSION:  # Protect persisted-format compatibility with the builder.
        raise RuntimeError(
            f"Install the locked Chroma version {CHROMA_VERSION}"
        )  # Avoid opening this index with an untested release.
    executable = Path(sys.executable).with_name("chroma")  # Prefer the CLI installed beside the current interpreter.
    cli = (
        str(executable) if executable.is_file() else shutil.which("chroma")
    )  # Fall back to the configured executable search path.
    if not cli:  # Fail explicitly if the runtime contains the Python package but no executable.
        raise RuntimeError(
            "The locked environment has no chroma executable"
        )  # Make the missing runtime packaging visible.
    return [
        cli,
        "run",
        "--path",
        str(chroma_dir),
        "--host",
        "0.0.0.0",
        "--port",
        str(port),
    ]  # Use the CLI verified against Chroma 1.5.9.


def main():  # Provide one entry point for local preparation and local/cloud serving.
    parser = argparse.ArgumentParser(description=__doc__)  # Explain the purpose in --help.
    parser.add_argument(
        "--restore-dir", type=Path, required=True
    )  # Require a directory dedicated to this Chroma server.
    parser.add_argument(
        "--manifest-uri", default=os.getenv("CHROMA_MANIFEST_URI", MANIFEST_URI)
    )  # Allow an explicit matching publication URI.
    parser.add_argument(
        "--manifest-generation",
        type=int,
        default=int(os.getenv("CHROMA_MANIFEST_GENERATION", str(MANIFEST_GENERATION))),
    )  # Keep the storage revision pinned across restarts.
    parser.add_argument(
        "--project", default=os.getenv("RAG_GCP_PROJECT", "apcomp-215-508000")
    )  # Use workload ADC in cloud or the mounted ADC for preparation.
    parser.add_argument(
        "--port", type=int, default=int(os.getenv("PORT", "8000"))
    )  # Honor Cloud Run's PORT when deployed there.
    parser.add_argument("--prepare-only", action="store_true")  # Restore and exit without starting a listening service.
    parser.add_argument(
        "--require-prepared", action="store_true"
    )  # Start locally without allowing an implicit GCS download.
    args = parser.parse_args()  # Read the explicit operator settings.
    result = prepare(
        args.restore_dir, args.manifest_uri, args.manifest_generation, args.project, args.require_prepared
    )  # Obtain a complete matching consumer directory.
    print(
        json.dumps(result, sort_keys=True), flush=True
    )  # Emit artifact identity without printing credentials or tokens.
    if args.prepare_only:  # Preparation success is distinct from a server/readiness claim.
        return  # Finish the one-shot preparation container.
    command = server_command(result["chroma_dir"], args.port)  # Check the locked runtime before opening the database.
    print(
        json.dumps(
            {"status": "CHROMA_SERVER_STARTING", "port": args.port, "chroma_version": CHROMA_VERSION}, sort_keys=True
        ),
        flush=True,
    )  # Leave readiness to a real HTTP request.
    os.execvpe(
        command[0], command, os.environ.copy()
    )  # Give Chroma the container's PID and signals without a lingering Python database client.


if __name__ == "__main__":  # Keep this module safe to import in focused tests and helpers.
    main()  # Execute only the requested preparation or serving operation.
