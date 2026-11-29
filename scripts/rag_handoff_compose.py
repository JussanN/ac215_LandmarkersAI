# Describe the scope of this component: Use the verified restored RAG index as v3's existing Compose rag_service.
"""Use the verified restored RAG index as v3's existing Compose rag_service."""

import argparse  # Keep start, check, and inspection as separate operator actions.
import json  # Serialize YAML-compatible values without a YAML dependency.
import os  # Preserve unrelated shell configuration during Compose interpolation.
from pathlib import Path  # Keep the generated override and evidence outside Git.
import re  # Require a Compose version that supports override/reset tags.
import subprocess  # Capture Compose's resolved configuration without displaying its values.
import sys  # Reuse this interpreter for the existing HTTP evidence checker.

from rag_handoff import (
    Handoff,
    HandoffError,
    OWNER_LABEL,
    SELECTION_LABEL,
    inspect_docker,
    run_command,
)  # Reuse artifact and ownership checks.


# Construct the environment that makes the Compose service read the verified local index.
def runtime_environment(state):
    return {  # Supply the full RAG environment rather than retaining v3's old credential settings.
        # Give the non-root process a writable home and uv cache.
        "HOME": "/tmp/rag-home",
        "UV_CACHE_DIR": "/tmp/uv-cache",
        "USER": "rag",
        "LOGNAME": "rag",
        # Keep logs immediate and point Google clients at the mounted ADC file.
        "PYTHONUNBUFFERED": "1",
        "GOOGLE_APPLICATION_CREDENTIALS": "/credentials/adc.json",
        # Select the recorded project and the directory mounted for handoff artifacts.
        "RAG_GCP_PROJECT": state["project"],
        "GCP_PROJECT": state["project"],
        "RAG_WORK_DIR": "/work",
        # Use the generation location and model selected for this handoff.
        "GCP_LOCATION": state["generation_location"],
        "GENERATIVE_MODEL": state["generation_model"],
        # Require an embedded index and listen on the internal RAG port.
        "CHROMA_SERVER_HOST": "",
        "PORT": "8001",
        "RAG_REQUIRE_INDEX": "1",
        # Open the Chroma files for the selected restored consumer.
        "CHROMA_PERSIST_DIR": f"/work/consumers/{state['consumer_id']}/index/chroma",
        # Finish the container environment returned to Compose.
    }


# Build a Compose override using the selected RAG image, mounts, service port and labels.
def overlay_text(state):
    # Build the list of bind mounts that the Compose override will supply.
    volumes = []
    # Pair each host path with its container path and access mode.
    for source, target, readonly in (
        (state["work_dir"], "/work", False),
        (state["cache_dir"], "/tmp/rag-home/.cache/chroma", False),
        (state["adc_file"], "/credentials/adc.json", True),
    ):
        # Require the selected path to exist so a typo cannot silently create an empty directory.
        volumes.append(
            {
                "type": "bind",
                "source": source,
                "target": target,
                "read_only": readonly,
                "bind": {"create_host_path": False},
            }
        )
    # Label the container with its owning checkout and selected restored index.
    labels = {OWNER_LABEL: state["owner"], SELECTION_LABEL: selection_hash(state)}
    fields = [  # Reset old bind mounts and env_file instead of merging incompatible settings.
        # Use the handoff image and disable the baseline build definition.
        ("image", json.dumps(state["image_tag"])),
        ("build", "!reset null"),
        # Let Compose name the container and discard the previous environment-file list.
        ("container_name", "!reset null"),
        ("env_file", "!reset []"),
        # Replace inherited environment values with the RAG runtime settings.
        ("environment", "!override " + json.dumps(runtime_environment(state))),
        # Replace inherited mounts with the work directory, embedding cache and ADC mounts.
        ("volumes", "!override " + json.dumps(volumes)),
        # Bind the selected local host port only to the loopback interface.
        ("ports", "!override " + json.dumps([f"127.0.0.1:{state['host_port']}:8001"])),
        # Run as the host user and tell Compose to use the selected local image.
        ("user", json.dumps(f"{os.getuid()}:{os.getgid()}")),
        ("pull_policy", "never"),
        # Serve the RAG app with the dependencies already installed by uv.
        ("command", json.dumps(["uv", "run", "--no-sync", "python", "-m", "src.app"])),
        # Attach labels that let later checks verify service ownership and identity.
        ("labels", json.dumps(labels)),
        # Finish the overrides applied to the rag_service.
    ]
    # Serialize the field values beneath a Compose service override without requiring a separate YAML dependency.
    return (
        "# Generated local override; use only with this checkout's docker-compose.yml.\nservices:\n  rag_service:\n"
        + "".join(f"    {key}: {value}\n" for key, value in fields)
    )


