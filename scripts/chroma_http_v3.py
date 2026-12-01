"""Connect this checkout's common v3 rag_service to the verified separate Chroma server."""

import argparse  # Keep starting, checking, inspecting, and stopping explicit.
import json  # Serialize generated YAML values and compact integration evidence.
import os  # Keep the user's UID/GID and selected project explicit.
from pathlib import Path  # Resolve every generated file under the current checkout.
import re  # Validate Compose capabilities and explicit caller identifiers.
import socket  # Detect an unrelated process occupying the selected host port.
import subprocess  # Execute a probe inside the existing caller without altering its environment.
import time  # Bound application readiness polling.
import urllib.request  # Check the application API using only the Python standard library.

from chroma_http_stack import (
    Stack,
    StackError,
    OWNER_LABEL,
    COUNTS,
    docker_object,
    read_json,
    write_json,
    run,
    sha256,
    object_hash,
    now,
    validate_retrieval,
)  # Reuse the verified artifact/image selection.

V3_LABEL = "org.landmarkersai.chroma-http.v3-selection"  # Distinguish this new common-Compose integration from the earlier embedded handoff.  # noqa: E501
BRIDGE_KEY = "chroma_http_bridge"  # Add one external bridge while retaining the base application's networks.


def runtime_environment(state):  # Replace the earlier embedded RAG environment with an explicit server connection.
    return {
        "HOME": "/tmp/rag-home",
        "UV_CACHE_DIR": "/tmp/uv-cache",
        "PYTHONUNBUFFERED": "1",  # Give the container writable home/cache paths and stream Python logs immediately.
        "ANONYMIZED_TELEMETRY": "False",
        "PORT": "8001",
        "CHROMA_REQUIRE_HTTP": "1",  # Disable Chroma telemetry, select the application port, and require a real HTTP backend.  # noqa: E501
        "CHROMA_SERVER_HOST": "chroma",
        "CHROMA_SERVER_PORT": "8000",
        "CHROMA_SERVER_SSL": "0",  # Address the separate Chroma service through its Compose hostname and internal port.
        "CHROMA_INDEX_MANIFEST": "/work/server/index/manifest.json",
        "RAG_REQUIRE_INDEX": "1",  # Expose the selected manifest and require an existing index instead of silently creating one.  # noqa: E501
        "GOOGLE_APPLICATION_CREDENTIALS": "/credentials/adc.json",
        "GCP_PROJECT": state[
            "project"
        ],  # Mount existing user ADC for optional generation and select its Google Cloud project.
        "RAG_GCP_PROJECT": state["project"],
        "GCP_LOCATION": state[
            "generation_location"
        ],  # Keep RAG project and Gemini location aligned with the recorded standalone session.
        "GENERATIVE_MODEL": state["generation_model"],
    }  # Preserve the existing optional Gemini configuration.


def overlay_text(
    state, selection, port, networks=None
):  # Generate a reviewable override without editing the common Compose file.
    volumes = []  # Give RAG its manifest, query-embedding cache, and optional Gemini credentials.
    for source, destination, readonly in (
        (state["work_dir"], "/work", True),
        (state["cache_dir"], "/tmp/rag-home/.cache/chroma", False),
        (state["adc_file"], "/credentials/adc.json", True),
    ):  # Specify the index, model-cache, and credential mounts with their required access modes.
        volumes.append(
            {
                "type": "bind",
                "source": source,
                "target": destination,
                "read_only": readonly,
                "bind": {"create_host_path": False},
            }
        )  # Fail on a missing host path rather than silently creating a directory.
    fields = [
        ("image", json.dumps(state["image_id"])),
        ("build", "!reset null"),  # Select the exact verified image and remove any inherited source-build instruction.
        ("container_name", "!reset null"),
        (
            "env_file",
            "!reset []",
        ),  # Avoid an inherited fixed container name or environment file changing the selection.
        (
            "environment",
            "!override " + json.dumps(runtime_environment(state)),
        ),  # Replace the environment completely instead of merging old embedded-mode settings.
        (
            "volumes",
            "!override " + json.dumps(volumes),
        ),  # Use only the explicit index, cache, and ADC bind mounts prepared above.
        (
            "ports",
            "!override " + json.dumps([f"127.0.0.1:{port}:8001"]),
        ),  # Expose the application solely on the chosen loopback host port.
        ("user", json.dumps(f"{os.getuid()}:{os.getgid()}")),
        ("pull_policy", "never"),
        ("init", "true"),  # Keep host file ownership, use the already built image, and reap child processes.
        (
            "command",
            json.dumps(["uv", "run", "--no-sync", "python", "-m", "src.app"]),
        ),  # Run the application with its installed locked dependencies rather than resynchronizing packages.
        ("labels", json.dumps({OWNER_LABEL: state["owner"], V3_LABEL: selection})),
    ]  # Replace only the intended RAG service fields.
    if networks is not None:  # The first parse discovers the base service's resolved networks.
        selected = {
            **networks,
            BRIDGE_KEY: {"aliases": ["rag_service"]},
        }  # Keep all original networks and add the existing Chroma bridge.
        fields.append(("networks", "!override " + json.dumps(selected)))  # Prevent list-merging ambiguity in Compose.
    text = "# Generated by chroma_http_v3.py; use with this checkout's docker-compose.yml.\nservices:\n  rag_service:\n"  # Keep the override purpose visible to reviewers.  # noqa: E501
    text += "".join(
        f"    {key}: {value}\n" for key, value in fields
    )  # Use JSON scalars/objects as valid, safely quoted YAML values.
    if networks is not None:  # The standalone stack already owns this network and Chroma process.
        text += (
            "networks:\n  "
            + BRIDGE_KEY
            + ":\n    external: true\n    name: "
            + json.dumps(state["owner"] + "_default")
            + "\n"
        )  # Attach RAG without starting another Chroma against the same files.
    return text  # Return only generated configuration, never credential contents.


