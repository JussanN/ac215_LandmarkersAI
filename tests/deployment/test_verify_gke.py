"""Offline check that GKE verification rejects a mismatched release image."""

import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "deployment/scripts"
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("verify_gke", SCRIPTS / "verify-gke.py")
verify_gke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify_gke)


class VerifyGkeTests(unittest.TestCase):
    def test_release_image_mismatch_is_rejected(self):
        images = {"research-desk": "registry/research-desk@sha256:expected"}
        deployment = {
            "spec": {"template": {"spec": {"containers": [{"image": "registry/research-desk@sha256:other"}]}}}
        }
        with patch.object(verify_gke, "kubectl", return_value=json.dumps(deployment)):
            with self.assertRaisesRegex(AssertionError, "research-desk does not use the release image"):
                verify_gke.verify_release_images(images)