# Fingerprint the chosen artifact and service configuration for container comparison.
def selection_hash(state):
    from rag_handoff import json_hash  # Use the same exact selection identity as the standalone helper.

    # For keys, group 'consumer_id', 'manifest', 'image_id', 'project'.
    keys = (
        "consumer_id",
        "manifest",
        "image_id",
        "project",
        "generation_model",
        "generation_location",
        "host_port",
        "work_dir",
        "cache_dir",
        "adc_file",
    )
    # Return the result of json_hash({key: state.get(key) for key in keys}).
    return json_hash({key: state.get(key) for key in keys})


# Translate Compose network keys into the actual Docker network names.
def resolved_networks(config):
    # For service, read 'rag_service' from config['services'].
    service = config["services"]["rag_service"]
    # For names, group.
    names = []
    # Process each key from service.get('networks', {}).
    for key in service.get("networks", {}):
        # For name, read the 'name' setting with the supplied fallback when present.
        name = config.get("networks", {}).get(key, {}).get("name")
        # Detect the case reported as “Compose did not resolve the actual network name for”.
        if not name:
            # Stop this operation and report Compose did not resolve the actual network name for.
            raise HandoffError(f"Compose did not resolve the actual network name for {key}.")
        # Append name to names.
        names.append(name)
    # Detect the case reported as “The composed RAG service has no resolved network for the orchestrator”.
    if not names:
        # Stop this operation and report The composed RAG service has no resolved network for the orchestrator.
        raise HandoffError("The composed RAG service has no resolved network for the orchestrator.")
    # Return the result of names.
    return names


# Locate a conflicting service already advertising the RAG DNS name.
def conflicting_aliases(config):
    conflicts = set()  # Detect ambiguous Docker DNS before replacing or starting a service.
    # Process each network_name from resolved_networks(config).
    for network_name in resolved_networks(config):
        # For network, inspect Docker’s recorded configuration for 'network', network_name.
        network = inspect_docker("network", network_name)
        # Process each (identifier, endpoint) from (network or {}).get('Containers', {}).items().
        for identifier, endpoint in (network or {}).get("Containers", {}).items():
            # For container, inspect Docker’s recorded configuration for 'container', identifier.
            container = inspect_docker("container", identifier)
            # Select this path when not container.
            if not container:
                # Skip this item and move to the next candidate.
                continue
            # For labels, use container.get('Config', {}).get('Labels') or {}.
            labels = container.get("Config", {}).get("Labels") or {}
            # For aliases, use container.get('NetworkSettings', {}).get('Networks', {}).get(network_name, {}).get('Aliases') or [].  # noqa: E501
            aliases = (
                container.get("NetworkSettings", {}).get("Networks", {}).get(network_name, {}).get("Aliases") or []
            )
            # Select this path when 'rag_service' not in aliases.
            if "rag_service" not in aliases:
                # Skip this item and move to the next candidate.
                continue
            # Select this path when labels.get('com.docker.compose.project') == config['name'] and labels.get('com.docker.compose.service')….  # noqa: E501
            if (
                labels.get("com.docker.compose.project") == config["name"]
                and labels.get("com.docker.compose.service") == "rag_service"
            ):
                continue  # Compose is allowed to replace this project's intended rag_service.
            # Include container.get('Name', endpoint.get('Name', identifier[:12])).lstrip('/') in conflicts.
            conflicts.add(container.get("Name", endpoint.get("Name", identifier[:12])).lstrip("/"))
    return sorted(conflicts)  # Return names only; never include another container's environment.


