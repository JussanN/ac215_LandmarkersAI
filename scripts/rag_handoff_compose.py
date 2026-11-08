"""Use the verified restored RAG index as v3's existing Compose rag_service."""

import argparse  # Keep start, check, and inspection as separate operator actions.
import json  # Serialize YAML-compatible values without a YAML dependency.
import os  # Preserve unrelated shell configuration during Compose interpolation.
from pathlib import Path  # Keep the generated override and evidence outside Git.
import re  # Require a Compose version that supports override/reset tags.
import subprocess  # Capture Compose's resolved configuration without displaying its values.
import sys  # Reuse this interpreter for the existing HTTP evidence checker.

from rag_handoff import Handoff, HandoffError, OWNER_LABEL, SELECTION_LABEL, inspect_docker, run_command  # Reuse artifact and ownership checks.


def runtime_environment(state):
    return {  # Supply the full RAG environment rather than retaining v3's old credential settings.
        "HOME": "/tmp/rag-home", "UV_CACHE_DIR": "/tmp/uv-cache", "USER": "rag", "LOGNAME": "rag",
        "PYTHONUNBUFFERED": "1", "GOOGLE_APPLICATION_CREDENTIALS": "/credentials/adc.json",
        "RAG_GCP_PROJECT": state["project"], "GCP_PROJECT": state["project"], "RAG_WORK_DIR": "/work",
        "GCP_LOCATION": state["generation_location"], "GENERATIVE_MODEL": state["generation_model"],
        "CHROMA_SERVER_HOST": "", "PORT": "8001", "RAG_REQUIRE_INDEX": "1",
        "CHROMA_PERSIST_DIR": f"/work/consumers/{state['consumer_id']}/index/chroma",
    }


def overlay_text(state):
    volumes = []
    for source, target, readonly in ((state["work_dir"], "/work", False), (state["cache_dir"], "/tmp/rag-home/.cache/chroma", False), (state["adc_file"], "/credentials/adc.json", True)):
        volumes.append({"type": "bind", "source": source, "target": target, "read_only": readonly, "bind": {"create_host_path": False}})
    labels = {OWNER_LABEL: state["owner"], SELECTION_LABEL: selection_hash(state)}
    fields = [  # Reset old bind mounts and env_file instead of merging incompatible settings.
        ("image", json.dumps(state["image_tag"])), ("build", "!reset null"),
        ("container_name", "!reset null"), ("env_file", "!reset []"),
        ("environment", "!override " + json.dumps(runtime_environment(state))),
        ("volumes", "!override " + json.dumps(volumes)),
        ("ports", "!override " + json.dumps([f"127.0.0.1:{state['host_port']}:8001"])),
        ("user", json.dumps(f"{os.getuid()}:{os.getgid()}")), ("pull_policy", "never"),
        ("command", json.dumps(["uv", "run", "--no-sync", "python", "-m", "src.app"])),
        ("labels", json.dumps(labels)),
    ]
    return "# Generated local override; use only with this checkout's docker-compose.yml.\nservices:\n  rag_service:\n" + "".join(f"    {key}: {value}\n" for key, value in fields)


def selection_hash(state):
    from rag_handoff import json_hash  # Use the same exact selection identity as the standalone helper.
    keys = ("consumer_id", "manifest", "image_id", "project", "generation_model", "generation_location", "host_port", "work_dir", "cache_dir", "adc_file")
    return json_hash({key: state.get(key) for key in keys})


def resolved_networks(config):
    service = config["services"]["rag_service"]
    names = []
    for key in service.get("networks", {}):
        name = config.get("networks", {}).get(key, {}).get("name")
        if not name:
            raise HandoffError(f"Compose did not resolve the actual network name for {key}.")
        names.append(name)
    if not names:
        raise HandoffError("The composed RAG service has no resolved network for the orchestrator.")
    return names


