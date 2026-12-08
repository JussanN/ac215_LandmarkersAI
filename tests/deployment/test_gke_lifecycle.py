"""Offline checks for normal GKE updates versus explicit public reopening."""

import importlib.util
import os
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

    def test_public_reopen_manifest_renders_without_release_bundle(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "public.yaml"
            subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "render-locked.py"),
                    str(ROOT / "deployment/k8s/gke/gateway.yaml"),
                    str(output),
                    "--public-only",
                ],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            )
            documents = {item["kind"]: item for item in yaml.safe_load_all(output.read_text())}
            self.assertEqual(set(documents), {"Gateway", "HTTPRoute", "HealthCheckPolicy", "GCPBackendPolicy"})
            self.assertEqual(documents["Gateway"]["spec"]["addresses"][0]["value"], "landmarkers-gke-ip")
            self.assertEqual(documents["HTTPRoute"]["spec"]["hostnames"], ["landmarkersai.com"])
            self.assertNotIn("RELEASE_INJECTED", output.read_text())

    def test_default_undeploy_keeps_namespace_and_cluster(self):
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory)
            log = bin_dir / "calls.log"
            commands = {
                "uv": """#!/usr/bin/env bash
printf '%s\\n' 'gke_project=apcomp-215-508000' 'gke_zone=us-central1-a'
printf '%s\\n' 'gke_cluster=landmarkers' 'gke_namespace=landmarkers'
printf '%s\\n' 'gke_address=landmarkers-gke-ip'
""",
                "gcloud": """#!/usr/bin/env bash
printf 'gcloud %s\\n' "$*" >> "$MOCK_LOG"
case "$*" in
  'container clusters list'*) printf 'landmarkers\\tus-central1-a\\n' ;;
  'compute addresses list'*) printf 'landmarkers-gke-ip\\t34.49.244.58\\n' ;;
esac
""",
                "kubectl": """#!/usr/bin/env bash
printf 'kubectl %s\\n' "$*" >> "$MOCK_LOG"
if [[ "$*" == 'config current-context' ]]; then
  printf 'gke_apcomp-215-508000_us-central1-a_landmarkers\\n'
fi
""",
            }
            for name, content in commands.items():
                command = bin_dir / name
                command.write_text(content)
                command.chmod(0o755)
            environment = os.environ.copy()
            environment.update(PATH=f"{bin_dir}:{environment['PATH']}", MOCK_LOG=str(log))
            subprocess.run(
                ["bash", str(SCRIPTS / "undeploy-gke.sh")],
                cwd=ROOT,
                env=environment,
                check=True,
                capture_output=True,
                text=True,
            )
            calls = log.read_text()
            self.assertIn("delete httproute/landmarkers gateway/landmarkers", calls)
            self.assertNotIn("delete namespace", calls)
            self.assertNotIn("clusters delete", calls)

    def test_reopen_waits_for_public_https(self):
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory)
            count = bin_dir / "curl-count"
            commands = {
                "uv": """#!/usr/bin/env bash
if [[ "$*" == *production-target.py* ]]; then
  printf '%s\\n' 'gke_project=apcomp-215-508000' 'gke_zone=us-central1-a'
  printf '%s\\n' 'gke_cluster=landmarkers' 'gke_namespace=landmarkers'
  printf '%s\\n' 'gke_address=landmarkers-gke-ip' 'gke_hostname=landmarkersai.com'
  printf '%s\\n' 'gke_certificate=landmarkersai-com' 'gke_certificate_map=landmarkersai-com-map'
fi
""",
                "gcloud": """#!/usr/bin/env bash
case "$*" in
  *'certificates describe'*) printf 'ACTIVE\\n' ;;
  *'addresses describe'*) printf '34.49.244.58\\n' ;;
esac
""",
                "kubectl": """#!/usr/bin/env bash
case "$*" in
  'config current-context') printf 'gke_apcomp-215-508000_us-central1-a_landmarkers\\n' ;;
  *'get namespace landmarkers'*) printf 'namespace/landmarkers\\n' ;;
esac
""",
                "curl": """#!/usr/bin/env bash
count=$(cat "$MOCK_CURL_COUNT" 2>/dev/null || printf 0)
count=$((count + 1))
printf '%s' "$count" > "$MOCK_CURL_COUNT"
if [[ "$count" == 1 ]]; then exit 35; fi
printf '200'
""",
                "sleep": "#!/usr/bin/env bash\nexit 0\n",
            }
            for name, content in commands.items():
                command = bin_dir / name
                command.write_text(content)
                command.chmod(0o755)
            environment = os.environ.copy()
            environment.update(PATH=f"{bin_dir}:{environment['PATH']}", MOCK_CURL_COUNT=str(count))
            result = subprocess.run(
                ["bash", str(SCRIPTS / "reopen-gke.sh"), "--confirm-reopen", "landmarkersai.com"],
                cwd=ROOT,
                env=environment,
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertEqual(count.read_text(), "2")
            self.assertIn("Public Desk: https://landmarkersai.com/", result.stdout)


if __name__ == "__main__":
    unittest.main()