# Manage the restored RAG service through the selected checkout’s Compose project.
class ComposeHandoff:
    # Bind this helper to the selected repository and its handoff state.
    def __init__(self, repo):
        # For self.handoff, call Handoff with repo.
        self.handoff = Handoff(repo)
        # For (self.repo, self.state), group self.handoff.repo, self.handoff.state.
        self.repo, self.state = self.handoff.repo, self.handoff.state
        # For self.override, resolve the relative path self.repo / 'var/rag-handoff/compose.rag.yml'.
        self.override = self.repo / "var/rag-handoff/compose.rag.yml"
        # For self.command, group 'docker', 'compose', '--project-directory', str(self.repo).
        self.command = [
            "docker",
            "compose",
            "--project-directory",
            str(self.repo),
            "-f",
            str(self.repo / "docker-compose.yml"),
            "-f",
            str(self.override),
        ]

    # Run Compose with explicit project selection and optional local diagnostics.
    def invoke(self, arguments, log=None, check=True, global_command=False):
        # For command, use arguments if global_command else self.command + arguments.
        command = arguments if global_command else self.command + arguments
        environment = {
            **os.environ,
            "GCP_PROJECT": self.state["project"],
        }  # Keep the shared project explicit during parsing.
        # For result, run the selected external program and capture its completion status.
        result = subprocess.run(command, cwd=self.repo, env=environment, text=True, capture_output=True)
        # Select this path when log.
        if log:
            # Write the assembled text to Path(log).
            Path(log).write_text(result.stdout + "\n--- STDERR ---\n" + result.stderr, encoding="utf-8")
        # Detect the case reported as “Compose command failed (”.
        if check and result.returncode:
            # Stop this operation and report Compose command failed (.
            raise HandoffError(
                f"Compose command failed ({result.returncode})."
                + (f" See {log}." if log else " Check Docker and Compose configuration.")
            )
        # Return the result of result.
        return result

    # Validate the image, Compose version and generated configuration before startup.
    def prepare(self):
        # Verify that the expected image is available before continuing.
        self.handoff.require_image()
        # Call self.handoff.selected_consumer to complete this step.
        self.handoff.selected_consumer()
        self.handoff.docker_options()  # Check the ADC mount exists without reading its contents.
        # For image, inspect Docker’s recorded configuration for 'image', self.state['image_tag'].
        image = inspect_docker("image", self.state["image_tag"])
        # Detect the case reported as “The image tag no longer points to the recorded built image; run build again”.
        if not image or image.get("Id") != self.state["image_id"]:
            # Stop this operation and report The image tag no longer points to the recorded built image; run build again.  # noqa: E501
            raise HandoffError("The image tag no longer points to the recorded built image; run build again.")
        # For version, call self.invoke(['docker', 'compose', 'version', '--short'], global_command=True).stdout.strip to complete this step.  # noqa: E501
        version = self.invoke(["docker", "compose", "version", "--short"], global_command=True).stdout.strip()
        # For match, call re.search with '(\\d+)\\.(\\d+)\\.(\\d+)'.
        match = re.search(r"(\d+)\.(\d+)\.(\d+)", version)
        # Detect the case reported as “This override requires Docker Compose 2.24.4 or newer for !reset and !override”.
        if not match or tuple(map(int, match.groups())) < (2, 24, 4):
            # Stop this operation and report This override requires Docker Compose 2.24.4 or newer for !reset and !override.  # noqa: E501
            raise HandoffError("This override requires Docker Compose 2.24.4 or newer for !reset and !override.")
        # Detect the case reported as “Missing the shared docker-compose.yml in this checkout”.
        if not (self.repo / "docker-compose.yml").is_file():
            # Stop this operation and report Missing the shared docker-compose.yml in this checkout.
            raise HandoffError("Missing the shared docker-compose.yml in this checkout.")
        # Write the assembled text to self.override.
        self.override.write_text(overlay_text(self.state), encoding="utf-8")
        # Call self.invoke with ['config', '--quiet'].
        self.invoke(["config", "--quiet"], self.override.parent / "compose-config.log")
        config = json.loads(
            self.invoke(["config", "--format", "json"]).stdout
        )  # Do not print or save the fully interpolated configuration.
        # For service, read 'rag_service' from config['services'].
        service = config["services"]["rag_service"]
        # Detect the case reported as “Compose did not remove the old RAG environment/build settings; stop before starting”.  # noqa: E501
        if (
            service.get("environment") != runtime_environment(self.state)
            or service.get("env_file")
            or service.get("build")
        ):
            # Stop this operation and report Compose did not remove the old RAG environment/build settings; stop before starting.  # noqa: E501
            raise HandoffError("Compose did not remove the old RAG environment/build settings; stop before starting.")
        # Detect the case reported as “Compose did not select the intended image and three runtime mounts”.
        if service.get("image") != self.state["image_tag"] or len(service.get("volumes", [])) != 3:
            # Stop this operation and report Compose did not select the intended image and three runtime mounts.
            raise HandoffError("Compose did not select the intended image and three runtime mounts.")
        resolved_networks(config)  # Require the actual network names instead of assuming a project prefix.
        # Return the result of config.
        return config

    # Resolve the service container actually selected by Compose.
    def actual_container(self, config):
        # For identifiers, call self.invoke(['ps', '-q', 'rag_service']).stdout.split to complete this step.
        identifiers = self.invoke(["ps", "-q", "rag_service"]).stdout.split()
        # Detect the case reported as “Expected exactly one running Compose rag_service; inspect its saved logs”.
        if len(identifiers) != 1:
            # Stop this operation and report Expected exactly one running Compose rag_service; inspect its saved logs.
            raise HandoffError("Expected exactly one running Compose rag_service; inspect its saved logs.")
        # For container, inspect Docker’s recorded configuration for 'container', identifiers[0].
        container = inspect_docker("container", identifiers[0])
        # For labels, use (container or {}).get('Config', {}).get('Labels') or {}.
        labels = (container or {}).get("Config", {}).get("Labels") or {}
        # Detect the case reported as “Running Compose service does not match this checkout's verified image and consumer”.  # noqa: E501
        if (
            not container
            or container.get("Image") != self.state["image_id"]
            or labels.get(OWNER_LABEL) != self.state["owner"]
            or labels.get(SELECTION_LABEL) != self.handoff.selection_hash()
        ):
            # Stop this operation and report Running Compose service does not match this checkout's verified image and consumer.  # noqa: E501
            raise HandoffError("Running Compose service does not match this checkout's verified image and consumer.")
        # Detect the case reported as “Inspected container does not belong to the selected Compose service”.
        if (
            labels.get("com.docker.compose.project") != config["name"]
            or labels.get("com.docker.compose.service") != "rag_service"
        ):
            # Stop this operation and report Inspected container does not belong to the selected Compose service.
            raise HandoffError("Inspected container does not belong to the selected Compose service.")
        # For bindings, read the '8001/tcp' setting with the supplied fallback when present.
        bindings = container.get("HostConfig", {}).get("PortBindings", {}).get("8001/tcp", [])
        # Detect the case reported as “Compose service does not use the selected private loopback port binding”.
        if bindings != [{"HostIp": "127.0.0.1", "HostPort": str(self.state["host_port"])}]:
            # Stop this operation and report Compose service does not use the selected private loopback port binding.
            raise HandoffError("Compose service does not use the selected private loopback port binding.")
        # Return the result of container.
        return container

    # Start the service using the chosen image, restored index and network.
    def start(self):
        # For config, call self.prepare to complete this step.
        config = self.prepare()
        # For conflicts, call conflicting_aliases with config.
        conflicts = conflicting_aliases(config)
        # Select this path when conflicts.
        if conflicts:
            # Stop this operation and report.
            raise HandoffError(
                "Another container already uses rag_service on the selected network: "
                + ", ".join(conflicts)
                + ". Coordinate its owner before retrying."
            )
        # For directory, call self.handoff.evidence_dir with 'compose-start'.
        directory = self.handoff.evidence_dir("compose-start")
        self.handoff.stop()  # Release only the owned standalone process before opening the same consumer via Compose.
        # Attempt the following operation within its explicit error-handling scope.
        try:
            self.invoke(
                ["up", "-d", "--no-deps", "rag_service"], directory / "start.log"
            )  # Leave every other root Compose service untouched.
            # For container, call self.actual_container with config.
            container = self.actual_container(config)
        # Run the cleanup and record diagnostics whether the operation succeeded or failed.
        finally:
            # Call self.invoke with ['logs', '--no-color', 'rag_service'].
            self.invoke(["logs", "--no-color", "rag_service"], directory / "service.log", check=False)
        # Merge the new values into self.state.
        self.state.update(
            serving_mode="compose",
            compose_container_id=container["Id"],
            compose_project=config["name"],
            compose_networks=resolved_networks(config),
            service_status="COMPOSE_START_REQUESTED",
        )
        self.state.pop("last_check_image_id", None)  # Require fresh HTTP evidence for the newly integrated container.
        # Persist the updated selection before leaving this step.
        self.handoff.save()
        # Display the current command’s result.
        print(
            json.dumps(
                {
                    "status": "COMPOSE_START_REQUESTED",
                    "base_url": self.state["base_url"],
                    "same_network_url": "http://rag_service:8001/query",
                    "container_id": container["Id"],
                    "next": "Run check to establish readiness.",
                },
                indent=2,
            )
        )

    # Run the HTTP check against the selected service and record its result.
    def check(self, generate=False):
        # For config, call self.prepare to complete this step.
        config = self.prepare()
        # For container, call self.actual_container with config.
        container = self.actual_container(config)
        # For directory, call self.handoff.evidence_dir with 'compose-http'.
        directory = self.handoff.evidence_dir("compose-http")
        # Merge the new values into self.state.
        self.state.update(
            last_check_dir=str(directory),
            serving_mode="compose",
            compose_container_id=container["Id"],
            compose_project=config["name"],
            compose_networks=resolved_networks(config),
        )
        # Call self.state.pop with 'last_check_image_id'.
        self.state.pop("last_check_image_id", None)
        # Persist the updated selection before leaving this step.
        self.handoff.save()
        # For command, group sys.executable, str(self.repo /…, '--base-url', self.state['base_url'].
        command = [
            sys.executable,
            str(self.repo / "scripts/check_rag_serving.py"),
            "--base-url",
            self.state["base_url"],
            "--restore-receipt",
            self.state["restore_receipt"],
            "--output-dir",
            str(directory),
        ]
        # Select this path when generate.
        if generate:
            command.append("--generate")  # Reuse the existing single-request generation check.
        # Attempt the following operation within its explicit error-handling scope.
        try:
            # Run command using the handoff command wrapper.
            run_command(command, directory / "check.log")
        # Run the cleanup and record diagnostics whether the operation succeeded or failed.
        finally:
            # Call self.invoke with ['logs', '--no-color', 'rag_service'].
            self.invoke(["logs", "--no-color", "rag_service"], directory / "service.log", check=False)
        # For record, decode the serialized JSON into fields the caller can inspect.
        record = json.loads((directory / "serving-check.json").read_text(encoding="utf-8"))
        # Merge the new values into self.state.
        self.state.update(last_check_image_id=self.state["image_id"], service_status=record["status"])
        # Persist the updated selection before leaving this step.
        self.handoff.save()
        # Display the current command’s result.
        print(
            json.dumps(
                {
                    "status": record["status"],
                    "evidence": str(directory),
                    "same_network_url": "http://rag_service:8001/query",
                },
                indent=2,
            )
        )

    # Summarize the observed service status alongside the recorded artifact selection.
    def status(self):
        # For identifier, read the 'compose_container_id' setting with the supplied fallback when present.
        identifier = self.state.get("compose_container_id")
        # For container, use inspect_docker('container', identifier) if identifier else None.
        container = inspect_docker("container", identifier) if identifier else None
        # For labels, use (container or {}).get('Config', {}).get('Labels') or {}.
        labels = (container or {}).get("Config", {}).get("Labels") or {}
        # Display the current command’s result.
        print(
            json.dumps(
                {
                    "mode": self.state.get("serving_mode"),
                    "project": self.state.get("compose_project"),
                    "container_id": identifier,
                    "running": bool(container and container.get("State", {}).get("Running")),
                    "matches_selection": bool(
                        container
                        and container.get("Image") == self.state.get("image_id")
                        and labels.get(OWNER_LABEL) == self.state["owner"]
                        and labels.get(SELECTION_LABEL) == self.handoff.selection_hash()
                    ),
                    "service_status": self.state.get("service_status"),
                    "base_url": self.state["base_url"],
                    "same_network_url": "http://rag_service:8001/query",
                },
                indent=2,
            )
        )


