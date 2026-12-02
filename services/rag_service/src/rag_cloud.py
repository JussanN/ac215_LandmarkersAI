"""Retrieve a selected DVC release, reuse the local builder, and publish a snapshot."""  # Keep orchestration separate from the existing chunking and retrieval code.  # noqa: E501

import base64  # Compare GCS's base64 MD5 with the local archive's MD5 on an upload retry.
from datetime import datetime, timezone  # Give each build a readable UTC identifier.
import json  # Read release metadata and write the artifact manifests.
import os  # Read the small set of settings supplied by Docker Compose.
from pathlib import Path  # Handle input, output, and manifest paths.
import re  # Reject unsafe or ambiguous build/version names before using them as paths.
import shutil  # Copy only the selected DVC metadata into a disposable workspace.
import subprocess  # Wait for the DVC, writer, and verifier processes to finish.
import sys  # Reuse this environment's Python interpreter for every child process.
import tarfile  # Archive the finished database and restore it for verification.
import tempfile  # Remove temporary source downloads and restored verification copies automatically.
from urllib.parse import urlsplit  # Separate an explicitly configured GCS bucket from its object prefix.
import uuid  # Prevent two builds started in the same second from sharing an output directory.
from src.rag_index import CSV_NAME, PDF_NAME, file_hashes  # Reuse existing names and streaming checksum logic.


# Save one readable metadata file without changing its meaning.
def write_json(path, value):  # Save one readable metadata file without changing its meaning.
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )  # Sort keys so retrying an upload produces the same manifest bytes.


# Restrict labels that become local directories or GCS path segments.
def safe_name(value):  # Restrict labels that become local directories or GCS path segments.
    # Detect the case reported as “Expected a simple version/build name, received:”.
    if not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}", value
    ):  # Disallow slashes, traversal components, whitespace, and empty names.
        raise ValueError(
            f"Expected a simple version/build name, received: {value!r}"
        )  # Stop before constructing output paths from an invalid label.
    return value  # Preserve a valid label exactly as supplied.


# Parse the configured output prefix; this function makes no cloud request.
def gcs_location(uri):  # Parse the configured output prefix; this function makes no cloud request.
    parts = urlsplit(uri)  # Interpret the scheme, bucket, and object prefix independently.
    # Detect the case reported as “RAG_OUTPUT_URI must be a gs://bucket/nonempty-prefix destination”.
    if (
        parts.scheme != "gs" or not parts.netloc or not parts.path.strip("/") or parts.query or parts.fragment
    ):  # Require an explicit non-root GCS destination without query strings or generations.
        raise ValueError(
            "RAG_OUTPUT_URI must be a gs://bucket/nonempty-prefix destination"
        )  # Ask the caller to select a concrete artifact prefix.
    return parts.netloc, parts.path.strip("/")  # Return the bucket name and normalized object prefix.


