# Describe the scope of this component: Check pinned metadata export without GCP access, DVC installation, or real data.
"""Check pinned metadata export without GCP access, DVC installation, or real data."""

import hashlib  # Compare exported metadata fingerprints to their original bytes.
import importlib.util  # Load the standalone host helper without changing project imports.
import json  # Inspect the source description written for the indexing container.
from pathlib import Path  # Build isolated test paths and locate the helper under test.
import subprocess  # Create a tiny disposable Git repository with a real data tag.
import tempfile  # Keep every test repository and export outside the project checkout.
import unittest  # Run focused checks using only Python's standard library.

REPOSITORY = Path(__file__).resolve().parents[3]  # Move from services/rag_service/tests to the repository root.
SPEC = importlib.util.spec_from_file_location(
    "prepare_rag_sources", REPOSITORY / "scripts/prepare_rag_sources.py"
)  # Locate the host preparation module.
PREPARE = importlib.util.module_from_spec(SPEC)  # Create an independent module object for the helper.
SPEC.loader.exec_module(PREPARE)  # Load helper functions without executing its CLI entry point.
# Use public synthetic metadata with no cloud access.
PUBLIC_CONFIG = (
    b"[core]\n    remote = landmarkers-gcs\n['remote \"landmarkers-gcs\"']\n    url = gs://example-data/dvc-store\n"
)


# Generate only the small pointer schema supported by this increment.
def pointer_bytes(
    filename, digest="a" * 32, size=123
):  # Generate only the small pointer schema supported by this increment.
    return f"outs:\n- md5: {digest}\n  size: {size}\n  hash: md5\n  path: {filename}\n".encode(
        "utf-8"
    )  # Return YAML bytes without creating any real dataset.