def conflicting_aliases(config):
    conflicts = set()  # Detect ambiguous Docker DNS before replacing or starting a service.
    for network_name in resolved_networks(config):
        network = inspect_docker("network", network_name)
        for identifier, endpoint in (network or {}).get("Containers", {}).items():
            container = inspect_docker("container", identifier)
            if not container:
                continue
            labels = container.get("Config", {}).get("Labels") or {}
            aliases = container.get("NetworkSettings", {}).get("Networks", {}).get(network_name, {}).get("Aliases") or []
            if "rag_service" not in aliases:
                continue
            if labels.get("com.docker.compose.project") == config["name"] and labels.get("com.docker.compose.service") == "rag_service":
                continue  # Compose is allowed to replace this project's intended rag_service.
            conflicts.add(container.get("Name", endpoint.get("Name", identifier[:12])).lstrip("/"))
    return sorted(conflicts)  # Return names only; never include another container's environment.


class ComposeHandoff:
    def __init__(self, repo):
        self.handoff = Handoff(repo)
        self.repo, self.state = self.handoff.repo, self.handoff.state
        self.override = self.repo / "var/rag-handoff/compose.rag.yml"
        self.command = ["docker", "compose", "--project-directory", str(self.repo), "-f", str(self.repo / "docker-compose.yml"), "-f", str(self.override)]

    def invoke(self, arguments, log=None, check=True, global_command=False):
        command = arguments if global_command else self.command + arguments
        environment = {**os.environ, "GCP_PROJECT": self.state["project"]}  # Keep the shared project explicit during parsing.
        result = subprocess.run(command, cwd=self.repo, env=environment, text=True, capture_output=True)
        if log:
            Path(log).write_text(result.stdout + "\n--- STDERR ---\n" + result.stderr, encoding="utf-8")
        if check and result.returncode:
            raise HandoffError(f"Compose command failed ({result.returncode})." + (f" See {log}." if log else " Check Docker and Compose configuration."))
        return result

    def prepare(self):
        self.handoff.require_image()
        self.handoff.selected_consumer()
        self.handoff.docker_options()  # Check the ADC mount exists without reading its contents.
        image = inspect_docker("image", self.state["image_tag"])
        if not image or image.get("Id") != self.state["image_id"]:
            raise HandoffError("The image tag no longer points to the recorded built image; run build again.")
        version = self.invoke(["docker", "compose", "version", "--short"], global_command=True).stdout.strip()
        match = re.search(r"(\d+)\.(\d+)\.(\d+)", version)
        if not match or tuple(map(int, match.groups())) < (2, 24, 4):
            raise HandoffError("This override requires Docker Compose 2.24.4 or newer for !reset and !override.")
        if not (self.repo / "docker-compose.yml").is_file():
            raise HandoffError("Missing the shared docker-compose.yml in this checkout.")
        self.override.write_text(overlay_text(self.state), encoding="utf-8")
        self.invoke(["config", "--quiet"], self.override.parent / "compose-config.log")
        config = json.loads(self.invoke(["config", "--format", "json"]).stdout)  # Do not print or save the fully interpolated configuration.
        service = config["services"]["rag_service"]
        if service.get("environment") != runtime_environment(self.state) or service.get("env_file") or service.get("build"):
            raise HandoffError("Compose did not remove the old RAG environment/build settings; stop before starting.")
        if service.get("image") != self.state["image_tag"] or len(service.get("volumes", [])) != 3:
            raise HandoffError("Compose did not select the intended image and three runtime mounts.")
        resolved_networks(config)  # Require the actual network names instead of assuming a project prefix.
        return config

    def actual_container(self, config):
        identifiers = self.invoke(["ps", "-q", "rag_service"]).stdout.split()
        if len(identifiers) != 1:
            raise HandoffError("Expected exactly one running Compose rag_service; inspect its saved logs.")
        container = inspect_docker("container", identifiers[0])
        labels = (container or {}).get("Config", {}).get("Labels") or {}
        if not container or container.get("Image") != self.state["image_id"] or labels.get(OWNER_LABEL) != self.state["owner"] or labels.get(SELECTION_LABEL) != self.handoff.selection_hash():
            raise HandoffError("Running Compose service does not match this checkout's verified image and consumer.")
        if labels.get("com.docker.compose.project") != config["name"] or labels.get("com.docker.compose.service") != "rag_service":
            raise HandoffError("Inspected container does not belong to the selected Compose service.")
        bindings = container.get("HostConfig", {}).get("PortBindings", {}).get("8001/tcp", [])
        if bindings != [{"HostIp": "127.0.0.1", "HostPort": str(self.state["host_port"])}]:
            raise HandoffError("Compose service does not use the selected private loopback port binding.")
        return container

    def start(self):
        config = self.prepare()
        conflicts = conflicting_aliases(config)
        if conflicts:
            raise HandoffError("Another container already uses rag_service on the selected network: " + ", ".join(conflicts) + ". Coordinate its owner before retrying.")
        directory = self.handoff.evidence_dir("compose-start")
        self.handoff.stop()  # Release only the owned standalone process before opening the same consumer via Compose.
        try:
            self.invoke(["up", "-d", "--no-deps", "rag_service"], directory / "start.log")  # Leave every other root Compose service untouched.
            container = self.actual_container(config)
        finally:
            self.invoke(["logs", "--no-color", "rag_service"], directory / "service.log", check=False)
        self.state.update(serving_mode="compose", compose_container_id=container["Id"], compose_project=config["name"], compose_networks=resolved_networks(config), service_status="COMPOSE_START_REQUESTED")
        self.state.pop("last_check_image_id", None)  # Require fresh HTTP evidence for the newly integrated container.
        self.handoff.save()
        print(json.dumps({"status": "COMPOSE_START_REQUESTED", "base_url": self.state["base_url"], "same_network_url": "http://rag_service:8001/query", "container_id": container["Id"], "next": "Run check to establish readiness."}, indent=2))

    def check(self, generate=False):
        config = self.prepare()
        container = self.actual_container(config)
        directory = self.handoff.evidence_dir("compose-http")
        self.state.update(last_check_dir=str(directory), serving_mode="compose", compose_container_id=container["Id"], compose_project=config["name"], compose_networks=resolved_networks(config))
        self.state.pop("last_check_image_id", None)
        self.handoff.save()
        command = [sys.executable, str(self.repo / "scripts/check_rag_serving.py"), "--base-url", self.state["base_url"], "--restore-receipt", self.state["restore_receipt"], "--output-dir", str(directory)]
        if generate:
            command.append("--generate")  # Reuse the existing single-request generation check.
        try:
            run_command(command, directory / "check.log")
        finally:
            self.invoke(["logs", "--no-color", "rag_service"], directory / "service.log", check=False)
        record = json.loads((directory / "serving-check.json").read_text(encoding="utf-8"))
        self.state.update(last_check_image_id=self.state["image_id"], service_status=record["status"])
        self.handoff.save()
        print(json.dumps({"status": record["status"], "evidence": str(directory), "same_network_url": "http://rag_service:8001/query"}, indent=2))

    def status(self):
        identifier = self.state.get("compose_container_id")
        container = inspect_docker("container", identifier) if identifier else None
        labels = (container or {}).get("Config", {}).get("Labels") or {}
        print(json.dumps({"mode": self.state.get("serving_mode"), "project": self.state.get("compose_project"), "container_id": identifier, "running": bool(container and container.get("State", {}).get("Running")), "matches_selection": bool(container and container.get("Image") == self.state.get("image_id") and labels.get(OWNER_LABEL) == self.state["owner"] and labels.get(SELECTION_LABEL) == self.handoff.selection_hash()), "service_status": self.state.get("service_status"), "base_url": self.state["base_url"], "same_network_url": "http://rag_service:8001/query"}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("start")
    check = commands.add_parser("check")
    check.add_argument("--generate", action="store_true")
    commands.add_parser("status")
    args = parser.parse_args()
    try:
        handoff = ComposeHandoff(args.repo)
        handoff.check(args.generate) if args.action == "check" else getattr(handoff, args.action)()
    except (HandoffError, OSError, ValueError, KeyError) as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
