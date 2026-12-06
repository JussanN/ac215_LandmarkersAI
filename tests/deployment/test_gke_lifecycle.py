"""Offline checks for normal GKE updates versus explicit public reopening."""

import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "deployment/scripts"
spec = importlib.util.spec_from_file_location("check_gke_live", SCRIPTS / "check-gke-live.py")
live = importlib.util.module_from_spec(spec)
spec.loader.exec_module(live)


def live_resources():
    namespace = {"metadata": {"name": "landmarkers"}, "status": {"phase": "Active"}}
    gateway = {
        "metadata": {"annotations": {"networking.gke.io/certmap": "landmarkersai-com-map"}},
        "spec": {
            "gatewayClassName": "gke-l7-global-external-managed",
            "addresses": [{"type": "NamedAddress", "value": "landmarkers-gke-ip"}],
            "listeners": [{"name": "https", "hostname": "landmarkersai.com", "protocol": "HTTPS", "port": 443}],
        },
    }
    route = {
        "metadata": {},
        "spec": {
            "hostnames": ["landmarkersai.com"],
            "parentRefs": [{"name": "landmarkers", "sectionName": "https"}],
            "rules": [{"backendRefs": [{"name": "research-desk", "port": 18100}]}],
        },
    }
    return namespace, gateway, route


class GkeLifecycleTests(unittest.TestCase):
    def test_normal_update_requires_existing_public_route(self):
        namespace, gateway, route = live_resources()
        with patch.object(live, "get_resource", side_effect=[namespace, gateway, route]):
            live.require_live()
        with patch.object(
            live, "get_resource", side_effect=[namespace, gateway, subprocess.CalledProcessError(1, "kubectl")]
        ):
            with self.assertRaises(subprocess.CalledProcessError):
                live.require_live()
        route["metadata"]["deletionTimestamp"] = "2026-12-05T00:00:00Z"
        with patch.object(live, "get_resource", side_effect=[namespace, gateway, route]):
            with self.assertRaisesRegex(ValueError, "being deleted"):
                live.require_live()

    def test_normal_update_rejects_wrong_public_target(self):
        namespace, gateway, route = live_resources()
        route["spec"]["hostnames"] = ["other.example"]
        with patch.object(live, "get_resource", side_effect=[namespace, gateway, route]):
            with self.assertRaisesRegex(ValueError, "unexpected hostname"):
                live.require_live()

    def test_app_selection_excludes_namespace_gateway_and_route(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "full.yaml"
            output = Path(directory) / "app.yaml"
            resources = [
                {"kind": kind, "metadata": {"name": kind.lower()}}
                for kind in ("Namespace", "Gateway", "HTTPRoute", "ConfigMap", "Deployment", "Service")
            ]
            source.write_text(yaml.safe_dump_all(resources))
            subprocess.run(
                [sys.executable, str(SCRIPTS / "select-gke-app.py"), str(source), str(output)],
                check=True,
                capture_output=True,
                text=True,
            )
            kinds = {item["kind"] for item in yaml.safe_load_all(output.read_text())}
            self.assertEqual(kinds, {"ConfigMap", "Deployment", "Service"})

    def test_reopen_requires_explicit_confirmation_before_cloud_calls(self):
        result = subprocess.run(
            ["bash", str(SCRIPTS / "reopen-gke.sh")],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("--confirm-reopen landmarkersai.com", result.stderr)


if __name__ == "__main__":
    unittest.main()