# Exercise the risks around data selection and accidental replacement.
class SourceExportTests(unittest.TestCase):  # Exercise the risks around data selection and accidental replacement.
    # Prepare a new independent fixture for every test case.
    def setUp(self):  # Prepare a new independent fixture for every test case.
        self.temporary = tempfile.TemporaryDirectory(
            prefix="rag-source-test-"
        )  # Allocate a disposable local workspace.
        self.addCleanup(self.temporary.cleanup)  # Remove the fixture after success or failure.
        self.root = Path(self.temporary.name)  # Keep a path object for fixture files.
        self.repo = self.root / "repository"  # Separate source metadata from its exported copy.
        self.repo.mkdir()  # Create the synthetic repository directory.
        self.git("init", "--quiet")  # Initialize a local test repository without contacting a remote.
        self.originals = {".dvc/config": PUBLIC_CONFIG}  # Record exact committed bytes for comparison.
        # Process each source_pointer from PREPARE.SOURCE_POINTERS.values().
        for (
            source_pointer
        ) in PREPARE.SOURCE_POINTERS.values():  # Add the same two logical source paths used by production.
            self.originals[source_pointer] = pointer_bytes(
                Path(source_pointer).name.removesuffix(".dvc")
            )  # Create synthetic content identities.
        # Process each (name, data) from self.originals.items().
        for name, data in self.originals.items():  # Materialize only the tiny metadata fixture.
            path = self.repo / name  # Place metadata at its normal repository-relative path.
            path.parent.mkdir(parents=True, exist_ok=True)  # Create the source folder hierarchy as needed.
            path.write_bytes(data)  # Write metadata, not downloaded permits or PDF files.
        self.git(
            "add", ".dvc/config", *PREPARE.SOURCE_POINTERS.values()
        )  # Stage only the fixture's three public metadata files.
        self.git(
            "-c",
            "user.name=RAG test",
            "-c",
            "user.email=rag-test@example.invalid",
            "commit",
            "--quiet",
            "-m",
            "Synthetic source release",
        )  # Commit inside this disposable test repository only.
        self.revision = (
            self.git("rev-parse", "HEAD").decode("ascii").strip()
        )  # Capture the real full Git hash for the fixture release.
        self.tag = "data-test-v1"  # Use a fixture-specific tag independent of the real team's release.
        self.git("tag", self.tag)  # Create a local source tag without pushing anything.
        self.output = self.root / "export"  # Choose a fresh output directory outside the fixture repository.

    # Run a Git command only within the disposable fixture.
    def git(self, *arguments):  # Run a Git command only within the disposable fixture.
        return subprocess.check_output(
            ["git", "-C", str(self.repo), *arguments], stderr=subprocess.PIPE
        )  # Return bytes or fail the test with a nonzero command result.

    # Reuse the same pinned export call across focused test cases.
    def export(self):  # Reuse the same pinned export call across focused test cases.
        return PREPARE.export_sources(
            self.repo, self.tag, self.revision, self.output
        )  # Avoid all network and data-building operations.

    # Protect against accidentally indexing current mutable metadata.
    def test_export_uses_tag_bytes_instead_of_dirty_working_files(
        self,
    ):  # Protect against accidentally indexing current mutable metadata.
        pointer = next(iter(PREPARE.SOURCE_POINTERS.values()))  # Select one pointer to modify only in the working tree.
        (self.repo / pointer).write_bytes(
            b"uncommitted incompatible content\n"
        )  # Simulate a teammate's uncommitted data preparation change.
        status, source = self.export()  # Export from the tag while the working copy differs.
        self.assertEqual(status, "configured")  # Confirm a fresh export was created successfully.
        self.assertEqual(source["source_revision"], self.revision)  # Confirm the exact selected commit is recorded.
        self.assertEqual(
            (self.output / "dvc-config").read_bytes(), PUBLIC_CONFIG
        )  # Preserve public configuration bytes exactly.
        self.assertEqual(
            source["dvc_config_sha256"], hashlib.sha256(PUBLIC_CONFIG).hexdigest()
        )  # Verify the metadata fingerprint.
        # Process each (kind, source_pointer) from PREPARE.SOURCE_POINTERS.items().
        for kind, source_pointer in PREPARE.SOURCE_POINTERS.items():  # Check both source roles independently.
            record = source["inputs"][kind]  # Inspect the corresponding manifest record.
            expected = self.originals[source_pointer]  # Read the original committed bytes from the fixture definition.
            self.assertEqual(
                (self.output / record["pointer_file"]).read_bytes(), expected
            )  # Confirm working-tree changes did not enter the export.
            self.assertEqual(
                record["pointer_sha256"], hashlib.sha256(expected).hexdigest()
            )  # Confirm pointer integrity is recorded.
            self.assertEqual(record["source_pointer"], source_pointer)  # Retain the Git source path for review.
        self.assertEqual(
            json.loads((self.output / "source.json").read_text()), source
        )  # Verify the container-facing JSON matches the returned source selection.

    # Make repeated preparation safe after laptop restarts.
    def test_identical_export_is_reused_without_rewriting(
        self,
    ):  # Make repeated preparation safe after laptop restarts.
        self.export()  # Create the first complete metadata selection.
        before = {
            path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in self.output.iterdir()
        }  # Record bytes and modification timestamps.
        status, _ = self.export()  # Repeat the same pinned preparation command.
        after = {
            path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in self.output.iterdir()
        }  # Read the resulting metadata state.
        self.assertEqual(status, "already_configured")  # Explain that no new export was required.
        self.assertEqual(before, after)  # Ensure idempotence includes preserving existing file timestamps.

    # Protect an existing selection from silent replacement.
    def test_changed_or_extra_output_files_are_never_overwritten(
        self,
    ):  # Protect an existing selection from silent replacement.
        self.export()  # Create a valid starting export.
        target = self.output / "source.json"  # Pick one controlled metadata file to modify.
        target.write_bytes(b"keep this existing content\n")  # Simulate a conflicting local selection.
        # Scope resource cleanup to self.assertRaisesRegex(ValueError, 'choose a fresh').
        with self.assertRaisesRegex(
            ValueError, "choose a fresh"
        ):  # Require an explicit stop instead of overwriting the conflict.
            self.export()  # Attempt to reuse a differing export directory.
        self.assertEqual(
            target.read_bytes(), b"keep this existing content\n"
        )  # Verify the existing content survived unchanged.
        target.write_bytes(
            PREPARE.metadata_files(self.repo, self.tag, self.revision)[0]["source.json"]
        )  # Restore the valid fixture before testing an extra file.
        (self.output / "unrelated.txt").write_text(
            "preserve me", encoding="utf-8"
        )  # Add unrelated user content to the export directory.
        # Scope resource cleanup to self.assertRaisesRegex(ValueError, 'choose a fresh').
        with self.assertRaisesRegex(
            ValueError, "choose a fresh"
        ):  # Refuse directories containing unexpected extra files too.
            self.export()  # Attempt preparation without deleting any existing file.
        self.assertEqual(
            (self.output / "unrelated.txt").read_text(), "preserve me"
        )  # Confirm unrelated content was preserved.

    # Ensure a human label cannot silently select unintended data.
    def test_wrong_revision_or_branch_name_is_rejected_before_writing(
        self,
    ):  # Ensure a human label cannot silently select unintended data.
        # Scope resource cleanup to self.assertRaisesRegex(ValueError, 'not expected revision').
        with self.assertRaisesRegex(
            ValueError, "not expected revision"
        ):  # A valid tag resolving to a different expected commit must fail.
            PREPARE.export_sources(
                self.repo, self.tag, "0" * 40, self.output
            )  # Deliberately supply an incorrect full commit.
        self.assertFalse(self.output.exists())  # Source validation must finish before creating output directories.
        self.git("branch", "data-branch-only")  # Create a branch with a data-like name but no matching tag.
        # Scope resource cleanup to self.assertRaises(ValueError).
        with self.assertRaises(ValueError):  # Require explicit tag resolution rather than falling back to a branch.
            PREPARE.export_sources(
                self.repo, "data-branch-only", self.revision, self.output
            )  # Attempt to select the branch as a release.
        self.assertFalse(self.output.exists())  # Do not leave an output directory after failed selection.

    # Bound the intentionally small pointer parser to its documented schema.
    def test_pointer_rejects_directory_multiple_output_and_changed_path(
        self,
    ):  # Bound the intentionally small pointer parser to its documented schema.
        filename = "lpc_permits.csv"  # Use the permitted basename expected by the chunker.
        valid = pointer_bytes(filename)  # Prepare one supported single-file pointer.
        bad_pointers = [  # Cover unsupported structures that a partial parser could misread.
            valid.replace(b"a" * 32, b"a" * 32 + b".dir"),  # Reject directory-object hashes.
            valid + b"- md5: " + b"b" * 32 + b"\n",  # Reject extra DVC outputs.
            pointer_bytes("../lpc_permits.csv"),  # Reject a path outside the intended basename.
            pointer_bytes(filename, size=0),  # Reject empty source objects.
            valid + b"  credentialpath: secret.json\n",  # Reject unrecognized fields instead of partially parsing YAML.
        ]  # End the focused malformed-pointer cases.
        # Process each data from bad_pointers.
        for data in bad_pointers:  # Validate every unsupported representation independently.
            # Scope resource cleanup to self.subTest(pointer=data).
            with self.subTest(pointer=data):  # Identify the exact malformed input if a check fails.
                # Scope resource cleanup to self.assertRaises(ValueError).
                with self.assertRaises(ValueError):  # Require rejection before download or indexing.
                    PREPARE.parse_pointer(data, filename)  # Exercise only metadata parsing, never cloud storage.

    # Keep public source exports free of secret-bearing configuration.
    def test_config_rejects_credentials_and_non_gcs_locations(
        self,
    ):  # Keep public source exports free of secret-bearing configuration.
        PREPARE.validate_public_config(PUBLIC_CONFIG)  # Accept the expected minimal public GCS configuration.
        bad_configs = [  # Exercise realistic mistakes in a proposed source configuration.
            PUBLIC_CONFIG + b"    credentialpath = /private/key.json\n",  # Reject an added credential-file setting.
            PUBLIC_CONFIG + b"    token = sensitive-value\n",  # Reject an added token setting.
            PUBLIC_CONFIG.replace(
                b"gs://example-data", b"https://example.invalid"
            ),  # Reject an unsupported storage protocol.
            PUBLIC_CONFIG.replace(
                b"gs://example-data", b"gs://user:password@example-data"
            ),  # Reject credentials embedded in a URL.
            PUBLIC_CONFIG.replace(
                b"/dvc-store", b"/dvc-store?token=secret"
            ),  # Reject signed or credential-bearing query parameters.
        ]  # End the public-configuration boundary cases.
        # Process each data from bad_configs.
        for data in bad_configs:  # Check every invalid configuration without printing its contents.
            # Scope resource cleanup to self.subTest(case=bad_configs.index(data)).
            with self.subTest(
                case=bad_configs.index(data)
            ):  # Identify the case by its ordinal rather than its sensitive example value.
                # Scope resource cleanup to self.assertRaises(ValueError).
                with self.assertRaises(ValueError):  # Require validation to stop before export.
                    PREPARE.validate_public_config(data)  # Exercise the credential-free configuration allowlist.


# Run the command only when this file is invoked as a script.
if __name__ == "__main__":  # Allow direct execution without installing pytest.
    unittest.main()  # Run only these focused metadata export tests.
