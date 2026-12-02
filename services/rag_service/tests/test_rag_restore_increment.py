"""Test portable artifact restoration with fake storage and a structural archive fixture."""  # These tests do not open a real Chroma database, embed text, or contact GCS.  # noqa: E501

from copy import deepcopy  # Alter one manifest field without changing the original fixture.
import hashlib  # Compute the checksum of each exact fixture archive.
import io  # Build small tar archives entirely in memory.
import json  # Encode fixture manifests and inspect the saved consumer receipt.
from pathlib import Path  # Inspect files created inside each temporary test directory.
import tarfile  # Exercise the production archive reader with real tar.gz bytes.
import tempfile  # Isolate test artifacts from the repository and other tests.
import unittest  # Run the regression checks with the standard library alone.
import pytest
import sys
from src.rag_restore import (
    restore_snapshot,
)  # Exercise the actual restore function through its injected storage boundary.


# Represent one GCS object without using the Google SDK or credentials.
class FakeBlob:  # Represent one GCS object without using the Google SDK or credentials.
    # Retain the exact object selection made by the restore code.
    def __init__(
        self, client, bucket, name, generation=None
    ):  # Retain the exact object selection made by the restore code.
        self.client, self.bucket, self.name = client, bucket, name  # Keep the shared fake store and object location.
        self.generation = generation  # Preserve an explicitly pinned generation, or None before metadata resolution.

    # Simulate a metadata request for the current object generation.
    def reload(self):  # Simulate a metadata request for the current object generation.
        key = (self.bucket, self.name)  # Identify the object independently of its version.
        self.client.metadata_reads.append(key)  # Record whether the command needed to resolve an unpinned manifest.
        self.generation = self.client.latest[key]  # Return the generation current at metadata lookup time.
        # Select this path when key in self.client.advance_after_reload.
        if (
            key in self.client.advance_after_reload
        ):  # Optionally simulate a new manifest appearing immediately afterward.
            self.client.latest[key] = self.client.advance_after_reload[
                key
            ]  # Make an unpinned later read select the wrong version.

    # Return only the exact generation explicitly selected by the consumer.
    def download_as_bytes(self):  # Return only the exact generation explicitly selected by the consumer.
        # Detect the case reported as “Artifact downloads must use an explicit generation”.
        if self.generation is None:  # Enforce the reproducibility boundary being tested.
            raise AssertionError(
                "Artifact downloads must use an explicit generation"
            )  # Fail a regression that downloads a mutable latest object.
        key = (self.bucket, self.name, self.generation)  # Identify the precise stored object version.
        self.client.downloads.append(key)  # Retain the identities for assertions about both downloads.
        return self.client.objects[key]  # Return fixture bytes or fail if an unexpected version was requested.

    # Match the SDK operation used for the snapshot download.
    def download_to_filename(self, filename, checksum=None):  # Match the SDK operation used for the snapshot download.
        self.client.transfer_checksums.append(checksum)  # Record the requested SDK transfer-integrity setting.
        Path(filename).write_bytes(
            self.download_as_bytes()
        )  # Materialize the bytes for the actual filesystem checksum and extraction code.


# Provide the small bucket interface required by restore_snapshot.
class FakeBucket:  # Provide the small bucket interface required by restore_snapshot.
    # Bind this bucket to its fake client.
    def __init__(self, client, name):  # Bind this bucket to its fake client.
        self.client, self.name = client, name  # Retain the store and bucket name.

    # Construct a version-aware fake blob.
    def blob(self, name, generation=None):  # Construct a version-aware fake blob.
        return FakeBlob(
            self.client, self.name, name, generation
        )  # Preserve the generation argument exactly as supplied.


# Collect objects and observations for one isolated restore attempt.
class FakeStorage:  # Collect objects and observations for one isolated restore attempt.
    # Start with no real cloud state or authentication.
    def __init__(self):  # Start with no real cloud state or authentication.
        self.objects, self.latest, self.advance_after_reload = (
            {},
            {},
            {},
        )  # Keep versioned bytes, latest pointers, and optional simulated updates.
        self.downloads, self.metadata_reads, self.transfer_checksums = (
            [],
            [],
            [],
        )  # Record the externally meaningful storage operations.

    # Match the injected storage.Client bucket lookup.
    def bucket(self, name):  # Match the injected storage.Client bucket lookup.
        return FakeBucket(self, name)  # Return a wrapper without making a network request.


