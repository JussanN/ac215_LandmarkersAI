"""Protect common-Compose ownership and stale-evidence boundaries without running Docker."""

import json  # Write small synthetic evidence files for selection tests.
from pathlib import Path  # Resolve scripts and temporary checkout paths.
import sys  # Import the standalone helpers from their repository location.
from tempfile import TemporaryDirectory  # Keep fixture evidence separate from actual runs.
import unittest  # Use Python's built-in runner for host-side checks.
from unittest.mock import Mock, patch  # Replace only Docker inspection and stack state.
import chroma_http_v3 as v3  # Importing the helper must not start or modify containers.

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "scripts")
)  # Make the repository's helper modules importable.


class AliasOwnershipTests(unittest.TestCase):  # Avoid replacing a teammate's service on the shared app-net.
    def setUp(self):  # Give every test a synthetic common application and separate Chroma bridge.
        self.repo = Path("/tmp/fixture-v3-checkout")  # Use an explicit fictitious checkout identity.
        self.config = {
            "name": "fixture-v3",
            "services": {"rag_service": {"networks": {"app-net": {}, v3.BRIDGE_KEY: {}}}},
            "networks": {"app-net": {"name": "app-net"}, v3.BRIDGE_KEY: {"name": "fixture-chroma_default"}},
        }  # Mirror the resolved Compose network structure.
        self.containers = {}  # Store only test-owned inspection records.
        self.networks = {
            "app-net": {"Containers": {}},
            "fixture-chroma_default": {"Containers": {}},
        }  # Start with empty DNS namespaces.
        self.enterContext(
            patch.object(v3, "docker_object", side_effect=self.inspect)
        )  # Keep all Docker calls inside the fixture.

    def inspect(self, kind, name, missing_ok=False):  # Return only explicit fixture resources.
        return (
            self.networks.get(name) if kind == "network" else self.containers[name]
        )  # Missing fixture networks remain genuinely absent.

    def add(
        self, identifier, network, alias, project="fixture-v3", service="rag_service", directory=None
    ):  # Model an attached service's actual Compose provenance.
        self.networks[network]["Containers"][identifier] = {
            "Name": identifier
        }  # Advertise the endpoint on this network.
        self.containers[identifier] = {
            "Name": "/" + identifier,
            "Config": {
                "Labels": {
                    "com.docker.compose.project": project,
                    "com.docker.compose.service": service,
                    "com.docker.compose.project.working_dir": directory or str(self.repo),
                }
            },
            "NetworkSettings": {"Networks": {network: {"Aliases": [alias]}}},
        }  # Supply the fields relevant to ownership and DNS.

    def test_current_checkout_old_rag_can_be_replaced(
        self,
    ):  # The transition may replace the earlier embedded service from this exact checkout.
        self.add("our-old-rag", "app-net", "rag_service")  # Represent the current common application service.
        self.add(
            "selected-chroma", "fixture-chroma_default", "chroma", project="fixture-chroma", service="chroma"
        )  # Represent the already verified database server.
        self.assertEqual(
            v3.alias_conflicts(self.config, "selected-chroma", self.repo), []
        )  # Both intended service owners may remain connected.

    def test_another_project_rag_alias_is_rejected(
        self,
    ):  # Shared app-net must not silently route requests to a teammate's different container.
        self.add(
            "teammate-rag", "app-net", "rag_service", project="another-project"
        )  # Create an ambiguous DNS name from another stack.
        self.assertEqual(
            v3.alias_conflicts(self.config, "selected-chroma", self.repo), ["teammate-rag"]
        )  # Return the exact conflict without stopping it.

    def test_same_project_name_from_another_checkout_is_rejected(
        self,
    ):  # Compose project names alone do not prove ownership.
        self.add(
            "other-checkout-rag", "app-net", "rag_service", directory="/tmp/other-checkout"
        )  # Model a coincidental project-name collision.
        self.assertEqual(
            v3.alias_conflicts(self.config, "selected-chroma", self.repo), ["other-checkout-rag"]
        )  # Require the current checkout's working-directory identity as well.

    def test_second_chroma_alias_is_rejected(
        self,
    ):  # The application must address the verified database server unambiguously.
        self.add(
            "unexpected-chroma", "fixture-chroma_default", "chroma", service="chroma"
        )  # Model another container claiming the selected server name.
        self.assertEqual(
            v3.alias_conflicts(self.config, "selected-chroma", self.repo), ["unexpected-chroma"]
        )  # Preserve the conflicting process for its owner to resolve.