# Retrieve exactly the two files described by metadata exported from the selected Git tag.
def download_inputs(
    source_dir, input_dir
):  # Retrieve exactly the two files described by metadata exported from the selected Git tag.
    source = json.loads(
        (source_dir / "source.json").read_text(encoding="utf-8")
    )  # Read metadata prepared by scripts/prepare_rag_sources.py.
    # Detect the case reported as “Prepare source metadata from the selected data tag before running the indexer”.
    if source.get("format_version") != 1 or not re.fullmatch(
        r"[0-9a-f]{40}", source.get("source_revision", "")
    ):  # Require the supported descriptor and a full Git revision.
        raise ValueError(
            "Prepare source metadata from the selected data tag before running the indexer"
        )  # Avoid silently labeling current files as an older release.
    safe_name(source["data_version"])  # Validate the selected tag before it is reused in an artifact path.
    # Detect the case reported as “The RAG release must contain exactly permits and rules”.
    if set(source.get("inputs", {})) != {
        "permits",
        "rules",
    }:  # Permit exactly the two reviewed inputs, with no additional DVC targets.
        raise ValueError(
            "The RAG release must contain exactly permits and rules"
        )  # Stop before copying or retrieving unexpected sources.
    config_path = (
        source_dir / "dvc-config"
    )  # Locate the public remote configuration exported from the same Git revision.
    # Detect the case reported as “Exported DVC configuration does not match source.json”.
    if (
        file_hashes(config_path)["sha256"] != source["dvc_config_sha256"]
    ):  # Detect an edited or mismatched remote configuration.
        raise ValueError(
            "Exported DVC configuration does not match source.json"
        )  # Stop before downloading from an unintended remote.
    # Process each (kind, filename) from (('permits', CSV_NAME), ('rules', PDF_NAME)).
    for kind, filename in (
        ("permits", CSV_NAME),
        ("rules", PDF_NAME),
    ):  # Limit this job to the prepared permits and LPC rules PDF.
        record = source["inputs"][kind]  # Get the selected pointer's identity and expected file checksum.
        # Detect the case reported as “Unexpected input or pointer filename in source.json”.
        if (
            record["file"] != filename or record["pointer_file"] != filename + ".dvc"
        ):  # Require the exact basenames understood by the existing chunker.
            raise ValueError(
                "Unexpected input or pointer filename in source.json"
            )  # Prevent an unrelated source from entering this RAG build.
        pointer = source_dir / record["pointer_file"]  # Locate the exact pointer bytes exported from Git.
        # Detect the case reported as “Exported”.
        if (
            file_hashes(pointer)["sha256"] != record["pointer_sha256"]
        ):  # Detect changes to pointer metadata after the source export.
            raise ValueError(
                f"Exported {kind} pointer was modified; prepare the selected release again"
            )  # Refuse to download bytes under a misleading version label.
    subprocess.run(
        [sys.executable, "-m", "dvc", "init", "--no-scm"], cwd=input_dir, check=True
    )  # Create a disposable DVC project that needs no Git history or GitHub credentials.
    shutil.copyfile(
        config_path, input_dir / ".dvc" / "config"
    )  # Reuse the selected release's public GCS remote configuration.
    (input_dir / ".dvc" / "config.local").write_text(
        "[core]\n    no_scm = true\n", encoding="utf-8"
    )  # Retain no-SCM mode after replacing the init-generated config with the exported remote config.
    # Process each record from source['inputs'].values().
    for record in source["inputs"].values():  # Install only the two selected pointer files in the disposable project.
        shutil.copyfile(
            source_dir / record["pointer_file"], input_dir / record["pointer_file"]
        )  # Keep the original pointer bytes while placing their outputs in this temporary directory.
    targets = [
        source["inputs"][kind]["pointer_file"] for kind in ("permits", "rules")
    ]  # Choose explicit DVC targets instead of pulling or refreshing every dataset.
    subprocess.run(
        [sys.executable, "-m", "dvc", "pull", *targets], cwd=input_dir, check=True
    )  # Download the content selected by those pointers using mounted user ADC.
    # Process each (kind, record) from source['inputs'].items().
    for kind, record in source[
        "inputs"
    ].items():  # Verify downloaded bytes before launching the expensive embedding work.
        path = input_dir / record["file"]  # Locate the file DVC materialized from the selected pointer.
        # Detect the case reported as “Downloaded”.
        if (
            path.stat().st_size != record["bytes"] or file_hashes(path)["md5"] != record["md5"]
        ):  # Require both the release's expected size and MD5.
            raise ValueError(
                f"Downloaded {kind} bytes do not match the selected DVC release"
            )  # Stop before building or uploading a mislabeled index.
    return source  # Return the verified provenance for the build manifest.


# Ask a fresh process to verify counts and one query for each record type.
def verify_index(index_dir):  # Ask a fresh process to verify counts and one query for each record type.
    command = [
        sys.executable,
        "-m",
        "src.rag_index",
        "verify",
        "--index-dir",
        str(index_dir),
        "--query",
        "window repairs",
    ]  # Reuse the existing verifier and a fixed smoke-test query.
    result = subprocess.run(
        command, check=True, capture_output=True, text=True
    )  # Wait for the verifier's Chroma client to exit before archiving or deleting its files.
    # Select this path when result.stderr.
    if result.stderr:  # Preserve useful runtime diagnostics without mixing them into the JSON parser.
        print(result.stderr, file=sys.stderr, end="")  # Show diagnostics such as model-cache messages on stderr.
    return json.loads(result.stdout)  # Return the counts and retrieved IDs used for the restore comparison.


