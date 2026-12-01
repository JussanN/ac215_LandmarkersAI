"""Restore a published RAG snapshot using its GCS manifest and runtime ADC."""  # Consumers need no original build directory or upload receipt.  # noqa: E501

import argparse  # Accept the artifact identity and a new local destination.
import json  # Read the published and archived index manifests.
import os  # Read the configured GCP project.
from pathlib import Path, PurePosixPath  # Handle local paths and inspect portable archive member names.
import re  # Validate the expected SHA-256 representation.
import tarfile  # Extract the checksum-verified Chroma archive.
import tempfile  # Remove incomplete downloads and staging files automatically.
from src.rag_cloud import gcs_location, write_json  # Reuse the existing URI parser and JSON writer.
from src.rag_index import file_hashes  # Reuse the existing streaming checksum calculation.


# Validate sizes and object generations from the manifest.
def positive_integer(value, label):  # Validate sizes and object generations from the manifest.
    # Detect the case reported as “must be a positive integer”.
    if type(value) is not int or value <= 0:  # Reject missing, negative, boolean, and noninteger values.
        raise ValueError(f"{label} must be a positive integer")  # Explain the malformed artifact metadata.
    return value  # Return the validated integer without coercing a different type.


# Restore one artifact without modifying an existing index.
def restore_snapshot(
    manifest_uri, output_dir, manifest_generation=None, project=None, client=None
):  # Restore one artifact without modifying an existing index.
    output = (
        Path(output_dir).expanduser().absolute()
    )  # Preserve the requested destination instead of following a final symlink.
    # Detect the case reported as “Restore destination already exists:”.
    if output.exists() or output.is_symlink():  # Require a fresh destination, including when a symlink is dangling.
        raise FileExistsError(f"Restore destination already exists: {output}")  # Preserve all existing local artifacts.
    bucket_name, object_name = gcs_location(manifest_uri)  # Require an explicit GCS manifest object path.
    # Select this path when client is None.
    if client is None:  # Allow tests to supply a fake storage boundary without credentials or cloud calls.
        from google.cloud import storage  # Import the GCS SDK only for a real restoration.

        client = storage.Client(
            project=project or os.getenv("RAG_GCP_PROJECT", "apcomp-215-508000")
        )  # Use user ADC locally or the workload's attached identity in GCP.
    # Select this path when manifest_generation is None.
    if manifest_generation is None:  # Resolve the current generation once when the caller did not pin it explicitly.
        latest = client.bucket(bucket_name).blob(object_name)  # Select the manifest metadata.
        latest.reload()  # Read the current object's generation.
        manifest_generation = int(latest.generation)  # Retain the exact revision for the following download.
    positive_integer(manifest_generation, "Manifest generation")  # Require a usable generation before downloading.
    manifest_blob = client.bucket(bucket_name).blob(
        object_name, generation=manifest_generation
    )  # Pin the manifest read to one revision.
    publication = json.loads(manifest_blob.download_as_bytes())  # Read the actual shared publication record.
    # Detect the case reported as “Expected a published format_version=1 RAG manifest”.
    if (
        not isinstance(publication, dict)
        or publication.get("format_version") != 1
        or publication.get("status") != "published"
    ):  # Accept the existing completed-publication format.
        raise ValueError(
            "Expected a published format_version=1 RAG manifest"
        )  # Reject an incomplete or unsupported handoff.
    index = publication["index"]  # Read the producer metadata embedded in the published manifest.
    # Detect the case reported as “Publication and index manifests disagree”.
    if (
        index.get("format_version") != 1
        or index.get("status") != "complete"
        or index.get("data_version") != publication.get("data_version")
        or index.get("index_build_id") != publication.get("index_build_id")
    ):  # Require one consistent completed build identity.
        raise ValueError(
            "Publication and index manifests disagree"
        )  # Avoid restoring an artifact under misleading labels.
    snapshot = publication["snapshot"]  # Read the archive identity and integrity information.
    generation = positive_integer(
        snapshot["generation"], "Snapshot generation"
    )  # Require the exact stored archive revision.
    size = positive_integer(snapshot["bytes"], "Snapshot byte size")  # Require the recorded archive size.
    # Detect the case reported as “Snapshot SHA-256 must contain 64 lowercase hexadecimal characters”.
    if not re.fullmatch(r"[0-9a-f]{64}", snapshot.get("sha256", "")):  # Require a complete SHA-256 checksum.
        raise ValueError(
            "Snapshot SHA-256 must contain 64 lowercase hexadecimal characters"
        )  # Reject unusable integrity metadata.
    snapshot_bucket, snapshot_name = gcs_location(snapshot["uri"])  # Select the exact archive named by the publication.
    output.parent.mkdir(parents=True, exist_ok=True)  # Prepare only the parent of the new consumer destination.
    # Scope resource cleanup to tempfile.TemporaryDirectory(prefix='.rag-restore-', dir=output.parent).
    with tempfile.TemporaryDirectory(
        prefix=".rag-restore-", dir=output.parent
    ) as temporary:  # Keep incomplete work out of the selected serving directory.
        staging = Path(temporary)  # Use one temporary location for download and extraction.
        archive = staging / "chroma.tar.gz"  # Reserve the download path.
        blob = client.bucket(snapshot_bucket).blob(
            snapshot_name, generation=generation
        )  # Pin the archive read to the manifest's recorded generation.
        blob.download_to_filename(str(archive), checksum="auto")  # Download with the SDK's transfer-integrity check.
        # Detect the case reported as “Downloaded snapshot does not match its byte size and SHA-256”.
        if (
            archive.stat().st_size != size or file_hashes(archive)["sha256"] != snapshot["sha256"]
        ):  # Check the actual downloaded bytes before extraction.
            raise ValueError(
                "Downloaded snapshot does not match its byte size and SHA-256"
            )  # Leave the requested destination unused after a failed download.
        unpacked = staging / "unpacked"  # Keep the database separate from the downloaded archive.
        # Scope resource cleanup to tarfile.open(archive, 'r:gz').
        with tarfile.open(archive, "r:gz") as stream:  # Open only the verified snapshot bytes.
            # Process each member from stream.getmembers().
            for (
                member
            ) in stream.getmembers():  # Allow only the ordinary files and directories produced by this indexer.
                name = PurePosixPath(member.name)  # Inspect the archive path independently of the local platform.
                # Detect the case reported as “Unexpected snapshot member:”.
                if (
                    name.is_absolute()
                    or ".." in name.parts
                    or not name.parts
                    or name.parts[0] != "index"
                    or not (member.isfile() or member.isdir())
                ):  # Reject traversal, links, devices, and unrelated paths.
                    raise ValueError(
                        f"Unexpected snapshot member: {member.name}"
                    )  # Stop before extracting an unsafe or unrelated member.
            stream.extractall(unpacked, filter="data")  # Apply Python's extraction safety checks as well.
        restored_index = unpacked / "index"  # Locate the database and its archived producer manifest.
        actual_index = json.loads(
            (restored_index / "manifest.json").read_text(encoding="utf-8")
        )  # Read the manifest protected by the archive checksum.
        # Detect the case reported as “Archived index manifest differs from the publication manifest”.
        if actual_index != index:  # Compare with the metadata received from the publication manifest.
            raise ValueError(
                "Archived index manifest differs from the publication manifest"
            )  # Reject inconsistent artifact provenance.
        database = restored_index / "chroma" / "chroma.sqlite3"  # Require the main persisted Chroma database file.
        # Detect the case reported as “Restored snapshot has no nonempty Chroma SQLite file”.
        if (
            not database.is_file() or database.stat().st_size == 0
        ):  # Reject a missing or empty database before selecting it for a service.
            raise ValueError(
                "Restored snapshot has no nonempty Chroma SQLite file"
            )  # Report an unusable archive layout.
        record = {
            "status": "RESTORED",
            "data_version": index["data_version"],
            "index_build_id": index["index_build_id"],
            "manifest": {"uri": manifest_uri, "generation": manifest_generation},
            "snapshot": snapshot,
            "index_dir": str(output / "index"),
            "chroma_dir": str(output / "index" / "chroma"),
            "expected_counts": index["counts"],
        }  # Distinguish metadata counts from a later actual database/query check.
        write_json(unpacked / "restore-receipt.json", record)  # Prepare a consumer receipt outside the unchanged index.
        output.mkdir()  # Claim a new destination exclusively; fail if another process created it meanwhile.
        restored_index.rename(output / "index")  # Retain the verified index under the new consumer directory.
        (unpacked / "restore-receipt.json").rename(
            output / "restore-receipt.json"
        )  # Retain the exact artifact identities alongside it.
    return record  # Report byte/structure restoration without claiming a generated answer or query result.


# Expose a small independent consumer CLI.
def main():  # Expose a small independent consumer CLI.
    parser = argparse.ArgumentParser(description=__doc__)  # Describe the restoration command.
    parser.add_argument("--manifest-uri", required=True)  # Require the team's published GCS manifest.
    parser.add_argument("--manifest-generation", type=int)  # Allow the exact known manifest revision to be pinned.
    parser.add_argument("--output-dir", type=Path, required=True)  # Require a new local consumer destination.
    parser.add_argument(
        "--project", default=os.getenv("RAG_GCP_PROJECT", "apcomp-215-508000")
    )  # Use the selected team project by default.
    args = parser.parse_args()  # Read the explicit restoration parameters.
    result = restore_snapshot(
        args.manifest_uri, args.output_dir, args.manifest_generation, args.project
    )  # Restore using runtime credentials.
    print(
        json.dumps(result, indent=2, sort_keys=True)
    )  # Print success only after the verified files and receipt are retained.


# Run the command only when this file is invoked as a script.
if __name__ == "__main__":  # Allow use through python -m src.rag_restore.
    main()  # Run the consumer command.
