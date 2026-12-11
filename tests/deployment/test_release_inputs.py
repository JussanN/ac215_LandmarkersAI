"""Offline checks for the production release input boundary."""

import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

import pytest

import yaml


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "deployment/scripts"
sys.path.insert(0, str(SCRIPTS))

from release_inputs import LOCK_PATH, SERVICES, load_bundle, load_reviewed  # noqa: E402


class TestReleaseInputs:
    @pytest.fixture(autouse=True)
    def setup(self, tmp_path):
        self.directory = tmp_path
        self.lock = self.directory / "release-lock.yaml"
        self.schema = self.directory / "classifier-schema.json"
        shutil.copyfile(LOCK_PATH, self.lock)
        shutil.copyfile(LOCK_PATH.parent / "release-lock.sha256", self.directory / "release-lock.sha256")
        shutil.copyfile(LOCK_PATH.parent / self.schema.name, self.schema)

    def test_reviewed_inputs_reject_missing_or_changed_schema(self):
        load_reviewed(self.lock)
        self.schema.write_bytes(self.schema.read_bytes() + b"\n")
        with pytest.raises(ValueError, match="schema differs"):
            load_reviewed(self.lock)
        self.schema.unlink()
        with pytest.raises(FileNotFoundError):
            load_reviewed(self.lock)

    def test_reviewed_inputs_reject_changed_serving_pin(self):
        lock = yaml.safe_load(self.lock.read_text())
        lock["vertex"]["deployed_model_id"] = str(int(lock["vertex"]["deployed_model_id"]) + 1)
        self.lock.write_text(yaml.safe_dump(lock))
        with pytest.raises(ValueError, match="release lock differs"):
            load_reviewed(self.lock)

    def test_bundle_requires_all_images_and_detects_tampering(self):
        images = [
            f"{service}=us-central1-docker.pkg.dev/apcomp-215-508000/landmarkersai/{service}@sha256:{i:064x}"
            for i, service in enumerate(SERVICES, 1)
        ]
        bundle = self.directory / "release-bundle.json"
        command = [
            sys.executable,
            str(SCRIPTS / "release-bundle.py"),
            "create",
            "--lock",
            str(self.lock),
            "--output",
            str(bundle),
        ]
        incomplete_command = command[:]
        for image in images[:3]:
            incomplete_command.extend(["--image", image])
        incomplete = subprocess.run(incomplete_command, capture_output=True, text=True)
        assert incomplete.returncode != 0
        assert not (bundle.exists())
        complete = command[:]
        for image in images:
            complete.extend(["--image", image])
        subprocess.run(complete, check=True, capture_output=True, text=True)
        assert stat.S_IMODE(bundle.stat().st_mode) == 0o644
        load_bundle(bundle, self.lock)
        overlay = self.directory / "gke-generated/kustomization.yaml"
        digest_list = self.directory / "digests.txt"
        subprocess.run(
            [
                sys.executable,
                str(SCRIPTS / "release-bundle.py"),
                "render",
                "--lock",
                str(self.lock),
                "--bundle",
                str(bundle),
                "--overlay",
                str(overlay),
                "--digest-list",
                str(digest_list),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        assert len(yaml.safe_load(overlay.read_text())["images"]) == 4
        assert len(digest_list.read_text().splitlines()) == 4
        data = json.loads(bundle.read_text())
        data["selection"]["rag"]["snapshot_generation"] = "1"
        bundle.write_text(json.dumps(data))
        with pytest.raises(ValueError, match="serving identifiers"):
            load_bundle(bundle, self.lock)

    def test_deploy_stops_before_cloud_tools_when_bundle_is_missing(self):
        marker = self.directory / "cloud-called"
        for name in ("gcloud", "kubectl"):
            stub = self.directory / name
            stub.write_text(f"#!/bin/sh\ntouch '{marker}'\nexit 99\n")
            stub.chmod(0o755)
        environment = os.environ.copy()
        environment["PATH"] = f"{self.directory}:{environment['PATH']}"
        environment["UV_CACHE_DIR"] = str(self.directory / "uv-cache")
        environment["LANDMARKERS_RELEASE_BUNDLE"] = str(self.directory / "missing-bundle.json")
        result = subprocess.run(
            ["bash", str(SCRIPTS / "deploy-gke.sh")],
            cwd=ROOT,
            env=environment,
            capture_output=True,
            text=True,
        )
        assert result.returncode != 0
        assert "Release bundle failed" in result.stderr
        assert not (marker.exists())