# Archive a quiescent index and verify a fresh restoration before selecting it for serving.
def make_snapshot(run_dir):  # Archive a quiescent index and verify a fresh restoration before selecting it for serving.
    index_dir = run_dir / "index"  # Locate the completed index directory containing manifest.json and chroma/.
    before = verify_index(index_dir)  # Validate the original artifact in a child process that exits before archiving.
    archive = (
        run_dir / "chroma.tar.gz"
    )  # Keep the immutable snapshot alongside, rather than inside, its own manifest directory.
    # Scope resource cleanup to tarfile.open(archive, 'w:gz').
    with tarfile.open(
        archive, "w:gz"
    ) as stream:  # Create a compressed archive only after the database writer and verifier have exited.
        stream.add(
            index_dir, arcname="index"
        )  # Include the index and its manifest, excluding inputs, credentials, caches, and logs.
    # Scope resource cleanup to tempfile.TemporaryDirectory(prefix='rag-restore-').
    with tempfile.TemporaryDirectory(prefix="rag-restore-") as temporary:  # Restore into a fresh disposable location.
        restored = Path(temporary)  # Use Path operations for the restored artifact directory.
        # Scope resource cleanup to tarfile.open(archive, 'r:gz').
        with tarfile.open(archive, "r:gz") as stream:  # Open the snapshot just created by this job.
            stream.extractall(
                restored, filter="data"
            )  # Reject unsafe archive members while preserving the normal database files.
        after = verify_index(restored / "index")  # Reopen and query the restored artifact in another child process.
    # Detect the case reported as “The restored snapshot did not reproduce the original verification results”.
    if before != after:  # Compare measured counts, data version, query, and retrieved IDs.
        raise ValueError(
            "The restored snapshot did not reproduce the original verification results"
        )  # Retain the failed run for inspection without making it the serving index.
    record = {
        "file": archive.name,
        "bytes": archive.stat().st_size,
        **file_hashes(archive),
        "index_manifest_sha256": file_hashes(index_dir / "manifest.json")["sha256"],
        "verification": after,
    }  # Record snapshot checksums externally to avoid a self-referential archive hash.
    write_json(run_dir / "snapshot.json", record)  # Save the facts needed for an upload-only retry.
    return record  # Return the successful local verification result to the caller.


# Create one object and allow a retry only when the existing bytes match.
def upload_file(bucket, name, path, hashes):  # Create one object and allow a retry only when the existing bytes match.
    from google.api_core.exceptions import (
        PreconditionFailed,
    )  # Handle the specific create-only collision without hiding other upload errors.

    blob = bucket.blob(name)  # Select the object path inside the configured artifact prefix.
    blob.metadata = {
        "sha256": hashes["sha256"]
    }  # Make the strong local checksum visible in GCS metadata for reviewers.
    # Keep the operation inside this boundary so its failure takes the handler below.
    try:  # Attempt an upload that cannot overwrite an existing object.
        blob.upload_from_filename(
            str(path),
            if_generation_match=0,
            checksum="auto",
            content_type="application/json" if path.suffix == ".json" else "application/gzip",
        )  # Require no live object at this path and let the SDK validate transfer checksums.
    except PreconditionFailed:  # A previous attempt may already have uploaded this exact artifact.
        blob.reload()  # Inspect that existing object instead of replacing it.
        expected_md5 = base64.b64encode(bytes.fromhex(hashes["md5"])).decode(
            "ascii"
        )  # Convert the local MD5 to GCS's metadata representation.
        # Detect the case reported as “An object with different bytes already exists: gs://”.
        if (
            blob.size != path.stat().st_size or blob.md5_hash != expected_md5
        ):  # Accept only identical size and checksum on a retry.
            raise ValueError(
                f"An object with different bytes already exists: gs://{bucket.name}/{name}"
            )  # Preserve the existing object and stop the publication.
    # Select this path when blob.generation is None.
    if blob.generation is None:  # Ensure the upload result identifies an exact stored object generation.
        blob.reload()  # Fetch the metadata if the client did not populate it in the upload response.
    return {
        "uri": f"gs://{bucket.name}/{name}",
        "generation": int(blob.generation),
    }  # Return the stable object identity for the publication manifest.