# Parse the operator’s selection and dispatch the corresponding handoff operation.
def main():
    # For parser, call argparse.ArgumentParser to complete this step.
    parser = argparse.ArgumentParser(description=__doc__)
    # Accept --repo for this command.
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    # For commands, dispatch each requested operation to its own parser.
    commands = parser.add_subparsers(dest="action", required=True)
    # Register the start operation.
    commands.add_parser("start")
    # For check, register the check operation.
    check = commands.add_parser("check")
    # Accept --generate for this command.
    check.add_argument("--generate", action="store_true")
    # Register the status operation.
    commands.add_parser("status")
    # For args, read the command-line choices.
    args = parser.parse_args()
    # Attempt the following operation within its explicit error-handling scope.
    try:
        # For handoff, call ComposeHandoff with args.repo.
        handoff = ComposeHandoff(args.repo)
        # Supply handoff.check(args.generate) if args.action == "check" else getattr(handoff, args.action)() in the surrounding expr statement.  # noqa: E501
        handoff.check(args.generate) if args.action == "check" else getattr(handoff, args.action)()
    # Handle (HandoffError, OSError, ValueError, KeyError) as exc while preserving the documented failure path.
    except (HandoffError, OSError, ValueError, KeyError) as exc:
        # Display STOP:.
        print(f"STOP: {exc}", file=sys.stderr)
        # Stop this operation and report SystemExit(1).
        raise SystemExit(1) from exc


# Run the command only when this file is invoked as a script.
if __name__ == "__main__":
    # Call main to complete this step.
    main()
