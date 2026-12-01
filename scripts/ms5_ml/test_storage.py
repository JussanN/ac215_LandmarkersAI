"""Exercise snapshot pinning and release order without a cloud account."""

import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from scripts.ms5_ml import storage


class ReleaseStorageTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(storage, "STATE", self.folder / "input.json"))
        self.enterContext(patch.dict(os.environ, {
            "PREPARED_DATA_URI": "gs://test-bucket/prepared", "MODEL_RELEASE_ROOT": "gs://test-bucket/releases",
            "RELEASE_ID": "test-123",
        }))

    def test_download_uses_captured_generation(self):
        gcloud = Mock(side_effect=["147", "958", None])
        with patch.object(storage, "gcloud", gcloud), patch("builtins.print"):
            storage.snapshot()
            storage.download(self.folder)
        gcloud.assert_called_with(
            "cp", "gs://test-bucket/prepared/lpc_permits.csv#147", self.folder / "lpc_permits.csv"
        )
        self.assertEqual(storage.STATE.read_bytes(), (self.folder / "model-source.json").read_bytes())

    def test_publish_creates_gate_last_and_never_overwrites(self):
        (self.folder / "model").mkdir()
        model = self.folder / "model/model.cbm"
        model.write_bytes(b"candidate bytes")
        report = self.folder / "model-gate.json"
        report.write_text(json.dumps({
            "passed": True, "release_id": "test-123",
            "files": {model.name: hashlib.sha256(model.read_bytes()).hexdigest()},
        }))
        (self.folder / "model-source.json").write_text("{}")
        with patch.object(storage, "gcloud") as client:
            uri = storage.publish(self.folder)
        self.assertEqual(uri, "gs://test-bucket/releases/test-123/model")
        calls = [call.args for call in client.call_args_list]
        self.assertTrue(all(argv[:2] == ("cp", "--if-generation-match=0") for argv in calls))
        self.assertEqual([argv[-1] for argv in calls], [
            "gs://test-bucket/releases/test-123/source.json", f"{uri}/model.cbm", f"{uri}/model-gate.json",
        ])
        with patch.object(storage, "gcloud", side_effect=subprocess.CalledProcessError(1, "gcloud")) as client:
            with self.assertRaises(subprocess.CalledProcessError):
                storage.publish(self.folder)
        self.assertEqual(client.call_count, 1)

    def test_failed_report_cannot_publish(self):
        (self.folder / "model-gate.json").write_text('{"passed":false}')
        with patch.object(storage, "gcloud") as client, self.assertRaises(ValueError):
            storage.publish(self.folder)
        client.assert_not_called()
