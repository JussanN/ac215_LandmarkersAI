"""Check artifact integrity and publication boundaries without contacting GCS."""  # Real Chroma/DVC acceptance is run separately.  # noqa: E501

import base64  # Reproduce GCS's representation of an object's MD5 checksum.
import json  # Read the small manifests generated during each test.
import os  # Supply isolated runtime settings without using the developer's cloud configuration.
from pathlib import Path  # Build every test artifact beneath its temporary directory.
import tarfile  # Inspect the snapshot's actual members after a real archive/restore operation.
import tempfile  # Remove test inputs and artifacts automatically.
from types import ModuleType  # Replace only optional Google client modules during offline tests.
import unittest  # Use Python's standard test runner without another dependency.
from unittest.mock import Mock, patch  # Observe subprocess/client boundaries while testing real filesystem behavior.
from src import rag_cloud as cloud  # Exercise the implementation shipped in the bundle.
import pytest
import sys


# Represent the GCS create-only precondition failure in an offline test.
class Collision(Exception):  # Represent the GCS create-only precondition failure in an offline test.
    pass  # The uploader only needs this exception's type, not network behavior.


# Group the small integrity checks around the new orchestration.
class CloudWorkflowTests(unittest.TestCase):  # Group the small integrity checks around the new orchestration.
    # Give every test fresh files and independent cloud-client mocks.
    def setUp(self):  # Give every test fresh files and independent cloud-client mocks.
        self.temporary = tempfile.TemporaryDirectory()  # Allocate an isolated directory for the current test.
        self.addCleanup(self.temporary.cleanup)  # Remove it even if the test fails.
        self.root = Path(self.temporary.name)  # Keep path construction readable below.
        self.storage = ModuleType("google.cloud.storage")  # Stand in for the optional storage client module.
        self.storage.Client = Mock()  # Detect any unexpected credential lookup or cloud-client creation.
        exceptions = ModuleType("google.api_core.exceptions")  # Provide the exception import used by upload_file.
        exceptions.PreconditionFailed = Collision  # Make the fake collision follow the production exception branch.
        modules = {
            name: ModuleType(name) for name in ("google", "google.cloud", "google.api_core")
        }  # Create the minimal Google package hierarchy.
        modules.update(
            {"google.cloud.storage": self.storage, "google.api_core.exceptions": exceptions}
        )  # Register only the modules needed by publication.
        self.addCleanup(patch.stopall)  # Restore module and environment patches after this test.
        patch.dict(
            "sys.modules", modules
        ).start()  # Keep these tests offline even if real Google packages are installed.

    # Prepare the same four metadata files used by the real download boundary.
    def source(self):  # Prepare the same four metadata files used by the real download boundary.
        folder = self.root / "sources"  # Keep source exports separate from temporary DVC destinations.
        folder.mkdir(exist_ok=True)  # Allow independent mutation subcases to recreate their original metadata.
        config = folder / "dvc-config"  # Name the exported public remote configuration.
        config.write_text(
            "[core]\n    remote = team\n['remote \"team\"']\n    url = gs://example/cache\n"
        )  # Supply harmless test-only remote metadata.
        inputs = {}  # Collect the two expected source records.
        # Process each (kind, name) from (('permits', cloud.CSV_NAME), ('rules', cloud.PDF_NAME)).
        for kind, name in (
            ("permits", cloud.CSV_NAME),
            ("rules", cloud.PDF_NAME),
        ):  # Match the production input basenames exactly.
            pointer = folder / (name + ".dvc")  # Flatten each pointer as the host exporter does.
            pointer.write_text(
                f"outs:\n- md5: {'1' * 32}\n  size: 1\n  hash: md5\n  path: {name}\n"
            )  # Give each pointer deterministic bytes.
            inputs[kind] = {
                "file": name,
                "pointer_file": pointer.name,
                "pointer_sha256": cloud.file_hashes(pointer)["sha256"],
                "md5": "1" * 32,
                "bytes": 1,
            }  # Record hashes before tampering.
        cloud.write_json(
            folder / "source.json",
            {
                "format_version": 1,
                "source_revision": "a" * 40,
                "data_version": "data-test-v1",
                "dvc_config_sha256": cloud.file_hashes(config)["sha256"],
                "inputs": inputs,
            },
        )  # Write the descriptor consumed by download_inputs.
        return folder  # Return the real local export for the mutation test.

    # Create a tiny completed-artifact fixture without needing an embedding model.
    def run_artifact(self):  # Create a tiny completed-artifact fixture without needing an embedding model.
        run = self.root / "runs" / "run-test"  # Use a valid build name and the normal output layout.
        (run / "index" / "chroma").mkdir(parents=True)  # Create the directory that snapshots must contain.
        (run / "index" / "chroma" / "chroma.sqlite3").write_bytes(
            b"fixture database bytes"
        )  # Give archive/restore checks a concrete payload.
        index = {
            "index_build_id": run.name,
            "data_version": "data-test-v1",
            "counts": {"rule": 1, "permit": 2, "total": 3},
        }  # Describe the fixture's identity and expected counts.
        cloud.write_json(run / "index" / "manifest.json", index)  # Store the producer manifest beside the database.
        return run, {
            "status": "verified",
            "data_version": index["data_version"],
            "counts": index["counts"],
            "query": "window repairs",
            "retrieved_ids": {"rule": ["rule_0"], "permit": ["permit_0"]},
        }  # Return the fixed verifier result used for restore comparison.

    # Prevent a modified export from triggering downloads under the old label.
    def test_changed_source_metadata_stops_before_dvc(
        self,
    ):  # Prevent a modified export from triggering downloads under the old label.
        # Process each name from ('dvc-config', cloud.CSV_NAME + '.dvc').
        for name in ("dvc-config", cloud.CSV_NAME + ".dvc"):  # Cover both remote and pointer integrity checks.
            # Scope resource cleanup to self.subTest(file=name).
            with self.subTest(file=name):  # Identify which metadata check failed if a regression occurs.
                folder = self.source()  # Recreate an untampered export for this subcase.
                # Scope resource cleanup to (folder / name).open('ab').
                with (folder / name).open("ab") as stream:  # Modify a file after its hash was recorded.
                    stream.write(b"changed\n")  # Simulate an accidental local metadata edit.
                # Scope resource cleanup to patch.object(cloud.subprocess, 'run').
                with patch.object(cloud.subprocess, "run") as command:  # Observe whether DVC is invoked.
                    # Scope resource cleanup to self.assertRaises(ValueError).
                    with self.assertRaises(ValueError):  # Require a clear validation failure.
                        cloud.download_inputs(folder, self.root / "inputs")  # Exercise the real pre-download checks.
                    command.assert_not_called()  # Confirm rejection happens before any external command.

    # Verify actual archive contents and fresh extraction while substituting only Chroma queries.
    def test_snapshot_restores_only_the_index(
        self,
    ):  # Verify actual archive contents and fresh extraction while substituting only Chroma queries.
        run, result = self.run_artifact()  # Build the tiny local artifact used by the archive operation.
        (run / "private-input.txt").write_text(
            "must stay outside archive"
        )  # Put a non-index file nearby to catch overly broad archiving.

        # Inspect both original and restored paths when the workflow calls its verifier.
        def inspect(path):  # Inspect both original and restored paths when the workflow calls its verifier.
            self.assertEqual(
                (path / "chroma" / "chroma.sqlite3").read_bytes(), b"fixture database bytes"
            )  # Require the actual payload to survive restoration.
            self.assertTrue((path / "manifest.json").is_file())  # Require the producer manifest in each copy.
            return result  # Simulate identical counts and retrieval IDs from the two Chroma processes.

        # Scope resource cleanup to patch.object(cloud, 'verify_index', side_effect=inspect).
        with patch.object(
            cloud, "verify_index", side_effect=inspect
        ) as verify:  # Isolate query execution while leaving tar creation/extraction real.
            record = cloud.make_snapshot(run)  # Execute the production snapshot and restore-comparison logic.
        self.assertEqual(verify.call_count, 2)  # Require verification of both original and fresh restoration.
        self.assertNotEqual(
            verify.call_args_list[0].args[0], verify.call_args_list[1].args[0]
        )  # Ensure the second check uses the extracted copy.
        # Scope resource cleanup to tarfile.open(run / 'chroma.tar.gz').
        with tarfile.open(run / "chroma.tar.gz") as archive:  # Inspect the real artifact produced above.
            self.assertTrue(
                all(name == "index" or name.startswith("index/") for name in archive.getnames())
            )  # Exclude inputs, credentials, and adjacent run files.
        self.assertEqual(
            record["sha256"], cloud.file_hashes(run / "chroma.tar.gz")["sha256"]
        )  # Confirm the saved snapshot fingerprint matches the actual archive.

    # Avoid marking a snapshot complete when restoration changes retrieval results.
    def test_different_restored_query_is_not_completed(
        self,
    ):  # Avoid marking a snapshot complete when restoration changes retrieval results.
        run, result = self.run_artifact()  # Start from the same tiny index fixture.
        changed = {
            **result,
            "retrieved_ids": {"rule": ["rule_9"], "permit": ["permit_0"]},
        }  # Change one restored source ID while preserving counts.
        # Scope resource cleanup to patch.object(cloud, 'verify_index', side_effect=[result, changed]).
        with patch.object(
            cloud, "verify_index", side_effect=[result, changed]
        ):  # Simulate a query mismatch across the snapshot boundary.
            # Scope resource cleanup to self.assertRaises(ValueError).
            with self.assertRaises(ValueError):  # Require the workflow to reject the mismatch.
                cloud.make_snapshot(run)  # Exercise the actual comparison after creating and extracting the archive.
        self.assertFalse((run / "snapshot.json").exists())  # Ensure no completed-snapshot receipt is emitted.

    # Preserve provenance when publication is retried after a restart or local edit.
    def test_tampered_retained_files_stop_before_gcs(
        self,
    ):  # Preserve provenance when publication is retried after a restart or local edit.
        run, result = self.run_artifact()  # Create the index identity that belongs to the fixture archive.
        archive = (
            run / "chroma.tar.gz"
        )  # Use fixed bytes because this test exercises publication checks, not tar decoding.
        archive.write_bytes(b"completed archive")  # Establish a known artifact before recording its hashes.
        snapshot = {
            "bytes": archive.stat().st_size,
            **cloud.file_hashes(archive),
            "verification": result,
            "index_manifest_sha256": cloud.file_hashes(run / "index" / "manifest.json")["sha256"],
        }  # Link archive and producer metadata before either can change.
        cloud.write_json(run / "snapshot.json", snapshot)  # Record the completed local artifact.
        # Scope resource cleanup to patch.dict(os.environ, {'RAG_OUTPUT_URI': 'gs://example/rag'}).
        with patch.dict(
            os.environ, {"RAG_OUTPUT_URI": "gs://example/rag"}
        ):  # Supply a valid destination without permitting a cloud request.
            archive.write_bytes(b"changed archive")  # Simulate archive tampering after a successful local run.
            # Scope resource cleanup to self.assertRaises(ValueError).
            with self.assertRaises(ValueError):  # Require the integrity check to stop publication.
                cloud.publish(run)  # Use the real publication preflight.
            archive.write_bytes(
                b"completed archive"
            )  # Restore valid archive bytes before testing manifest integrity independently.
            index_path = run / "index" / "manifest.json"  # Select the producer manifest paired with the archive.
            index = json.loads(index_path.read_text())  # Retain all original counts and build identity.
            index["data_version"] = "different-release"  # Change provenance without changing counts or the archive.
            cloud.write_json(index_path, index)  # Save the mismatched local manifest.
            # Scope resource cleanup to self.assertRaises(ValueError).
            with self.assertRaises(ValueError):  # Reject publication under the wrong data label.
                cloud.publish(run)  # Exercise the producer-manifest fingerprint check.
        self.storage.Client.assert_not_called()  # Prove both failures occur before credentials or GCS writes are used.

    # Prevent retries from replacing a previous snapshot at the same object name.
    def test_gcs_retry_accepts_only_identical_bytes(
        self,
    ):  # Prevent retries from replacing a previous snapshot at the same object name.
        path = self.root / "snapshot.tar.gz"  # Prepare a local payload whose size and hashes are known.
        path.write_bytes(b"snapshot bytes")  # Use deterministic test bytes rather than a cloud dependency.
        hashes = cloud.file_hashes(path)  # Compute exactly the values passed by publish.
        bucket = Mock(name="bucket")  # Replace the GCS bucket API boundary.
        bucket.name = "example"  # Give errors and returned URIs a realistic bucket name.
        blob = bucket.blob.return_value  # Observe calls against the selected object.
        blob.upload_from_filename.side_effect = Collision(
            "already exists"
        )  # Simulate the create-only precondition protecting an existing object.
        blob.size, blob.generation = (
            path.stat().st_size,
            7,
        )  # Give the existing object the expected size and a concrete generation.
        blob.md5_hash = base64.b64encode(bytes.fromhex(hashes["md5"])).decode(
            "ascii"
        )  # Make the first retry match the local artifact exactly.
        saved = cloud.upload_file(
            bucket, "rag/snapshot.tar.gz", path, hashes
        )  # Retry through the real collision handling branch.
        self.assertEqual(saved["generation"], 7)  # Retain the identity of the already existing matching object.
        self.assertEqual(
            blob.upload_from_filename.call_args.kwargs["if_generation_match"], 0
        )  # Require a create-only write on every attempt.
        blob.md5_hash = "different-content"  # Simulate another artifact occupying the same destination.
        # Scope resource cleanup to self.assertRaises(ValueError).
        with self.assertRaises(ValueError):  # Require refusal rather than silent overwrite or acceptance.
            cloud.upload_file(bucket, "rag/snapshot.tar.gz", path, hashes)  # Exercise the different-content retry path.

    @pytest.mark.skipif(
        sys.platform == "win32",
        reason="Symbolic link creation requires additional Windows privileges",
    )
    # Keep upload retries tied to the selected completed build.
    def test_current_pointer_selects_only_completed_run_under_output(
        self,
    ):  # Keep upload retries tied to the selected completed build.
        run, result = self.run_artifact()  # Create a run using the production directory layout.
        cloud.write_json(
            run / "snapshot.json", {"verification": result}
        )  # Mark this test run locally complete for selection.
        (self.root / "current").symlink_to(
            Path("runs") / run.name / "index", target_is_directory=True
        )  # Use the same relative pointer created by run_workflow.
        self.assertEqual(
            cloud.selected_run(self.root), run
        )  # Resolve the app's selected index to its corresponding build directory.
        self.assertEqual(
            (self.root / "current" / "chroma" / "chroma.sqlite3").read_bytes(), b"fixture database bytes"
        )  # Confirm the serving path reaches that database.
        outside = self.root / "outside"  # Prepare an unrelated directory outside runs/.
        outside.mkdir()  # Keep the path real so symlink traversal can be tested.
        cloud.write_json(outside / "snapshot.json", {})  # Give it a tempting completion filename.
        (self.root / "runs" / "escape").symlink_to(
            outside, target_is_directory=True
        )  # Simulate an incorrect manually created run link.
        # Scope resource cleanup to self.assertRaises(ValueError).
        with self.assertRaises(ValueError):  # Refuse an explicit run ID that resolves outside the run root.
            cloud.selected_run(self.root, "escape")  # Exercise the resolved-path containment check.

    # Exercise cloud handoff with real archive bytes and a mocked storage transport.
    def test_published_download_pins_generations_and_verifies_restoration(
        self,
    ):  # Exercise cloud handoff with real archive bytes and a mocked storage transport.
        run, result = self.run_artifact()  # Create the index payload whose restoration must be checked.
        archive = run / "chroma.tar.gz"  # Keep the producer archive beside its index directory.
        # Scope resource cleanup to tarfile.open(archive, 'w:gz').
        with tarfile.open(
            archive, "w:gz"
        ) as stream:  # Create a real compressed archive for the simulated GCS download.
            stream.add(run / "index", arcname="index")  # Use the same archive structure as the production writer.
        payload = archive.read_bytes()  # Retain the exact published bytes for transport assertions.
        snapshot = {
            "uri": "gs://example/rag/chroma.tar.gz",
            "generation": 8,
            "bytes": len(payload),
            **cloud.file_hashes(archive),
        }  # Pin the archive identity and its strong checksum.
        publication = {
            "snapshot": snapshot,
            "verification": result,
        }  # Provide the minimum producer facts consumed by this verification operation.
        cloud.write_json(
            run / "publication.json", publication
        )  # Save the local expectation used to validate the remote manifest.
        cloud.write_json(
            run / "upload-receipt.json", {"manifest": {"uri": "gs://example/rag/manifest.json", "generation": 5}}
        )  # Pin the completion manifest independently of the archive.
        bucket = (
            self.storage.Client.return_value.bucket.return_value
        )  # Observe exactly which objects and generations the real function requests.
        # Process each outcome from ('bad-manifest', 'bad-bytes', 'bad-query', 'match').
        for outcome in (
            "bad-manifest",
            "bad-bytes",
            "bad-query",
            "match",
        ):  # Cover each integrity boundary before accepting a successful round trip.
            # Scope resource cleanup to self.subTest(outcome=outcome).
            with self.subTest(outcome=outcome):  # Identify the failing publication boundary in test output.
                remote_manifest, remote_archive = (
                    Mock(),
                    Mock(),
                )  # Replace only the storage objects returned by the client.
                remote_manifest.download_as_bytes.return_value = json.dumps(
                    {} if outcome == "bad-manifest" else publication
                ).encode()  # Simulate either the expected completion record or a mismatched one.
                downloaded = (
                    payload[:-1] + bytes([payload[-1] ^ 1]) if outcome == "bad-bytes" else payload
                )  # Corrupt bytes without changing size so SHA-256 must detect the failure.
                remote_archive.download_to_filename.side_effect = lambda path, **kwargs: Path(path).write_bytes(
                    downloaded
                )  # Materialize the fake remote response through a real file write.
                bucket.blob.side_effect = [
                    remote_manifest,
                    remote_archive,
                ]  # Return the manifest before the archive, matching the published handoff.
                bucket.blob.reset_mock()  # Keep generation assertions independent for each outcome.

                # Inspect the database extracted from the simulated cloud response.
                def inspect(path):  # Inspect the database extracted from the simulated cloud response.
                    self.assertEqual(
                        (path / "chroma" / "chroma.sqlite3").read_bytes(), b"fixture database bytes"
                    )  # Require the restored payload, not the producer directory.
                    return (
                        {**result, "retrieved_ids": {"rule": ["wrong"], "permit": ["permit_0"]}}
                        if outcome == "bad-query"
                        else result
                    )  # Simulate a changed query only for that negative case.

                # Scope resource cleanup to patch.object(cloud, 'verify_index',
                # side_effect=inspect), patch.object(cloud.tarfile, 'open',
                # wraps=tarfile.open), patch('sys.stdout').
                with (
                    patch.object(cloud, "verify_index", side_effect=inspect) as verify,
                    patch.object(cloud.tarfile, "open", wraps=tarfile.open) as extract,
                    patch("sys.stdout"),
                ):  # Keep real extraction and suppress simulated cloud-success output in the test log.
                    # Select this path when outcome == 'match'.
                    if outcome == "match":  # Accept success only after the original observations are reproduced.
                        cloud.verify_publication(
                            run
                        )  # Execute the complete generation-pinned download and restore check.
                    else:  # Require each deliberately corrupted handoff to fail.
                        # Scope resource cleanup to self.assertRaises(ValueError).
                        with self.assertRaises(ValueError):  # Preserve a nonzero CLI outcome for bad shared artifacts.
                            cloud.verify_publication(run)  # Exercise the production verification boundary.
                    # Select this path when outcome in ('bad-manifest', 'bad-bytes').
                    if outcome in (
                        "bad-manifest",
                        "bad-bytes",
                    ):  # Neither malformed metadata nor bad archive bytes should reach extraction.
                        extract.assert_not_called()  # Prove validation happens before TAR decoding.
                        verify.assert_not_called()  # Prove invalid downloaded bytes never reach Chroma.
                bucket.blob.assert_any_call(
                    "rag/manifest.json", generation=5
                )  # Require the receipt's exact manifest generation.
                # Select this path when outcome != 'bad-manifest'.
                if outcome != "bad-manifest":  # Archive retrieval is permitted only after manifest identity succeeds.
                    bucket.blob.assert_any_call(
                        "rag/chroma.tar.gz", generation=8
                    )  # Require the manifest's exact archive generation.
                # Select this path when outcome != 'match'.
                if outcome != "match":  # Failed handoffs must not create success evidence.
                    self.assertFalse(
                        (run / "remote-verification.json").exists()
                    )  # Distinguish attempted verification from a passed round trip.
        self.assertEqual(
            json.loads((run / "remote-verification.json").read_text())["status"], "REMOTE_VERIFIED"
        )  # Require a success receipt after the final valid handoff.

    # Keep accidental large runs outside the agreed scope.
    def test_invalid_limits_stop_before_creating_a_run(self):  # Keep accidental large runs outside the agreed scope.
        # Process each limit from ('0', '20001', '-1').
        for limit in ("0", "20001", "-1"):  # Cover empty, excessive, and negative corpus limits.
            # Scope resource cleanup to self.subTest(limit=limit),
            # patch.dict(os.environ, {'RAG_WORK_DIR': str(self.root),
            # 'RAG_MAX_PERMITS': limit}).
            with (
                self.subTest(limit=limit),
                patch.dict(os.environ, {"RAG_WORK_DIR": str(self.root), "RAG_MAX_PERMITS": limit}),
            ):  # Isolate each invalid configuration.
                # Scope resource cleanup to self.assertRaises(ValueError).
                with self.assertRaises(ValueError):  # Require rejection before downloads or embedding work.
                    cloud.run_workflow()  # Execute the real early configuration checks.
        self.assertFalse((self.root / "runs").exists())  # Confirm no partial artifact directory was created.

    # Preserve a directory accidentally created by an older serving process.
    def test_real_current_directory_stops_before_download(
        self,
    ):  # Preserve a directory accidentally created by an older serving process.
        (self.root / "current").mkdir()  # Simulate the filesystem state that would block an atomic symlink replacement.
        # Scope resource cleanup to patch.dict(os.environ, {'RAG_WORK_DIR':
        # str(self.root)}), patch.object(cloud, 'download_inputs').
        with (
            patch.dict(os.environ, {"RAG_WORK_DIR": str(self.root)}),
            patch.object(cloud, "download_inputs") as download,
        ):  # Observe whether any source retrieval starts.
            # Scope resource cleanup to self.assertRaisesRegex(ValueError, 'real directory').
            with self.assertRaisesRegex(
                ValueError, "real directory"
            ):  # Require an actionable error before expensive work.
                cloud.run_workflow()  # Exercise the new early serving-path guard.
            download.assert_not_called()  # Keep source downloads and embedding work out of this failure path.
        self.assertFalse((self.root / "runs").exists())  # Preserve the old directory without creating a partial run.


# Run the command only when this file is invoked as a script.
if __name__ == "__main__":  # Support the documented standard-library test command.
    unittest.main()  # Report a nonzero status if any integrity boundary regresses.