# Upload a completed local artifact without rebuilding or embedding any data.
def publish(run_dir):  # Upload a completed local artifact without rebuilding or embedding any data.
    from google.cloud import storage  # Load the storage client only when the caller explicitly requests a cloud write.

    bucket_name, prefix = gcs_location(
        os.environ.get("RAG_OUTPUT_URI", "")
    )  # Require the caller's selected output prefix before requesting credentials.
    snapshot = json.loads(
        (run_dir / "snapshot.json").read_text(encoding="utf-8")
    )  # Require the successful archive/restore record from a completed build.
    index_path = (
        run_dir / "index" / "manifest.json"
    )  # Select the producer manifest whose exact bytes were included in the archive.
    # Detect the case reported as “The index manifest changed after snapshot verification”.
    if (
        file_hashes(index_path)["sha256"] != snapshot["index_manifest_sha256"]
    ):  # Require the external provenance to match the manifest archived during verification.
        raise ValueError(
            "The index manifest changed after snapshot verification"
        )  # Reject edited labels/settings before creating any cloud objects.
    index = json.loads(
        index_path.read_text(encoding="utf-8")
    )  # Read the data version and index settings stored with that build.
    archive = run_dir / "chroma.tar.gz"  # Upload the retained snapshot rather than the live serving directory.
    hashes = file_hashes(archive)  # Recheck the actual archive bytes before upload, including after a laptop restart.
    # Detect the case reported as “The retained archive no longer matches snapshot.json”.
    if archive.stat().st_size != snapshot["bytes"] or any(
        hashes[name] != snapshot[name] for name in hashes
    ):  # Detect an edited or incomplete local archive.
        raise ValueError(
            "The retained archive no longer matches snapshot.json"
        )  # Fail before creating any GCS objects.
    version, build_id = (
        safe_name(index["data_version"]),
        safe_name(run_dir.name),
    )  # Use the verified data label and unique build identifier for publication.
    # Detect the case reported as “Local snapshot metadata belongs to another index build”.
    if (
        index.get("index_build_id") != build_id or snapshot["verification"]["counts"] != index["counts"]
    ):  # Check that the retained files describe one completed build.
        raise ValueError(
            "Local snapshot metadata belongs to another index build"
        )  # Avoid publishing a mixed set of local artifacts.
    client = storage.Client(
        project=os.environ.get("RAG_GCP_PROJECT", "apcomp-215-508000")
    )  # Authenticate with mounted ADC and identify the shared project explicitly.
    bucket = client.bucket(bucket_name)  # Select the existing bucket without creating or changing infrastructure.
    destination = (
        f"{prefix}/{version}/{build_id}"  # Keep distinct builds from the same data release in separate prefixes.
    )
    saved = upload_file(
        bucket, f"{destination}/chroma.tar.gz", archive, hashes
    )  # Upload the large archive before announcing a completed publication.
    publication = {
        "format_version": 1,
        "status": "published",
        "data_version": version,
        "index_build_id": build_id,
        "index": index,
        "snapshot": {**saved, "bytes": snapshot["bytes"], **hashes},
        "verification": snapshot["verification"],
    }  # Connect input provenance, index configuration, exact cloud object, and local restore evidence.
    manifest_path = run_dir / "publication.json"  # Keep a local copy of the exact external manifest sent to GCS.
    write_json(manifest_path, publication)  # Produce stable manifest bytes for safe upload retries.
    manifest_saved = upload_file(
        bucket, f"{destination}/manifest.json", manifest_path, file_hashes(manifest_path)
    )  # Publish the completion manifest last; an orphan archive alone does not mark success.
    remote_manifest = bucket.blob(
        f"{destination}/manifest.json", generation=manifest_saved["generation"]
    )  # Address the exact published manifest generation for the read-back check.
    # Detect the case reported as “Published manifest did not match its read-back contents”.
    if (
        json.loads(remote_manifest.download_as_bytes()) != publication
    ):  # Verify the small remote completion record through authenticated read access.
        raise ValueError(
            "Published manifest did not match its read-back contents"
        )  # Report a failed handoff even if the initial writes succeeded.
    receipt = {
        "status": "PUBLISHED",
        "run_id": build_id,
        "snapshot": saved,
        "manifest": manifest_saved,
    }  # Keep the final handoff small and easy to copy into the team chat.
    write_json(
        run_dir / "upload-receipt.json", receipt
    )  # Retain exact URIs/generations for the team and deployment work.
    print(
        json.dumps(receipt, indent=2)
    )  # Print success only after both objects exist and the manifest can be read back.