def resolved_networks(config):  # Resolve logical Compose keys to Docker's actual network names.
    result = {}  # Keep the mapping for alias checks and caller validation.
    for key in config["services"]["rag_service"].get(
        "networks", {}
    ):  # Inspect every network that Compose associates with the common RAG application.
        name = config.get("networks", {}).get(key, {}).get("name")  # Read the name emitted by Compose itself.
        if not name:  # Require a concrete Docker network name before resolving peers or aliases.
            raise StackError(
                f"Compose did not resolve the actual network name for {key}."
            )  # Report the unresolved Compose key so the network definition can be corrected.
        result[key] = name  # Retain both the logical application network and external bridge.
    if not result:  # Reject a service definition that leaves no network path for an application caller.
        raise StackError(
            "The common rag_service has no network for its caller."
        )  # Identify the missing connection before attempting to replace a running service.
    return result  # Return the logical-to-actual network map used by later container checks.


def alias_conflicts(
    config, server_id, repo
):  # Reject ambiguous service DNS before replacing the current checkout's RAG service.
    conflicts = set()  # Report only container names, avoiding unrelated environment values.
    for key, name in resolved_networks(
        config
    ).items():  # Check aliases on every network the common RAG container will join.
        network = docker_object(
            "network", name, missing_ok=True
        )  # An application network may not exist until first startup.
        for identifier, endpoint in (
            (network or {}).get("Containers", {}).items()
        ):  # Inspect only the endpoints attached to the particular selected network.
            container = docker_object(
                "container", identifier
            )  # Inspect only containers already attached to a selected network.
            labels = (
                container.get("Config", {}).get("Labels") or {}
            )  # Determine which Compose project owns the service.
            aliases = (
                container.get("NetworkSettings", {}).get("Networks", {}).get(name, {}).get("Aliases") or []
            )  # Inspect the names that Docker DNS will resolve.
            own_rag = (
                labels.get("com.docker.compose.project") == config["name"]
                and labels.get("com.docker.compose.service") == "rag_service"
            )  # Compose may replace its own current service.
            working_dir = labels.get(
                "com.docker.compose.project.working_dir"
            )  # Verify that the project label belongs to this checkout.
            own_rag = (
                own_rag and bool(working_dir) and Path(working_dir).resolve() == Path(repo).resolve()
            )  # Prevent a coincident project name from claiming another checkout's service.
            if ("rag_service" in aliases and not own_rag) or (
                key == BRIDGE_KEY and "chroma" in aliases and identifier != server_id
            ):  # Flag another RAG owner or a second Chroma container claiming the selected DNS alias.
                conflicts.add(
                    container.get("Name", endpoint.get("Name", identifier[:12])).lstrip("/")
                )  # Identify the exact conflicting service for coordination.
    return sorted(conflicts)  # Do not stop or disconnect another project's container automatically.


