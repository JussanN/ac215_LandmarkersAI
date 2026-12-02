# Describe the boundary and purpose of this test module for readers and test discovery.
"""Validate the live service URLs and browser entry point without starting paid services."""

# Encode and decode the JSON exchanged across the service boundary.
import json

# Locate repository fixtures relative to the installed test or service module.
from pathlib import Path

# Locate the Docker executable before attempting the Compose check.
import shutil

# Read the effective Compose configuration using the Docker CLI.
import subprocess

# Provide test discovery, lifecycle hooks and assertions.
import unittest

# Resolve the repository root independently of the caller's working directory.
ROOT = Path(__file__).resolve().parents[2]


# Run only when a Docker CLI is available to render the Compose project.
@unittest.skipUnless(shutil.which("docker"), "requires the Docker CLI and Compose v2")
# Check service names, DNS targets, index configuration and browser ports in the rendered Compose project.
class ComposeWiringTests(unittest.TestCase):
    # Live routes match container ports.
    def test_live_routes_match_container_ports(self):
        # Ask Compose to resolve substitutions and profiles before inspecting service wiring.
        rendered = subprocess.check_output(
            # Render all profiles from this repository's docker-compose.yml.
            [
                "docker",
                "compose",
                "--profile",
                "*",
                "-f",
                str(ROOT / "docker-compose.yml"),
                # Request machine-readable JSON for deterministic assertions.
                "config",
                "--format",
                "json",
            ],
            # Resolve repository-relative paths from the project root and return decoded text.
            cwd=ROOT,
            text=True,
            # Finish the read-only Compose configuration command.
        )
        # Use the effective configuration to verify which services start and how they find one another.
        # Extract the resolved service definitions from the full project configuration.
        services = json.loads(rendered)["services"]
        # Identify services that start by default without enabling an optional profile.
        active = {name for name, service in services.items() if not service.get("profiles")}
        # Compare active with the expected value {"research-desk", "orchestrator", "rag_service", "property_resolver"}.
        self.assertEqual(active, {"research-desk", "orchestrator", "rag_service", "property_resolver"})
        # Inspect the service that serves the browser and forwards analysis requests.
        desk = services["research-desk"]
        # Compare desk.environment.DESK_MODE with the expected value "live".
        self.assertEqual(desk["environment"]["DESK_MODE"], "live")
        # Compare desk.ports[0].host_ip with the expected value "127.0.0.1".
        self.assertEqual(desk["ports"][0]["host_ip"], "127.0.0.1")
        # Compare string form of desk.ports[0].published with the expected value "18100".
        self.assertEqual(str(desk["ports"][0]["published"]), "18100")
        # Compare desk.environment.DESK_ANALYZE_URL with the expected value "http://orchestrator:8080/analyze".
        self.assertEqual(desk["environment"]["DESK_ANALYZE_URL"], "http://orchestrator:8080/analyze")
        # Inspect the addresses the orchestrator uses for the resolver and RAG services.
        orchestrator = services["orchestrator"]["environment"]
        # Compare orchestrator.PROPERTY_RESOLVER_URL with the expected value "http://property_resolver:8000/resolve".
        self.assertEqual(orchestrator["PROPERTY_RESOLVER_URL"], "http://property_resolver:8000/resolve")
        # Compare orchestrator.RAG_SERVICE_URL with the expected value "http://rag_service:8001/query".
        self.assertEqual(orchestrator["RAG_SERVICE_URL"], "http://rag_service:8001/query")
        # Compare services.rag_service.environment.CHROMA_REQUIRE_HTTP with the expected value "0".
        self.assertEqual(services["rag_service"]["environment"]["CHROMA_REQUIRE_HTTP"], "0")
        # Require a truthy value for services.rag_service.environment.RAG_MANIFEST_GENERATION.
        self.assertTrue(services["rag_service"]["environment"]["RAG_MANIFEST_GENERATION"])


# Support running this module directly as well as through unittest discovery.
if __name__ == "__main__":
    # Discover the test methods in this module and report any contract failures.
    unittest.main()