# Locate a requested completed build or the currently selected local build.
def selected_run(work_dir, run_id=None):  # Locate a requested completed build or the currently selected local build.
    run_dir = (
        work_dir / "runs" / safe_name(run_id) if run_id else (work_dir / "current").resolve().parent
    )  # Let an upload-only retry select an explicit old run or the latest local success.
    run_dir = run_dir.resolve()  # Resolve an explicit run-directory symlink before checking containment.
    # Detect the case reported as “No completed run selected; run the indexer first or supply --run-id”.
    if (
        run_dir.parent != (work_dir / "runs").resolve() or not (run_dir / "snapshot.json").is_file()
    ):  # Require an actual completed run beneath this job's output root.
        raise ValueError(
            "No completed run selected; run the indexer first or supply --run-id"
        )  # Avoid uploading an arbitrary directory or a failed partial build.
    return run_dir  # Return the checked local run directory.


# Download the published snapshot once to prove that the shared artifact can be restored.
def verify_publication(
    run_dir,
):  # Download the published snapshot once to prove that the shared artifact can be restored.
    from google.cloud import storage  # Use the same ADC authentication as publication.

    receipt = json.loads(
        (run_dir / "upload-receipt.json").read_text(encoding="utf-8")
    )  # Require a successful publication with exact object generations.
    client = storage.Client(
        project=os.environ.get("RAG_GCP_PROJECT", "apcomp-215-508000")
    )  # Identify the shared project without inferring another project from local settings.
    bucket_name, name = gcs_location(
        receipt["manifest"]["uri"]
    )  # Parse the exact remote manifest object recorded by publication.
    blob = client.bucket(bucket_name).blob(
        name, generation=receipt["manifest"]["generation"]
    )  # Pin the read to the published manifest generation.
    publication = json.loads(blob.download_as_bytes())  # Read the actual shared completion record.
    expected = json.loads(
        (run_dir / "publication.json").read_text(encoding="utf-8")
    )  # Keep the local producer record as the expected handoff identity.
    # Detect the case reported as “Remote publication manifest differs from the local producer record”.
    if publication != expected:  # Require the remote manifest to describe the artifact this run published.
        raise ValueError(
            "Remote publication manifest differs from the local producer record"
        )  # Stop before downloading an unexpected artifact.
    snapshot = publication[
        "snapshot"
    ]  # Obtain the archive URI, generation, size, and hashes from the verified manifest.
    bucket_name, name = gcs_location(snapshot["uri"])  # Select the exact published archive object.
    # Scope resource cleanup to tempfile.TemporaryDirectory(prefix='rag-gcs-restore-').
    with tempfile.TemporaryDirectory(
        prefix="rag-gcs-restore-"
    ) as temporary:  # Keep the download and restored database out of the serving directory.
        restored = Path(temporary)  # Use a disposable location for this one-time handoff check.
        archive = restored / "chroma.tar.gz"  # Reserve a path for the actual GCS download.
        blob = client.bucket(bucket_name).blob(
            name, generation=snapshot["generation"]
        )  # Pin the archive read to its recorded generation.
        blob.download_to_filename(str(archive), checksum="auto")  # Download with the SDK's transfer-integrity check.
        # Detect the case reported as “Downloaded GCS snapshot does not match its manifest”.
        if (
            archive.stat().st_size != snapshot["bytes"] or file_hashes(archive)["sha256"] != snapshot["sha256"]
        ):  # Match the remote bytes to the producer's artifact identity.
            raise ValueError(
                "Downloaded GCS snapshot does not match its manifest"
            )  # Reject the archive before extracting or querying it.
        # Scope resource cleanup to tarfile.open(archive, 'r:gz').
        with tarfile.open(archive, "r:gz") as stream:  # Open only the checksum-verified archive.
            stream.extractall(restored, filter="data")  # Restore safely into the temporary directory.
        result = verify_index(
            restored / "index"
        )  # Check counts and the same rule/permit queries using the matching locked environment.
    # Detect the case reported as “The GCS-restored index did not reproduce the saved verification result”.
    if (
        result != publication["verification"]
    ):  # Compare the downloaded restoration with the originally verified artifact.
        raise ValueError(
            "The GCS-restored index did not reproduce the saved verification result"
        )  # Report a failed handoff without replacing the serving index.
    evidence = {
        "status": "REMOTE_VERIFIED",
        "run_id": run_dir.name,
        "snapshot": snapshot,
        "verification": result,
    }  # Record the actual shared download-and-restore result separately from local evidence.
    write_json(run_dir / "remote-verification.json", evidence)  # Save a small evidence file suitable for team review.
    print(json.dumps(evidence, indent=2))  # Report cloud round-trip success only after the restored queries match.