class V3Integration:  # Manage the common v3 RAG service while reusing the separately verified database stack.
    def __init__(self, repo, port=18002):  # Reuse the verified standalone stack's state and artifacts.
        self.stack = Stack(repo)  # Require an initialized separate-server session in this checkout.
        self.repo, self.state = self.stack.repo, self.stack.state  # Keep source and runtime paths consistent.
        self.base = self.repo / "docker-compose.yml"  # Preserve the team's common Compose file.
        self.override = self.repo / "var/chroma-http/compose.v3.yml"  # Keep machine-specific mounts outside Git.
        self.port = int(self.state.get("v3_port", port))  # Reuse the selected common RAG host port on later checks.
        if not 1024 <= self.port <= 65535:  # Keep the published application port within the nonprivileged TCP range.
            raise StackError(
                "The common RAG host port must be between 1024 and 65535."
            )  # Stop before generating an invalid or privileged host-port binding.
        self.command = [
            "docker",
            "compose",
            "--project-directory",
            str(self.repo),
            "-f",
            str(self.base),
            "-f",
            str(self.override),
        ]  # Address only this checkout's common service.

    def invoke(
        self, *arguments, timeout=300, log=None
    ):  # Keep Compose interpolation private and the shared project explicit.
        return run(
            [*self.command, *arguments],
            cwd=self.repo,
            env={**os.environ, "GCP_PROJECT": self.state["project"]},
            timeout=timeout,
            log=log,
        )  # Pass the selected project for Compose interpolation without modifying the parent environment.

    def selection(self):  # Bind the integration to the verified stack and current base Compose file.
        return object_hash(
            {"stack": self.stack.selection(), "base_compose": sha256(self.base), "port": self.port}
        )  # Hash the standalone selection, original Compose file, and host port as one integration identity.

    def require_verified_stack(self):  # Do not connect the common application to an untested or changed server.
        identities = self.stack.running_identity()  # Verify both standalone service identities and the built image.
        check_path = Path(self.state.get("last_check", "/missing"))  # Locate the observed HTTP query result.
        restart_path = Path(self.state.get("restart_check", "/missing"))  # Locate the observed restart result.
        if (
            not check_path.is_file() or not restart_path.is_file()
        ):  # Require both query and restart evidence files before reusing the standalone services.
            raise StackError(
                "Run the standalone check and restart-check before starting the common v3 integration."
            )  # Point the user to the prerequisites that produce the missing evidence.
        check, restart = read_json(check_path), read_json(
            restart_path
        )  # Inspect actual previous results rather than inferring success from a command history.
        if (
            check.get("status") != "CHROMA_HTTP_AND_RETRIEVAL_PASSED"
            or restart.get("status") != "CHROMA_HTTP_RESTART_PASSED"
            or check.get("selection") != self.stack.selection()
            or restart.get("selection") != self.stack.selection()
            or check.get("containers") != identities
            or restart.get("after") != identities["chroma"]
        ):  # Match statuses, configuration fingerprints, and live container identities across both checks.
            raise StackError(
                "The standalone checks no longer match the running server; repeat check and restart-check."
            )  # Require fresh verification when an earlier successful check no longer describes the running stack.
        return identities  # Use the confirmed server identity for alias and evidence checks.

    def prepare(self):  # Resolve the base networks and then create a strict HTTP override.
        self.stack.require_image()  # Keep application source, SDK version, and image identity aligned.
        if (
            not self.base.is_file() or not Path(self.state["adc_file"]).is_file()
        ):  # Require the base Compose file and the selected credential mount to exist.
            raise StackError(
                "The common Compose file or selected ADC mount is missing."
            )  # Stop before Compose could resolve a missing file or create an unintended mount.
        version = run(
            ["docker", "compose", "version", "--short"], timeout=30
        ).stdout.strip()  # Require the override/reset support used below.
        match = re.search(
            r"(\d+)\.(\d+)\.(\d+)", version
        )  # Extract the semantic version from the Compose command output.
        if not match or tuple(map(int, match.groups())) < (
            2,
            24,
            4,
        ):  # Require the Compose release that supports the strict override/reset syntax used below.
            raise StackError(
                "The common v3 override requires Docker Compose 2.24.4 or newer."
            )  # Explain the tooling prerequisite before generating an unsupported configuration.
        self.override.parent.mkdir(parents=True, exist_ok=True)  # Create only the ignored runtime directory.
        self.override.write_text(
            overlay_text(self.state, self.selection(), self.port), encoding="utf-8"
        )  # Remove obsolete RAG env_file/mounts before reading base networking.
        base_config = json.loads(
            self.invoke("config", "--format", "json", timeout=60).stdout
        )  # Never print the full resolved configuration because unrelated services may carry secrets.
        base_networks = base_config["services"]["rag_service"].get(
            "networks", {}
        )  # Preserve the original service's network options.
        if BRIDGE_KEY in base_networks or BRIDGE_KEY in base_config.get(
            "networks", {}
        ):  # Avoid silently replacing a bridge that another integration already defined.
            raise StackError(
                "The base Compose already defines chroma_http_bridge; inspect that integration before applying this helper."  # noqa: E501
            )  # Keep an existing bridge definition visible for deliberate reconciliation.
        if not base_networks:  # Require an application-side network in addition to the new database bridge.
            raise StackError(
                "The base rag_service has no application network."
            )  # Reject a configuration that would isolate RAG from its orchestrator.
        self.override.write_text(
            overlay_text(self.state, self.selection(), self.port, base_networks), encoding="utf-8"
        )  # Add only the already-running Chroma bridge.
        config = json.loads(
            self.invoke("config", "--format", "json", timeout=60).stdout
        )  # Check the exact combined configuration.
        service = config["services"]["rag_service"]  # Limit validation and changes to the intended application service.
        if (
            service.get("environment") != runtime_environment(self.state)
            or service.get("build")
            or service.get("env_file")
            or service.get("image") != self.state["image_id"]
        ):  # Check that the final resolved service has no stale environment/build inputs or different image.
            raise StackError(
                "Compose retained old RAG settings or failed to select the pinned HTTP image."
            )  # Stop if Compose merging retained settings that would change the intended runtime.
        if (
            resolved_networks(config).get(BRIDGE_KEY) != self.state["owner"] + "_default"
        ):  # Confirm the bridge references the verified standalone stack rather than another database network.
            raise StackError(
                "The common RAG service did not join the selected Chroma network."
            )  # Report an incorrectly resolved bridge before starting the common service.
        return config  # Return only an in-memory object; leave unrelated service values private.

    def actual_container(self, config):  # Verify the concrete common RAG service before testing or reporting success.
        identifiers = self.invoke(
            "ps", "--all", "--quiet", "rag_service", timeout=30
        ).stdout.split()  # Ask this checkout's Compose project which container currently implements rag_service.
        if (
            len(identifiers) != 1
        ):  # Require exactly one container rather than guessing among missing or duplicate services.
            raise StackError(
                "Expected one common rag_service container; run start and inspect its log."
            )  # Keep ambiguous container selection from producing misleading integration evidence.
        container = docker_object(
            "container", identifiers[0]
        )  # Inspect the service selected by the common Compose project.
        labels = (
            container.get("Config", {}).get("Labels") or {}
        )  # Read the container's provenance labels without exposing unrelated environment values.
        if (
            labels.get("com.docker.compose.project") != config["name"]
            or labels.get("com.docker.compose.service") != "rag_service"
            or Path(labels.get("com.docker.compose.project.working_dir", "/missing")).resolve() != self.repo
            or labels.get(OWNER_LABEL) != self.state["owner"]
            or labels.get(V3_LABEL) != self.selection()
            or container.get("Image") != self.state["image_id"]
        ):  # Match the project, service, checkout, owner, selection fingerprint, and immutable image.
            raise StackError(
                "The common RAG container does not match this checkout's selected HTTP integration."
            )  # Reject a container from another checkout or a previous application selection.
        if not container.get("State", {}).get(
            "Running"
        ):  # Require an active process before attempting an HTTP readiness or retrieval request.
            raise StackError(
                "The common rag_service is stopped; inspect its startup log."
            )  # Distinguish a stopped service from a successful network integration.
        environment = dict(
            item.split("=", 1) for item in container.get("Config", {}).get("Env", []) if "=" in item
        )  # Compare selected settings without printing credential paths or unrelated values.
        if any(
            environment.get(key) != value for key, value in runtime_environment(self.state).items()
        ):  # Compare only the required runtime variables against the selected HTTP configuration.
            raise StackError(
                "The running common RAG container retained different environment settings."
            )  # Reject a running container whose environment still selects a different runtime.
        mounts = {
            item["Destination"]: item for item in container.get("Mounts", [])
        }  # Inspect the actual bind mounts, not just the generated Compose file.
        expected_mounts = {
            "/work": (self.state["work_dir"], False),
            "/tmp/rag-home/.cache/chroma": (self.state["cache_dir"], True),
            "/credentials/adc.json": (self.state["adc_file"], False),
        }  # Require a read-only index/manifest and ADC mount plus a writable query-model cache.
        for destination, (
            source,
            writable,
        ) in (
            expected_mounts.items()
        ):  # Validate the actual source path and access mode at each required container destination.
            mount = mounts.get(
                destination, {}
            )  # Treat a missing destination as a mismatch instead of assuming Compose applied it.
            if (
                mount.get("Type") != "bind" or mount.get("Source") != source or mount.get("RW") is not writable
            ):  # Require an exact bind-mount type, source, and read/write setting.
                raise StackError(
                    "The running common RAG container uses different index, cache, or credential mounts."
                )  # Stop when actual file access differs from the reviewed mount configuration.
        networks = container.get("NetworkSettings", {}).get(
            "Networks", {}
        )  # Confirm that the application actually joined both sides of the connection.
        if not set(resolved_networks(config).values()).issubset(
            networks
        ):  # Require all resolved application and Chroma networks to be present on the running container.
            raise StackError(
                "The running common RAG container did not join its required networks."
            )  # Detect a container that started but did not join the expected networking paths.
        bindings = (
            container.get("HostConfig", {}).get("PortBindings", {}).get("8001/tcp", [])
        )  # Read the actual Docker publication for the RAG application's internal port.
        if bindings != [
            {"HostIp": "127.0.0.1", "HostPort": str(self.port)}
        ]:  # Require exactly the intended loopback binding rather than an unplanned public listener.
            raise StackError(
                "The common RAG host-port binding differs from the selected loopback port."
            )  # Keep a different host-port exposure from inheriting this integration's evidence.
        return container  # Return the inspected container only after identity, state, mounts, and networks pass.

    def start(self):  # Replace only this checkout's common rag_service after standalone verification.
        identities = self.require_verified_stack()  # Require evidence before routing the common application to Chroma.
        config = self.prepare()  # Produce a fully resolved, reviewed override.
        conflicts = alias_conflicts(
            config, identities["chroma"]["id"], self.repo
        )  # Look for conflicting service names before changing the common RAG container.
        if conflicts:  # Stop if Docker DNS could route a caller to a different service owner.
            raise StackError(
                "Conflicting service aliases on the selected network: " + ", ".join(conflicts)
            )  # Name the conflicting containers so their owners can coordinate the correction.
        existing = self.invoke(
            "ps", "--all", "--quiet", "rag_service", timeout=30
        ).stdout.split()  # Identify a service Compose may replace.
        if existing:  # Check provenance before Compose is allowed to replace an already existing service.
            old = docker_object(
                "container", existing[0]
            )  # Check provenance even if the old service predates this bundle.
            labels = (
                old.get("Config", {}).get("Labels") or {}
            )  # Read the old service's ownership metadata for the replacement decision.
            if (
                len(existing) != 1
                or labels.get("com.docker.compose.project") != config["name"]
                or labels.get("com.docker.compose.service") != "rag_service"
                or Path(labels.get("com.docker.compose.project.working_dir", "/missing")).resolve() != self.repo
            ):  # Permit replacement only for one rag_service belonging to this project and checkout.
                raise StackError(
                    "The existing common RAG container belongs to another checkout; inspect its owner first."
                )  # Protect another checkout even when its Compose project name happens to match.
        previous_binding = (
            old.get("HostConfig", {}).get("PortBindings", {}).get("8001/tcp", []) if existing else []
        )  # Determine whether the current service itself owns the desired host port.
        owns_port = bool(
            existing
            and old.get("State", {}).get("Running")
            and any(item.get("HostPort") == str(self.port) for item in previous_binding)
        )  # Only the intended replacement container may hold the port already.
        if not owns_port:  # Do not treat an unrelated occupied port as permission to stop its process.
            with socket.socket() as probe:  # Use a short-lived local socket to check whether the selected host port is available.  # noqa: E501
                try:  # Test port availability without stopping any process that might already own it.
                    probe.bind(
                        ("127.0.0.1", self.port)
                    )  # Attempt the same loopback bind that the generated Compose service will request.
                except (
                    OSError
                ) as error:  # Treat a bind failure as a host-port conflict that needs an explicit correction.
                    raise StackError(
                        f"Host port {self.port} is occupied by another service."
                    ) from error  # Report the occupied port while preserving the underlying operating-system error.
        directory = self.stack.attempt("v3-start")  # Retain the exact operation's diagnostic log.
        self.invoke(
            "up", "--detach", "--no-deps", "--no-build", "rag_service", log=directory / "start.log"
        )  # Leave the orchestrator, model, resolver, and standalone Chroma untouched.
        container = self.actual_container(config)  # Require the newly selected container and its exact image.
        self.state.update(
            v3_port=self.port, v3_project=config["name"], v3_container_id=container["Id"], v3_selection=self.selection()
        )  # Save only the explicit local integration identity.
        self.stack.save()  # Retain the selection for the later check and targeted stop.
        print(
            json.dumps(
                {
                    "status": "V3_RAG_HTTP_STARTED",
                    "url": f"http://127.0.0.1:{self.port}",
                    "caller_url": "http://rag_service:8001/retrieve",
                    "next": "Run check; startup alone is not successful retrieval.",
                },
                indent=2,
            )
        )  # Report startup and usable local addresses while leaving successful retrieval for the check step.

    def identity(self, config):  # Capture the processes participating in this exact integration check.
        server = self.stack.running_identity()["chroma"]  # Keep the established Chroma server in the evidence chain.
        rag = self.actual_container(config)  # Verify the common v3 RAG container.
        return {
            "chroma": server,
            "rag_service": {"id": rag["Id"], "started_at": rag["State"]["StartedAt"]},
        }  # Bind later evidence to the concrete database and common-RAG process identities.

    def check(self):  # Prove common v3 now queries the separate Chroma service.
        config = self.prepare()  # Revalidate the combined configuration against current files.
        identities = self.identity(config)  # Bind the test to the currently running server and application.
        deadline = time.monotonic() + 120  # Allow a bounded startup interval.
        while True:  # Poll readiness until it succeeds or the explicit startup deadline is reached.
            try:  # Retry transient connection errors while the common application starts.
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{self.port}/health", timeout=5
                ) as response:  # Contact this checkout's published health route with a short per-request timeout.
                    health = json.load(response)  # Require valid application readiness JSON.
                if (
                    health.get("connection_mode") != "http" or health.get("count") != COUNTS["total"]
                ):  # Require the expected HTTP-backed collection and record count before querying it.
                    raise StackError(
                        "Common RAG readiness does not describe the HTTP collection."
                    )  # Reject an application that responds but describes embedded mode or a different collection size.
                break  # Leave readiness polling once the live collection checks succeed.
            except OSError:  # Handle unavailable sockets and HTTP connection errors during startup.
                if (
                    time.monotonic() >= deadline
                ):  # Keep repeated connection failures within the bounded startup interval.
                    raise StackError(
                        "Common RAG readiness timed out; inspect its Compose logs."
                    )  # Report the startup timeout instead of polling indefinitely.
                time.sleep(2)  # Wait briefly between bounded requests.
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/retrieve",
            data=json.dumps({"query": "window repairs"}).encode(),
            headers={"Content-Type": "application/json"},
        )  # Construct a reproducible JSON retrieval request without asking Gemini to generate a report.
        with urllib.request.urlopen(
            request, timeout=180
        ) as response:  # Allow bounded time for the first retrieval, including loading the query embedding model.
            body = validate_retrieval(json.load(response))  # Check actual context and index identity.
        if (
            body.get("generation_performed") is not False or "report" in body
        ):  # Verify that the retrieval-only route really avoided the generation path.
            raise StackError(
                "The common /retrieve endpoint unexpectedly performed generation."
            )  # Reject an unexpected report or ambiguous generation status.
        if identities != self.identity(
            config
        ):  # Require the same database and RAG processes before and after the request.
            raise StackError(
                "A participating service restarted during verification; repeat check."
            )  # Avoid assigning a passing query to a service that restarted during verification.
        directory = self.stack.attempt("v3-check")  # Keep this proof distinct from the standalone local API proof.
        record = {
            "status": "V3_CHROMA_HTTP_RETRIEVAL_PASSED",
            "checked_utc": now(),
            "selection": self.selection(),
            "stack_selection": self.stack.selection(),
            "base_compose_sha256": sha256(self.base),
            "override_sha256": sha256(self.override),
            "image_id": self.state["image_id"],
            "containers": identities,
            "manifest": self.state["manifest"],
            "health": health,
            "retrieved_ids": {kind: [item["id"] for item in body["matches"][kind]] for kind in ("rule", "permit")},
            "caller_check": "PENDING",
            "full_analyze_check": "NOT_ASSERTED",
        }  # Describe only the boundaries exercised by this check.
        write_json(
            directory / "v3.json", record
        )  # Save compact integration evidence without document text or credentials.
        self.state["v3_check"] = str(directory / "v3.json")  # Point the final evidence collector to this exact check.
        self.stack.save()  # Persist the exact evidence path for subsequent status and handoff collection.
        print(json.dumps(record, indent=2))  # Show the precise proof and its remaining caller boundary.

    def peer(
        self, name, python_executable="python"
    ):  # Test the orchestrator's own configured RAG target without changing it.
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", name) or not re.fullmatch(
            r"[a-zA-Z0-9_./-]+", python_executable
        ):  # Accept only an explicit container identifier and plain Python executable path.
            raise StackError(
                "Supply an existing caller container name and a plain Python executable path."
            )  # Reject malformed identifiers before constructing the docker exec argument list.
        config = self.prepare()  # Revalidate the common application configuration before testing its actual caller.
        identities = self.identity(config)  # Verify the new RAG service and its separate Chroma server first.
        target = docker_object(
            "container", name
        )  # Inspect the caller container selected by name rather than substituting a convenient test client.
        if not target.get("State", {}).get(
            "Running"
        ):  # Require the real caller to be running before executing the probe inside it.
            raise StackError(
                "The selected caller is not running; start it through its own workflow."
            )  # Leave caller startup under its own application workflow.
        caller_networks = target.get("NetworkSettings", {}).get(
            "Networks", {}
        )  # Read the networks actually attached to the caller container.
        base_networks = {
            value for key, value in resolved_networks(config).items() if key != BRIDGE_KEY
        }  # Select the original application networks separately from the new Chroma bridge.
        if not base_networks.intersection(
            caller_networks
        ):  # Require the caller to share an application network with the common RAG service.
            raise StackError(
                "The selected caller does not share the common application's network."
            )  # Report a missing network connection before attempting a request with unreachable service DNS.
        script = """import json, os, urllib.request  # Use only standard-library code inside the existing caller image.
host = os.getenv("RAG_SERVICE_HOST", "rag_service")  # Read the reviewed orchestrator's own hostname setting.
port = int(os.getenv("RAG_SERVICE_PORT", "8001"))  # Read its own configured application port.
if host != "rag_service" or port != 8001:  # Refuse to silently redirect a differently configured caller.
    raise RuntimeError("Caller configuration points to a different RAG host/port; align its existing application configuration first.")  # Preserve the caller's existing environment.
url = f"http://{host}:{port}/retrieve"  # Test the retrieval-only route at that actual configured target.
request = urllib.request.Request(url, data=json.dumps({"query":"window repairs"}).encode(), headers={"Content-Type":"application/json"})  # Send the reproducible smoke query.
with urllib.request.urlopen(request, timeout=180) as response:  # Bound the caller's HTTP wait, including initial query-model loading.
    body=json.load(response)  # Require an actual JSON response from the common RAG service.
index=body.get("index", {})  # Read the application-reported live collection identity.
expected={"connection_mode":"http", "collection":"nyc_landmarks", "count":21127, "data_version":"data-2026-10-26_v3", "index_build_id":"rag-20261101-174719-62c46847"}  # Select the reviewed snapshot and server mode.
if any(index.get(key)!=value for key,value in expected.items()) or body.get("generation_performed") is not False or "report" in body:  # Reject another artifact, embedded mode, or unintended generation.
    raise RuntimeError("Caller reached an unexpected RAG implementation or index.")  # Do not turn a mismatched response into passing evidence.
ids={}  # Keep only source identifiers in this compact caller-boundary record.
for kind in ("rule","permit"):  # Require useful context from both parts of the corpus.
    matches=body.get("matches",{}).get(kind,[])  # Inspect the actual returned source matches.
    if not matches or any(not isinstance(item.get("id"),str) or not item["id"] or (item.get("metadata") or {}).get("type")!=kind for item in matches):  # Validate identifiers and source-type metadata.
        raise RuntimeError("Caller response has missing or invalid source matches.")  # Reject an empty or incorrectly labeled retrieval result.
    ids[kind]=[item["id"] for item in matches]  # Record the documents observed by this caller.
print(json.dumps({"status":"V3_CALLER_RAG_BOUNDARY_PASSED","url":url,"retrieved_ids":ids}))  # Report only this boundary's measured outcome.
"""  # Execute only standard-library reads and one retrieval request inside the named caller.  # noqa: E501
        directory = self.stack.attempt(
            "v3-peer"
        )  # Create an isolated diagnostics directory for this exact caller-boundary attempt.
        process = subprocess.run(
            ["docker", "exec", "-i", name, python_executable, "-"],
            input=script,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=240,
        )  # Use the caller's actual environment and network.
        (directory / "peer.log").write_text(
            process.stdout + process.stderr, encoding="utf-8"
        )  # Keep a failed call diagnosable without dumping its environment.
        if process.returncode:  # Preserve any failure from the Python process executed inside the caller.
            raise StackError(
                f"The common caller probe failed. Inspect {directory / 'peer.log'}."
            )  # Point to the captured probe log without printing the caller's environment.
        result = json.loads(
            process.stdout
        )  # Parse the caller's actual compact result rather than inferring success from Docker exit alone.
        if result.get("status") != "V3_CALLER_RAG_BOUNDARY_PASSED" or identities != self.identity(
            config
        ):  # Require the expected result marker and unchanged downstream process identities.
            raise StackError(
                "The caller result or participating container identities changed during the test."
            )  # Reject incomplete caller output or services replaced during the request.
        after = docker_object(
            "container", name
        )  # Reinspect the named caller after the probe, as well as the downstream services.
        caller_identity = {
            "id": target["Id"],
            "started_at": target["State"]["StartedAt"],
        }  # Bind evidence to the specific running caller process.
        if not after.get("State", {}).get("Running") or caller_identity != {
            "id": after["Id"],
            "started_at": after["State"]["StartedAt"],
        }:  # Ensure the caller itself stayed running with the same container and start time.
            raise StackError(
                "The selected caller restarted or changed during verification; repeat peer."
            )  # Require another peer check after a caller restart or replacement.
        result.update(
            checked_utc=now(),
            selection=self.selection(),
            stack_selection=self.stack.selection(),
            containers=identities,
            caller_container_id=target["Id"],
            caller_started_at=target["State"]["StartedAt"],
            scope="The named caller can reach common v3 RAG and retrieve through Chroma HTTP. The orchestrator /analyze handler was not executed.",  # noqa: E501
        )  # Preserve the distinction between network integration and a complete user request.
        write_json(
            directory / "v3-peer.json", result
        )  # Save the completed caller result with its source-selection and process identities.
        self.state["v3_peer"] = str(
            directory / "v3-peer.json"
        )  # Select this exact caller evidence file for the final handoff collector.
        self.stack.save()  # Persist the updated runtime state without modifying shared source configuration.
        print(json.dumps(result, indent=2))  # Display the measured caller boundary and its explicitly limited scope.

    def status(self):  # Show saved evidence and the current common service without starting anything.
        identifier = self.state.get("v3_container_id")  # Locate the common RAG container recorded by this helper.
        container = (
            docker_object("container", identifier, missing_ok=True) if identifier else None
        )  # Inspect that container if recorded, while allowing an already removed container.
        labels = (container or {}).get("Config", {}).get(
            "Labels"
        ) or {}  # Read ownership labels only when a matching container still exists.
        print(
            json.dumps(
                {
                    "container_id": identifier,
                    "running": bool(container and container.get("State", {}).get("Running")),
                    "owned_by_selection": bool(
                        container
                        and labels.get(OWNER_LABEL) == self.state["owner"]
                        and labels.get(V3_LABEL) == self.selection()
                    ),
                    "url": f"http://127.0.0.1:{self.port}",
                    "v3_check": self.state.get("v3_check"),
                    "v3_peer": self.state.get("v3_peer"),
                },
                indent=2,
            )
        )  # Show current process state and saved evidence paths without starting any workload.

    def stop(self):  # Stop only the exact common RAG container previously started by this helper.
        identifier = self.state.get(
            "v3_container_id"
        )  # Use the recorded container identity instead of a broad Compose project shutdown.
        if not identifier:  # Require an explicit prior startup record before stopping anything.
            raise StackError(
                "This helper has no recorded common RAG container to stop."
            )  # Avoid guessing which RAG service the user intended to stop.
        container = docker_object(
            "container", identifier, missing_ok=True
        )  # Inspect the recorded container while allowing a previously removed instance.
        if container is None:  # Handle repeated cleanup safely when the selected container is already absent.
            print("V3_RAG_ALREADY_ABSENT")  # Report that no process remains to be stopped for this recorded identity.
            return  # Finish without trying to stop a different replacement container.
        labels = (
            container.get("Config", {}).get("Labels") or {}
        )  # Read provenance before issuing the targeted Docker stop command.
        if (
            labels.get(OWNER_LABEL) != self.state["owner"]
            or labels.get("com.docker.compose.project") != self.state.get("v3_project")
            or labels.get("com.docker.compose.service") != "rag_service"
        ):  # Require the recorded owner, common project, and rag_service label to match.
            raise StackError(
                "The recorded container is not this helper's common RAG service."
            )  # Refuse to stop a container whose ownership no longer matches the saved workflow.
        run(
            ["docker", "stop", identifier], timeout=90
        )  # Keep the shared Chroma server, caller, and persisted files intact.
        print("V3_RAG_HTTP_STOPPED")  # Report completion only after the targeted stop command succeeds.