class VerifiedStackTests(
    unittest.TestCase
):  # Prevent old passing evidence from authorizing a new unverified server configuration.
    def setUp(self):  # Prepare two small successful-check records with independent runtime identities.
        self.temporary = TemporaryDirectory()  # Use no real team artifacts in these boundary tests.
        self.addCleanup(self.temporary.cleanup)  # Remove the fixture evidence afterward.
        self.path = Path(self.temporary.name)  # Resolve the temporary evidence directory for this test instance.
        self.identities = {
            "chroma": {"id": "server-one", "started_at": "time-one"},
            "rag_http": {"id": "rag-one", "started_at": "time-one"},
        }  # Describe the currently observed standalone processes.
        self.integration = object.__new__(v3.V3Integration)  # Test the evidence gate independently of Docker setup.
        self.integration.stack = Mock()  # Supply only the stack interfaces this gate uses.
        self.integration.stack.running_identity.return_value = (
            self.identities
        )  # Make the mocked stack report the fixture's currently running service identities.
        self.integration.stack.selection.return_value = (
            "selection-one"  # Make the mocked stack report the configuration fingerprint expected by both records.
        )
        self.integration.state = {
            "last_check": str(self.path / "check.json"),
            "restart_check": str(self.path / "restart.json"),
        }  # Point to the explicit fixture records.
        self.check = {
            "status": "CHROMA_HTTP_AND_RETRIEVAL_PASSED",
            "selection": "selection-one",
            "containers": self.identities,
        }  # Match the selected image/configuration and actual processes.
        self.restart = {
            "status": "CHROMA_HTTP_RESTART_PASSED",
            "selection": "selection-one",
            "after": self.identities["chroma"],
        }  # Match the database process after its proven restart.

    def write(self):  # Persist each test's intended evidence state.
        (self.path / "check.json").write_text(json.dumps(self.check))  # Write the synthetic query-check result.
        (self.path / "restart.json").write_text(json.dumps(self.restart))  # Write the synthetic restart-check result.

    def test_matching_checks_allow_common_integration(
        self,
    ):  # Permit the next step when evidence and live services agree.
        self.write()  # Persist the matching query and restart fixtures before checking the gate.
        self.assertEqual(
            self.integration.require_verified_stack(), self.identities
        )  # Return the proven identities for the integration handoff.

    def test_changed_image_or_server_invalidates_previous_checks(
        self,
    ):  # A stale green check must not be reused after a material configuration change.
        for field in (
            "selection",
            "server",
        ):  # Exercise a changed configuration and a replacement server as independent stale-evidence cases.
            with self.subTest(field=field):  # Label which kind of drift should invalidate the stored successful checks.
                self.write()  # Reset the evidence to its original observed state.
                if field == "selection":  # Model configuration drift separately from a changed database process.
                    self.integration.stack.selection.return_value = (
                        "new-selection"  # Model a different image or Compose configuration.
                    )
                else:  # Keep configuration unchanged while replacing only the observed server identity.
                    # Restore the original configuration fingerprint for the server-replacement case.
                    self.integration.stack.selection.return_value = "selection-one"
                    self.integration.stack.running_identity.return_value = {
                        **self.identities,
                        "chroma": {"id": "server-two", "started_at": "time-two"},
                    }  # Model an unverified replacement server.
                with self.assertRaisesRegex(
                    v3.StackError, "no longer match"
                ):  # Require the evidence gate to reject results that no longer describe the selected live stack.
                    # Require another HTTP/restart check before changing common v3.
                    self.integration.require_verified_stack()


if __name__ == "__main__":  # Support direct invocation as well as unittest discovery.
    unittest.main()  # Run only isolated fixture checks.