# Execute the normal one-command RAG job using Compose's environment settings.
def run_workflow():  # Execute the normal one-command RAG job using Compose's environment settings.
    source_dir = Path(
        os.environ.get("RAG_SOURCES_DIR", "/sources")
    )  # Read only metadata exported from the selected data tag.
    work_dir = Path(
        os.environ.get("RAG_WORK_DIR", "/work")
    ).resolve()  # Keep every generated artifact in the persistent host-mounted output root.
    # Detect the case reported as “The output current path is a real
    # directory; stop rag_service and move it aside before indexing”.
    if (work_dir / "current").exists() and not (
        work_dir / "current"
    ).is_symlink():  # Detect a legacy/accidentally created directory before expensive indexing.
        raise ValueError(
            "The output current path is a real directory; stop rag_service and move it aside before indexing"
        )  # Preserve existing files instead of replacing them.
    max_permits = int(
        os.environ.get("RAG_MAX_PERMITS", "20000")
    )  # Preserve Jussan's confirmed operational cap instead of the local helper's 50-row default.
    # Detect the case reported as “RAG_MAX_PERMITS must be between 1 and the agreed 20000-permit maximum”.
    if (
        not 1 <= max_permits <= 20000
    ):  # Keep this increment within the agreed maximum while permitting an explicitly smaller smoke test.
        raise ValueError(
            "RAG_MAX_PERMITS must be between 1 and the agreed 20000-permit maximum"
        )  # Stop before downloading or embedding an unintended corpus size.
    upload = os.environ.get(
        "RAG_UPLOAD", "0"
    )  # Default to a locally verified artifact until the output destination is configured.
    # Detect the case reported as “Set RAG_UPLOAD to 0 for local verification or 1 for publication”.
    if upload not in ("0", "1"):  # Reject ambiguous values rather than silently enabling or disabling cloud writes.
        raise ValueError(
            "Set RAG_UPLOAD to 0 for local verification or 1 for publication"
        )  # Explain the two supported modes.
    # Select this path when upload == '1'.
    if upload == "1":  # Validate a configured cloud destination before starting a potentially long build.
        gcs_location(
            os.environ.get("RAG_OUTPUT_URI", "")
        )  # Fail early if publication was requested without a real prefix.
    run_id = safe_name(
        os.environ.get("RAG_RUN_ID") or datetime.now(timezone.utc).strftime("rag-%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8]
    )  # Use a supplied review label or a collision-resistant UTC build name.
    run_dir = work_dir / "runs" / run_id  # Separate this build from earlier complete and partial builds.
    run_dir.mkdir(
        parents=True, exist_ok=False
    )  # Never replace a previous run, even if the same explicit run ID is reused.
    print(
        f"RAG run: {run_id}\nArtifacts: {run_dir}", flush=True
    )  # Show where partial logs/artifacts can be inspected if a later step fails.
    # Scope resource cleanup to tempfile.TemporaryDirectory(prefix='rag-inputs-').
    with tempfile.TemporaryDirectory(
        prefix="rag-inputs-"
    ) as temporary:  # Keep downloaded PDF/CSV and DVC cache outside the persistent artifacts.
        input_dir = Path(temporary)  # Give the existing builder a real local input directory.
        source = download_inputs(
            source_dir, input_dir
        )  # Retrieve the exact two versioned sources and verify their content hashes.
        command = [
            sys.executable,
            "-m",
            "src.rag_index",
            "build",
            "--input-dir",
            str(input_dir),
            "--output-dir",
            str(run_dir / "index"),
            "--data-version",
            source["data_version"],
            "--source-kind",
            "dvc",
            "--source-revision",
            source["source_revision"],
            "--max-permits",
            str(max_permits),
            "--expected-permits-md5",
            source["inputs"]["permits"]["md5"],
            "--expected-rules-md5",
            source["inputs"]["rules"]["md5"],
        ]  # Pass the pinned provenance and cap explicitly to the already-reviewed local builder.
        subprocess.run(
            command, check=True
        )  # Wait until the indexing process and its embedded Chroma writer have exited.
    manifest_path = run_dir / "index" / "manifest.json"  # Locate the local builder's completed index manifest.
    manifest = json.loads(
        manifest_path.read_text(encoding="utf-8")
    )  # Extend the existing manifest rather than inventing another index schema.
    manifest["index_build_id"] = run_id  # Distinguish this index build from other builds of the same data release.
    manifest["source"][
        "retrieval"
        # Describe the transport actually used, without claiming a raw mutable GCS download is versioned.
    ] = "dvc pull in a disposable --no-scm workspace"
    manifest["source"][
        "exported_metadata"
    ] = source  # Preserve the exact selected tag, full revision, and pointer identities.
    manifest["indexing"].update(
        batch_size=5000, permit_selection="first records in the selected CSV's existing order"
    )  # Record the unchanged batching and intentional selection policy.
    manifest["implementation_sha256"]["rag_cloud.py"] = file_hashes(Path(__file__))[
        "sha256"
    ]  # Identify the exact orchestration code that produced this run.
    manifest["implementation_sha256"]["vector_db.py"] = file_hashes(Path(__file__).with_name("vector_db.py"))[
        "sha256"
    ]  # Identify the existing collection/embedding configuration code.
    manifest["dependency_lock_sha256"] = file_hashes(Path(__file__).parent.parent / "uv.lock")[
        "sha256"
    ]  # Link the artifact to the exact locked Python environment.
    write_json(manifest_path, manifest)  # Finalize producer metadata before making the immutable archive.
    snapshot = make_snapshot(
        run_dir
    )  # Require matching original/restored query results before selecting this index for the app.
    link = work_dir / (
        ".current-" + run_id
    )  # Prepare a new pointer inside the mounted directory, never replace the bind-mount root itself.
    link.symlink_to(
        Path("runs") / run_id / "index", target_is_directory=True
    )  # Use a relative link that works at both the job's /work and the app's mount path.
    link.replace(
        work_dir / "current"
    )  # Atomically select this completed index while retaining earlier versioned directories.
    print(
        json.dumps(
            {
                "status": "LOCAL_READY",
                "run_id": run_id,
                "data_version": source["data_version"],
                "counts": manifest["counts"],
                "snapshot_sha256": snapshot["sha256"],
                "gcs_uploaded": False,
            },
            indent=2,
        ),
        flush=True,
    )  # Report local completion distinctly from a successful cloud publication.
    # Select this path when upload == '1'.
    if upload == "1":  # Perform cloud writes only when explicitly configured for this run.
        publish(
            run_dir
        )  # Reuse the same upload-only operation available after a permissions failure or laptop restart.