def main():  # Expose small repeatable integration commands.
    parser = argparse.ArgumentParser(
        description=__doc__
    )  # Expose the helper purpose and accepted integration operations in CLI help.
    parser.add_argument(
        "--repo", type=Path, default=Path(__file__).resolve().parents[1]
    )  # Default to this script's checkout while allowing an explicitly selected repository.
    actions = parser.add_subparsers(
        dest="action", required=True
    )  # Require one named operation so invocation alone cannot start a service.
    start = actions.add_parser("start")  # Create the explicit common-service startup command.
    start.add_argument(
        "--port", type=int, default=18002
    )  # Offer a separate loopback port for the common v3 RAG application.
    for name in (
        "check",
        "status",
        "stop",
    ):  # Expose inspection, verification, and targeted stopping as separate commands.
        actions.add_parser(name)  # Register each operation without running it during argument parsing.
    peer = actions.add_parser("peer")  # Create the caller-boundary verification command.
    peer.add_argument(
        "--container", required=True
    )  # Require the actual existing caller container rather than choosing one automatically.
    peer.add_argument(
        "--python", default="python"
    )  # Allow callers whose Python executable has a different name or path.
    args = parser.parse_args()  # Parse the requested operation before inspecting Docker or runtime state.
    try:  # Convert expected setup and subprocess errors into a concise terminal failure.
        integration = V3Integration(
            args.repo, getattr(args, "port", 18002)
        )  # Resolve the selected checkout and use the startup port only when that command supplies one.
        (
            integration.peer(args.container, args.python)
            if args.action == "peer"
            else getattr(integration, args.action)()
        )  # Dispatch the caller-specific arguments or the selected no-argument operation.
    except (
        StackError,
        OSError,
        ValueError,
        KeyError,
        subprocess.SubprocessError,
    ) as error:  # Handle malformed state, missing files, and failed provider commands consistently.
        raise SystemExit(
            f"STOP: {error}"
        ) from error  # Exit unsuccessfully so later shell steps cannot mistake this failure for completion.


if __name__ == "__main__":  # Importing this module does not create, stop, or reconfigure a service.
    main()  # Run the CLI only when invoked as a script, keeping imports side-effect free.