# Verify portable restore behavior and preserve existing artifacts on failure.
class RestoreSnapshotTests(
    unittest.TestCase
):  # Verify portable restore behavior and preserve existing artifacts on failure.
    manifest_uri = "gs://fixture-rag/exports/build-one/manifest.json"  # Use an explicit fake GCS object location.
    manifest_name = "exports/build-one/manifest.json"  # Keep the fake-store object path separate from its bucket.
    snapshot_name = "exports/build-one/chroma.tar.gz"  # Identify the archive referenced by the fake publication.
    manifest_generation = 101  # Pin the original publication to a distinguishable manifest revision.
    snapshot_generation = 202  # Pin the archive independently of the publication revision.

    # Allocate fresh filesystem state for every test.
    def setUp(self):  # Allocate fresh filesystem state for every test.
        self.temporary = tempfile.TemporaryDirectory()  # Keep all generated files outside the checkout.
        self.addCleanup(self.temporary.cleanup)  # Remove the temporary tree even when an assertion fails.
        self.root = Path(self.temporary.name)  # Give each test an easy filesystem root.
        self.output = self.root / "consumer"  # Choose a destination that does not already exist.
        self.index = {  # Model the published format without depending on the production corpus.
            "format_version": 1,
            "status": "complete",  # Mark the structural fixture as a completed producer record.
            "data_version": "fixture-v1",
            "index_build_id": "fixture-build",  # Give the fixture a consistent source/build identity.
            "collection": "nyc_landmarks",
            "chroma_version": "1.5.9",  # Include the consumer-facing collection and version fields.
            "counts": {
                "rule": 1,
                "permit": 1,
                "total": 2,
            },  # These are expected metadata counts, not measurements of a real database.
        }  # Finish the minimal complete index metadata.

    # Build a real compressed archive around intentionally synthetic database bytes.
    def archive(
        self, index=None, extra_member=None
    ):  # Build a real compressed archive around intentionally synthetic database bytes.
        index = self.index if index is None else index  # Allow a test to supply an inconsistent archived manifest.
        payload = io.BytesIO()  # Collect the finished archive in memory.
        # Scope resource cleanup to tarfile.open(fileobj=payload, mode='w:gz').
        with tarfile.open(
            fileobj=payload, mode="w:gz"
        ) as stream:  # Use the same archive type read by the real consumer.
            files = {  # Supply only the files required for structural restoration.
                "index/manifest.json": json.dumps(index, indent=2).encode(
                    "utf-8"
                ),  # Deliberately use formatting different from the publication JSON.
                # This is not a usable SQLite or Chroma database.
                "index/chroma/chroma.sqlite3": b"SQLite format 3\x00STRUCTURAL_TEST_PLACEHOLDER",
            }  # Finish the structural fixture file set.
            # Process each (name, content) from files.items().
            for name, content in files.items():  # Add regular files with their actual lengths.
                member = tarfile.TarInfo(name)  # Name the member exactly as the consumer expects.
                member.size = len(content)  # Declare the number of bytes tarfile should copy.
                stream.addfile(member, io.BytesIO(content))  # Store the manifest or placeholder database bytes.
            # Select this path when extra_member is not None.
            if extra_member is not None:  # Add an unsafe member only for the extraction rejection test.
                member = tarfile.TarInfo(extra_member)  # Preserve the adversarial path supplied by that test.
                member.size = 6  # Match the small extra payload size.
                stream.addfile(
                    member, io.BytesIO(b"escape")
                )  # Keep the archive checksum valid so member validation is actually exercised.
        return payload.getvalue()  # Return the exact compressed bytes for storage and checksum metadata.

    # Populate a fake bucket with the chosen archive and a valid publication.
    def storage(
        self, archive=None, checksum=None
    ):  # Populate a fake bucket with the chosen archive and a valid publication.
        archive = (
            self.archive() if archive is None else archive
        )  # Build the normal fixture unless a failure case supplies another one.
        publication = {  # Construct the format already published by the user's workflow.
            "format_version": 1,
            "status": "published",  # Identify the completed publication schema.
            "data_version": self.index["data_version"],
            "index_build_id": self.index["index_build_id"],  # Match the nested producer identity.
            "index": deepcopy(self.index),  # Publish the expected archived manifest contents.
            "snapshot": {  # Describe the exact archive version the consumer must fetch.
                "uri": "gs://fixture-rag/" + self.snapshot_name,
                "generation": self.snapshot_generation,  # Pin the archive location and revision.
                "bytes": len(archive),
                "sha256": checksum
                or hashlib.sha256(
                    archive
                ).hexdigest(),  # Permit a deliberately wrong checksum while preserving a valid size.
            },  # Finish the snapshot integrity metadata.
        }  # The fixture intentionally has no producer-only index_manifest_sha256 field.
        client = FakeStorage()  # Create isolated fake GCS state for this call.
        client.objects[("fixture-rag", self.manifest_name, self.manifest_generation)] = json.dumps(
            publication, sort_keys=True
        ).encode(
            "utf-8"
        )  # Store a publication whose formatting differs from the archived index.
        client.objects[("fixture-rag", self.snapshot_name, self.snapshot_generation)] = (
            archive  # Store the exact compressed snapshot bytes.
        )
        client.latest[("fixture-rag", self.manifest_name)] = (
            self.manifest_generation
        )  # Support the optional latest-manifest lookup.
        return client  # Return the injected client without loading cloud libraries.

    # Keep each test focused on its own success or failure condition.
    def restore(self, client, generation=101):  # Keep each test focused on its own success or failure condition.
        return restore_snapshot(
            self.manifest_uri, self.output, manifest_generation=generation, client=client
        )  # Run production restoration against the fake storage boundary.

    # Prove the published manifest is sufficient for a fresh consumer.
    def test_restores_without_producer_files_and_pins_both_downloads(
        self,
    ):  # Prove the published manifest is sufficient for a fresh consumer.
        client = self.storage()  # Prepare the versioned archive and publication fixture.
        self.assertEqual(
            list(self.root.iterdir()), []
        )  # Establish that no producer run, snapshot.json, or upload receipt exists locally.
        result = self.restore(client)  # Restore using only the manifest identity and new destination.
        self.assertEqual(
            result["status"], "RESTORED"
        )  # Keep structural restoration distinct from a real Chroma/query check.
        self.assertEqual(
            result["expected_counts"], self.index["counts"]
        )  # Describe counts as producer metadata, not measured results.
        self.assertEqual(
            json.loads((self.output / "index/manifest.json").read_text()), self.index
        )  # Confirm the embedded manifest survived extraction unchanged in meaning.
        self.assertTrue(
            (self.output / "index/chroma/chroma.sqlite3").is_file()
        )  # Confirm the expected database location was materialized.
        self.assertEqual(
            json.loads((self.output / "restore-receipt.json").read_text()), result
        )  # Confirm the consumer receipt records exactly the returned identities.
        self.assertEqual(
            client.downloads, [("fixture-rag", self.manifest_name, 101), ("fixture-rag", self.snapshot_name, 202)]
        )  # Require explicit versions for both reads.
        self.assertEqual(client.metadata_reads, [])  # An explicit manifest revision needs no latest-object lookup.
        self.assertEqual(
            client.transfer_checksums, ["auto"]
        )  # Retain the storage SDK transfer-integrity request alongside the independent SHA-256 check.
        self.assertEqual(
            sorted(path.name for path in self.root.iterdir()), ["consumer"]
        )  # Require staging cleanup after successful restoration.

    # Prevent corrupt or substituted archive bytes from becoming a consumer index.
    def test_checksum_failure_leaves_no_destination(
        self,
    ):  # Prevent corrupt or substituted archive bytes from becoming a consumer index.
        client = self.storage(checksum="0" * 64)  # Keep the manifest well formed while making its digest incorrect.
        # Scope resource cleanup to self.assertRaisesRegex(ValueError, 'SHA-256').
        with self.assertRaisesRegex(
            ValueError, "SHA-256"
        ):  # Require an integrity failure rather than extraction or success.
            self.restore(client)  # Exercise the production checksum comparison.
        self.assertFalse(self.output.exists())  # A failed download must not create the selected consumer directory.
        self.assertEqual(list(self.root.iterdir()), [])  # Temporary download files must also be removed.

    # Reject an archive describing a different build even when its checksum is valid.
    def test_archived_metadata_mismatch_leaves_no_destination(
        self,
    ):  # Reject an archive describing a different build even when its checksum is valid.
        changed = deepcopy(self.index)  # Preserve the expected publication metadata.
        changed["data_version"] = "different-fixture-v2"  # Alter only the metadata inside the actual archive.
        client = self.storage(
            archive=self.archive(index=changed)
        )  # Publish the correct checksum for these intentionally inconsistent bytes.
        # Scope resource cleanup to self.assertRaisesRegex(ValueError, 'Archived index manifest differs').
        with self.assertRaisesRegex(
            ValueError, "Archived index manifest differs"
        ):  # Require the semantic manifest comparison to catch the mismatch.
            self.restore(client)  # Exercise the production provenance check after extraction.
        self.assertFalse(self.output.exists())  # Preserve the absent destination after a metadata failure.
        self.assertEqual(list(self.root.iterdir()), [])  # Remove the temporary extracted files as well.

    # Ensure a checksum-valid archive cannot write outside its declared index tree.
    def test_unsafe_member_is_rejected_before_retaining_output(
        self,
    ):  # Ensure a checksum-valid archive cannot write outside its declared index tree.
        client = self.storage(
            archive=self.archive(extra_member="../escape.txt")
        )  # Include a traversal member with otherwise valid archive integrity metadata.
        # Scope resource cleanup to self.assertRaisesRegex(ValueError, 'Unexpected snapshot member').
        with self.assertRaisesRegex(
            ValueError, "Unexpected snapshot member"
        ):  # Require the archive-layout validation to reject traversal.
            self.restore(client)  # Run the real tar inspection and extraction boundary.
        self.assertFalse(self.output.exists())  # Keep the consumer destination absent after rejection.
        self.assertEqual(list(self.root.iterdir()), [])  # Detect any escaped file or abandoned staging directory.

    # Protect a previous consumer index from accidental replacement.
    def test_existing_directory_is_preserved_without_cloud_reads(
        self,
    ):  # Protect a previous consumer index from accidental replacement.
        self.output.mkdir()  # Simulate a destination already selected for an earlier run.
        sentinel = self.output / "keep.txt"  # Give that existing artifact an observable payload.
        sentinel.write_text("existing consumer data")  # Retain bytes that must survive the rejected restore.
        client = self.storage()  # Prepare usable storage so the refusal depends on destination safety.
        # Scope resource cleanup to self.assertRaises(FileExistsError).
        with self.assertRaises(FileExistsError):  # Require a clear existing-destination error.
            self.restore(client)  # Attempt restoration over the existing directory.
        self.assertEqual(
            sentinel.read_text(), "existing consumer data"
        )  # Prove the old artifact was not removed or rewritten.
        self.assertEqual(client.downloads, [])  # Reject the operation before downloading another artifact.

    @pytest.mark.skipif(
        sys.platform == "win32",
        reason="Symbolic link creation requires additional Windows privileges",
    )
    # Protect a selected path even when its current symlink target is missing.
    def test_dangling_symlink_is_preserved_without_cloud_reads(
        self,
    ):  # Protect a selected path even when its current symlink target is missing.
        self.output.symlink_to(
            "missing-index", target_is_directory=True
        )  # Create a path for which exists() alone would incorrectly return false.
        client = self.storage()  # Supply the normal fake publication and archive.
        # Scope resource cleanup to self.assertRaises(FileExistsError).
        with self.assertRaises(FileExistsError):  # Require the explicit symlink check to refuse replacement.
            self.restore(client)  # Attempt restoration at the dangling link.
        self.assertTrue(self.output.is_symlink())  # The existing selection must remain a symlink.
        self.assertEqual(self.output.readlink(), Path("missing-index"))  # Its target must remain unchanged.
        self.assertEqual(client.downloads, [])  # Existing-path refusal must precede cloud downloads.

    # Prevent a newer manifest from changing the selected release during a restore.
    def test_latest_manifest_is_resolved_once_then_pinned(
        self,
    ):  # Prevent a newer manifest from changing the selected release during a restore.
        client = self.storage()  # Make manifest generation 101 initially current.
        key = ("fixture-rag", self.manifest_name)  # Identify the mutable latest-manifest pointer.
        client.advance_after_reload[key] = 303  # Simulate a new revision appearing just after metadata resolution.
        client.objects[("fixture-rag", self.manifest_name, 303)] = (
            b"not the selected publication"  # A subsequent latest read would fail or select a different artifact.
        )
        result = self.restore(
            client, generation=None
        )  # Let production resolve and then pin the current manifest revision.
        self.assertEqual(
            client.latest[key], 303
        )  # Confirm that the simulated concurrent publication actually occurred.
        self.assertEqual(client.metadata_reads, [key])  # Require a single latest-object metadata lookup.
        self.assertEqual(
            result["manifest"]["generation"], 101
        )  # Preserve the revision selected before the latest pointer changed.
        self.assertEqual(
            client.downloads, [("fixture-rag", self.manifest_name, 101), ("fixture-rag", self.snapshot_name, 202)]
        )  # Fetch only the pinned publication and its pinned archive.


# Run the command only when this file is invoked as a script.
if __name__ == "__main__":  # Support direct execution as well as unittest discovery.
    unittest.main()  # Report test outcomes without loading cloud credentials or a real embedding model.
