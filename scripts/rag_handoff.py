"""Publish, restore, and serve the verified RAG snapshot for a teammate handoff."""

import argparse  # Expose explicit steps instead of automatically starting cloud work.
from datetime import datetime, timezone  # Give operations distinct UTC evidence names.
import hashlib  # Bind image and artifact identities to their actual bytes.
import json  # Keep state and evidence readable without additional packages.
import os  # Reuse the WSL user's UID, GID, and selected generation settings.
from pathlib import Path  # Resolve every runtime file beneath the selected checkout.
import shutil  # Copy publication inputs without editing the original producer run.
import subprocess  # Invoke Docker and the existing verified commands without a shell.
import sys  # Reuse this Python interpreter for the existing HTTP checker.
import uuid  # Avoid reusing a consumer directory after a failed or completed restore.

BUILD_ID = "rag-20261101-174719-62c46847"
DATA_VERSION = "data-2026-10-26_v3"
SOURCE_REVISION = "3fb7f0fbf5f0b38fd2ac51134cf0e11fc6994862"
EXPECTED_SHA256 = "592d0a60a01fd2cf4ea64f6f0a03eff88bb3dfa038970c44cf78238debbdda56"
EXPECTED_COUNTS = {"rule": 1127, "permit": 20000, "total": 21127}
EXPECTED_RETRIEVED_IDS = {"rule": ["rule_368"], "permit": ["permit_3735"]}
OUTPUT_URI = "gs://landmarkersai/rag-indexes"
OWNER_LABEL = "org.landmarkersai.rag-handoff.owner"
CODE_LABEL = "org.landmarkersai.rag-handoff.code-sha256"
SELECTION_LABEL = "org.landmarkersai.rag-handoff.selection"
SOURCE_PATHS = [  # These files determine the restored-index runtime in the image.
    "services/rag_service/Dockerfile", "services/rag_service/pyproject.toml",
    "services/rag_service/uv.lock", "services/rag_service/src/app.py",
    "services/rag_service/src/vector_db.py", "services/rag_service/src/config.py",
    "services/rag_service/src/rag_restore.py", "services/rag_service/src/rag_index.py",
    "services/rag_service/src/rag_cloud.py",
]


class HandoffError(RuntimeError):
    """An actionable boundary failure that preserves files and other containers."""


def utc_now():
    return datetime.now(timezone.utc).isoformat()  # Record an unambiguous operation time.


def stamp(prefix):
    return f"{prefix}-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"  # Reserve a fresh name.


def file_sha256(path):
    digest = hashlib.sha256()  # Stream the archive rather than loading 58 MiB into memory.
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def json_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()  # Ignore dictionary insertion order.


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))  # Read metadata, never the ADC credential contents.


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)  # Create only this operation's destination.
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)  # Prevent an interrupted write from leaving half a state file.


def source_hashes(repo):
    repo = Path(repo)
    names = set(SOURCE_PATHS)  # Require the tested serving, restore, and publishing implementation.
    names.update(str(p.relative_to(repo)) for p in (repo / "services/rag_service/src").rglob("*.py"))
    missing = [name for name in sorted(names) if not (repo / name).is_file()]
    if missing:
        raise HandoffError("Apply the RAG serving increment first; missing: " + ", ".join(missing))
    return {name: file_sha256(repo / name) for name in sorted(names)}


def state_path(repo):
    return Path(repo) / "var/rag-handoff/session.json"


def load_state(repo):
    path = state_path(repo)
    if not path.is_file():
        raise HandoffError("Run init for this checkout first.")
    state = read_json(path)
    if state.get("repository") != str(Path(repo).resolve()):
        raise HandoffError("This session belongs to another checkout; do not copy session.json between checkouts.")
    return state


def save_state(repo, state):
    state["updated_utc"] = utc_now()  # Keep the latest operation timestamp alongside its exact identities.
    write_json(state_path(repo), state)


def initialize(repo, args):
    repo = Path(repo).resolve()
    source_hashes(repo)  # Stop before creating runtime state if the serving implementation is missing.
    if not (repo / "scripts/check_rag_serving.py").is_file():
        raise HandoffError("Missing scripts/check_rag_serving.py from the tested serving increment.")
    if state_path(repo).is_file():
        state = load_state(repo)  # A repeated init preserves image, artifact, and running-service identities.
        for key, value in (("host_port", args.host_port), ("project", args.project)):
            if value is not None and value != state[key]:
                raise HandoffError(f"Existing session uses {key}={state[key]}; use a separate checkout for another configuration.")
        for key in ("adc_file", "cache_dir"):
            value = getattr(args, key)
            if value is not None and str(Path(value).expanduser().resolve()) != state[key]:
                raise HandoffError(f"Existing session uses another {key}; its configuration was preserved.")
        print(json.dumps({"status": "ALREADY_INITIALIZED", "state": str(state_path(repo))}, indent=2))
        return state
    port = args.host_port or 18001
    if not 1024 <= port <= 65535:
        raise HandoffError("Choose an unprivileged host port from 1024 through 65535.")
    owner = hashlib.sha256(str(repo).encode()).hexdigest()[:12]  # Isolate Docker resources by checkout path.
    runtime = repo / "var/rag-handoff"
    state = {
        "schema_version": 1, "session_id": stamp("handoff"), "created_utc": utc_now(),
        "repository": str(repo), "owner": owner, "work_dir": str(runtime / "work"),
        "cache_dir": str(Path(args.cache_dir or os.getenv("RAG_CACHE_DIR", str(repo / "var/rag-model-cache"))).expanduser().resolve()),
        "adc_file": str(Path(args.adc_file or os.getenv("RAG_ADC_FILE", "~/.config/gcloud/application_default_credentials.json")).expanduser().resolve()),
        "project": args.project or "apcomp-215-508000", "host_port": port, "container_port": 8001,
        "network": f"landmarkers-rag-{owner}", "container": f"landmarkers-rag-{owner}",
        "network_alias": "rag_handoff", "base_url": f"http://127.0.0.1:{port}",
        "image_tag": f"landmarkers-rag-handoff:{owner}",
        "generation_model": os.getenv("GENERATIVE_MODEL", "gemini-3.1-flash-lite"),
        "generation_location": os.getenv("GCP_LOCATION", "global"),
    }
    Path(state["work_dir"]).mkdir(parents=True, exist_ok=True)
    Path(state["cache_dir"]).mkdir(parents=True, exist_ok=True)
    save_state(repo, state)  # Store only the ADC path; credentials are never read or copied by this helper.
    print(json.dumps({"status": "INITIALIZED", "state": str(state_path(repo)), "adc_file": state["adc_file"], "base_url": state["base_url"]}, indent=2))
    return state


def run_command(command, log=None, check=True):
    result = subprocess.run(command, text=True, capture_output=True)  # Arguments remain literal; no shell interpolation occurs.
    if log:
        Path(log).parent.mkdir(parents=True, exist_ok=True)
        Path(log).write_text(result.stdout + "\n--- STDERR ---\n" + result.stderr, encoding="utf-8")
    if check and result.returncode:
        detail = f" See {log}." if log else " Check Docker is running and your user can access it."
        raise HandoffError(f"Command failed ({result.returncode}): {' '.join(command[:3])}.{detail}")
    return result


def inspect_docker(kind, name):
    result = run_command(["docker", kind, "inspect", name], check=False)  # Capture inspection output without printing container environment values.
    if result.returncode:
        message = result.stderr.lower()
        if "no such" in message or "not found" in message:
            return None
        raise HandoffError(f"Cannot inspect Docker {kind} {name}; check Docker access.")
    return json.loads(result.stdout)[0]


def validate_index_metadata(index):
    expected = {"status": "complete", "data_version": DATA_VERSION, "index_build_id": BUILD_ID, "collection": "nyc_landmarks", "counts": EXPECTED_COUNTS}
    if any(index.get(key) != value for key, value in expected.items()):
        raise HandoffError("Producer metadata is not the selected completed 21,127-record index.")
    source = index.get("source", {})
    inputs = source.get("inputs", {})
    if source.get("kind") != "dvc" or source.get("revision") != SOURCE_REVISION:
        raise HandoffError("Producer metadata does not identify the selected v3 DVC revision.")
    if inputs.get("permits", {}).get("md5") != "dd613d91b845aa4ff0f4d8b7f0f1a8d9" or inputs.get("rules", {}).get("md5") != "4d59c4d4e7abad7db7d182219687c3a3":
        raise HandoffError("Producer source hashes do not match the selected permits and rules.")


def copy_producer(source, destination):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if source == destination:
        raise HandoffError("Publication must use an isolated copy, not the original producer run.")
    index_path, archive = source / "index/manifest.json", source / "chroma.tar.gz"
    snapshot = read_json(source / "snapshot.json")
    validate_index_metadata(read_json(index_path))
    if snapshot.get("sha256") != EXPECTED_SHA256 or file_sha256(archive) != EXPECTED_SHA256:
        raise HandoffError("Snapshot SHA-256 does not match the previously verified published artifact.")
    if archive.stat().st_size != snapshot.get("bytes") or file_sha256(index_path) != snapshot.get("index_manifest_sha256"):
        raise HandoffError("Snapshot size or archived-manifest identity does not match snapshot.json.")
    if snapshot.get("verification", {}).get("status") != "verified" or snapshot["verification"].get("counts") != EXPECTED_COUNTS:
        raise HandoffError("The producer snapshot lacks the expected successful restoration record.")
    for relative in ("index/manifest.json", "snapshot.json", "chroma.tar.gz"):
        target = destination / relative  # Only these three immutable producer inputs enter the new publication workspace.
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if file_sha256(target) != file_sha256(source / relative):
                raise HandoffError(f"Existing isolated publication input differs: {target}")
        else:
            with (source / relative).open("rb") as incoming, target.open("xb") as outgoing:
                shutil.copyfileobj(incoming, outgoing)  # Preserve the original run and its old-bucket receipts.
    return destination


class Handoff:
    def __init__(self, repo):
        self.repo = Path(repo).resolve()
        self.state = load_state(self.repo)

    def save(self):
        save_state(self.repo, self.state)

    def evidence_dir(self, action):
        path = self.repo / "var/rag-handoff/evidence" / stamp(action)
        path.mkdir(parents=True)
        return path

    def require_image(self):
        digest = json_hash(source_hashes(self.repo))  # Refuse to test new source files using an old Docker image.
        if not self.state.get("image_id") or digest != self.state.get("image_code_sha256"):
            raise HandoffError("No matching built image for this source; run build before continuing.")
        image = inspect_docker("image", self.state["image_id"])
        labels = (image or {}).get("Config", {}).get("Labels") or {}
        if not image or image.get("Id") != self.state["image_id"] or labels.get(OWNER_LABEL) != self.state["owner"] or labels.get(CODE_LABEL) != digest:
            raise HandoffError("Recorded Docker image is absent or its ownership/source labels differ; run build.")
        return image["Id"]

    def build(self):
        hashes = source_hashes(self.repo)
        digest = json_hash(hashes)
        directory = self.evidence_dir("build")
        print(f"Building the locked RAG image; build log: {directory / 'build.log'}", flush=True)
        run_command(["docker", "build", "--label", f"{OWNER_LABEL}={self.state['owner']}", "--label", f"{CODE_LABEL}={digest}", "-t", self.state["image_tag"], "-f", str(self.repo / "services/rag_service/Dockerfile"), str(self.repo)], directory / "build.log")
        if source_hashes(self.repo) != hashes:
            raise HandoffError("Source changed while Docker was building; repeat build with stable files.")
        image = inspect_docker("image", self.state["image_tag"])
        if not image:
            raise HandoffError("Docker did not retain the built image.")
        self.state.update(image_id=image["Id"], image_code_sha256=digest, image_source_hashes=hashes, last_build_dir=str(directory))
        self.save()
        self.require_image()  # Check the actual stored image labels before reporting a successful build.
        write_json(directory / "build.json", {"status": "BUILT", "image_id": image["Id"], "source_sha256": digest, "source_hashes": hashes})
        print(json.dumps({"status": "BUILT", "image_id": image["Id"]}, indent=2))

    def docker_options(self):
        adc = Path(self.state["adc_file"])
        if not adc.is_file():
            raise HandoffError(f"Existing user ADC file is required at {adc}; authenticate using your authorized account.")
        options = ["--user", f"{os.getuid()}:{os.getgid()}"]  # Keep newly restored files owned by the host user.
        environment = {"HOME": "/tmp/rag-home", "UV_CACHE_DIR": "/tmp/uv-cache", "USER": "rag", "LOGNAME": "rag", "PYTHONUNBUFFERED": "1", "GOOGLE_APPLICATION_CREDENTIALS": "/credentials/adc.json", "RAG_GCP_PROJECT": self.state["project"], "GCP_PROJECT": self.state["project"], "RAG_WORK_DIR": "/work", "GCP_LOCATION": self.state["generation_location"], "GENERATIVE_MODEL": self.state["generation_model"], "CHROMA_SERVER_HOST": ""}
        for key, value in environment.items():
            options += ["--env", f"{key}={value}"]
        for source, target, readonly in ((self.state["work_dir"], "/work", False), (self.state["cache_dir"], "/tmp/rag-home/.cache/chroma", False), (str(adc), "/credentials/adc.json", True)):
            if "," in source:
                raise HandoffError("Docker mount paths cannot contain commas in this wrapper.")
            options += ["--mount", f"type=bind,source={source},target={target}" + (",readonly" if readonly else "")]
        return options

    def tool(self, module, arguments, log, extra_env=None):
        image = self.require_image()
        options = self.docker_options()
        for key, value in (extra_env or {}).items():
            options += ["--env", f"{key}={value}"]
        return run_command(["docker", "run", "--rm", "--label", f"{OWNER_LABEL}={self.state['owner']}"] + options + [image, "uv", "run", "--no-sync", "python", "-m", module] + arguments, log)

    def publish(self, source_run_dir=None):
        self.require_image()
        source = Path(source_run_dir) if source_run_dir else self.repo / "services/rag_service/chroma_db/runs" / BUILD_ID
        destination = Path(self.state["work_dir"]) / "runs" / BUILD_ID
        copy_producer(source, destination)  # Copy before publication, keeping the previous shared-bucket receipt intact.
        self.state["last_publish_dir"] = str(destination)
        directory = self.evidence_dir("publish")
        self.state["last_publish_log_dir"] = str(directory)
        self.save()
        self.tool("src.rag_index", ["publish", "--run-id", BUILD_ID], directory / "publish.log", {"RAG_OUTPUT_URI": OUTPUT_URI})
        receipt = read_json(destination / "upload-receipt.json")
        if receipt.get("status") != "PUBLISHED" or not receipt.get("snapshot", {}).get("uri", "").startswith(OUTPUT_URI + "/"):
            raise HandoffError("Publication did not produce a receipt for the selected new bucket.")
        self.state.update(manifest=receipt["manifest"], snapshot=receipt["snapshot"], publication_status="PUBLISHED")
        self.save()  # Preserve the factual published state even if the following independent verification fails.
        self.tool("src.rag_index", ["verify-upload", "--run-id", BUILD_ID], directory / "verify-upload.log")
        verified = read_json(destination / "remote-verification.json")
        if verified.get("status") != "REMOTE_VERIFIED" or verified.get("snapshot", {}).get("sha256") != EXPECTED_SHA256:
            raise HandoffError("New-bucket remote verification did not confirm the selected snapshot.")
        self.state["publication_status"] = "REMOTE_VERIFIED"
        self.save()
        print(json.dumps({"status": "REMOTE_VERIFIED", "manifest": self.state["manifest"], "receipt": str(destination / "upload-receipt.json")}, indent=2))

    def restore(self, manifest_uri=None, manifest_generation=None):
        self.require_image()
        manifest = dict(self.state.get("manifest", {})) if manifest_uri is None else {"uri": manifest_uri}
        if manifest_generation is not None:
            manifest["generation"] = manifest_generation
        if not manifest.get("uri", "").startswith(OUTPUT_URI + "/"):
            raise HandoffError("Supply the selected new-bucket manifest URI under gs://landmarkersai/rag-indexes/.")
        consumer = stamp("consumer")  # Every invocation restores independently; no existing consumer is overwritten.
        directory = self.evidence_dir("restore")
        host = Path(self.state["work_dir"]) / "consumers" / consumer
        arguments = ["--manifest-uri", manifest["uri"], "--output-dir", f"/work/consumers/{consumer}", "--project", self.state["project"]]
        if manifest.get("generation") is not None:
            if type(manifest["generation"]) is not int or manifest["generation"] <= 0:
                raise HandoffError("Manifest generation must be a positive integer.")
            arguments += ["--manifest-generation", str(manifest["generation"])]
        self.tool("src.rag_restore", arguments, directory / "restore.log")
        receipt = read_json(host / "restore-receipt.json")
        if receipt.get("status") != "RESTORED" or receipt.get("data_version") != DATA_VERSION or receipt.get("index_build_id") != BUILD_ID or receipt.get("expected_counts") != EXPECTED_COUNTS or receipt.get("snapshot", {}).get("sha256") != EXPECTED_SHA256 or not receipt["snapshot"].get("uri", "").startswith(OUTPUT_URI + "/"):
            raise HandoffError("Restoration receipt does not identify the selected new-bucket snapshot.")
        result = self.tool("src.rag_index", ["verify", "--index-dir", f"/work/consumers/{consumer}/index", "--query", "window repairs"], directory / "index-verification.log")
        verification = json.loads(result.stdout)
        write_json(directory / "index-verification.json", verification)  # Preserve actual observations even if they fail the expected-result comparison.
        if verification.get("status") != "verified" or verification.get("data_version") != DATA_VERSION or verification.get("counts") != EXPECTED_COUNTS:
            raise HandoffError("Restored database verification did not confirm the expected counts.")
        if verification.get("query") != "window repairs" or verification.get("retrieved_ids") != EXPECTED_RETRIEVED_IDS:
            raise HandoffError("Restored database query did not reproduce the selected snapshot's saved rule and permit IDs.")
        self.state.update(consumer_id=consumer, restore_receipt=str(host / "restore-receipt.json"), verification_file=str(directory / "index-verification.json"), manifest=receipt["manifest"], snapshot=receipt["snapshot"], restore_status="VERIFIED")
        self.state["service_status"] = "RESTORED_NOT_SERVING"
        self.state.pop("last_check_dir", None)  # An old HTTP success cannot establish that this new consumer is serving.
        self.state.pop("last_check_image_id", None)
        self.save()  # Select the consumer only after both restoration and a real database query succeed.
        print(json.dumps({"status": "CONSUMER_VERIFIED", "consumer_id": consumer, "restore_receipt": self.state["restore_receipt"], "manifest": receipt["manifest"]}, indent=2))

    def selection_hash(self):
        keys = ("consumer_id", "manifest", "image_id", "project", "generation_model", "generation_location", "host_port", "work_dir", "cache_dir", "adc_file")
        return json_hash({key: self.state.get(key) for key in keys})

    def selected_consumer(self):
        if self.state.get("restore_status") != "VERIFIED" or not Path(self.state.get("restore_receipt", "/missing")).is_file():
            raise HandoffError("Run restore to create and verify a consumer index first.")
        receipt = read_json(self.state["restore_receipt"])
        if receipt.get("manifest") != self.state.get("manifest") or receipt.get("snapshot", {}).get("sha256") != EXPECTED_SHA256:
            raise HandoffError("Selected consumer receipt and session identities differ; run restore.")
        return self.state["consumer_id"]

    def ensure_network(self):
        network = inspect_docker("network", self.state["network"])
        if network:
            if (network.get("Labels") or {}).get(OWNER_LABEL) != self.state["owner"]:
                raise HandoffError("Network name already belongs to another workflow; it will not be changed.")
        else:
            run_command(["docker", "network", "create", "--label", f"{OWNER_LABEL}={self.state['owner']}", self.state["network"]])

    def owned_container(self, matching=False):
        container = inspect_docker("container", self.state["container"])
        if container:
            labels = container.get("Config", {}).get("Labels") or {}
            if labels.get(OWNER_LABEL) != self.state["owner"]:
                raise HandoffError("Container name belongs to another workflow; it will not be changed.")
            if matching and (container.get("Image") != self.state.get("image_id") or labels.get(SELECTION_LABEL) != self.selection_hash()):
                raise HandoffError("Owned container uses another image/index/configuration; run stop, then start.")
        return container

    def start(self):
        image = self.require_image()
        consumer = self.selected_consumer()
        self.ensure_network()
        container = self.owned_container(matching=True)
        if container:
            if not container.get("State", {}).get("Running"):
                run_command(["docker", "start", self.state["container"]])  # Resume only the exact matching owned container.
        else:
            directory = self.evidence_dir("start")
            options = self.docker_options() + ["--env", "PORT=8001", "--env", "RAG_REQUIRE_INDEX=1", "--env", f"CHROMA_PERSIST_DIR=/work/consumers/{consumer}/index/chroma"]
            run_command(["docker", "run", "-d", "--name", self.state["container"], "--label", f"{OWNER_LABEL}={self.state['owner']}", "--label", f"{SELECTION_LABEL}={self.selection_hash()}", "--network", self.state["network"], "--network-alias", "rag_handoff", "-p", f"127.0.0.1:{self.state['host_port']}:8001"] + options + [image, "uv", "run", "--no-sync", "python", "-m", "src.app"], directory / "start.log")
        self.state.update(service_status="START_REQUESTED", serving_mode="standalone")
        self.save()
        print(json.dumps({"status": "START_REQUESTED", "base_url": self.state["base_url"], "same_network_url": "http://rag_handoff:8001/query", "container": self.state["container"], "next": "Run check; startup alone does not establish readiness."}, indent=2))

    def check(self, generate=False):
        self.require_image()
        self.selected_consumer()
        container = self.owned_container(matching=True)
        if not container or not container.get("State", {}).get("Running"):
            raise HandoffError("Start the selected RAG service first; inspect its retained Docker logs if it exited.")
        directory = self.evidence_dir("http")
        self.state["last_check_dir"] = str(directory)
        self.state.pop("last_check_image_id", None)
        self.save()  # Retain the attempt's location even when the actual HTTP request fails.
        command = [sys.executable, str(self.repo / "scripts/check_rag_serving.py"), "--base-url", self.state["base_url"], "--restore-receipt", self.state["restore_receipt"], "--output-dir", str(directory)]
        if generate:
            command.append("--generate")  # The existing checker makes exactly one real Gemini request.
        try:
            run_command(command, directory / "check.log")
        finally:
            run_command(["docker", "logs", self.state["container"]], directory / "service.log", check=False)
        record = read_json(directory / "serving-check.json")
        self.state.update(last_check_image_id=self.state["image_id"], service_status=record["status"], serving_mode="standalone")
        self.save()
        print(json.dumps({"status": record["status"], "evidence": str(directory), "base_url": self.state["base_url"]}, indent=2))

    def attach(self, target):
        self.require_image()
        if not self.owned_container(matching=True):
            raise HandoffError("Start this RAG service before attaching an orchestrator.")
        container = inspect_docker("container", target)
        if not container:
            raise HandoffError("The explicitly selected orchestrator container does not exist.")
        if self.state["network"] not in container.get("NetworkSettings", {}).get("Networks", {}):
            run_command(["docker", "network", "connect", self.state["network"], target])  # Attach only the container explicitly named by the operator.
        print("Network attached. Configure RAG_SERVICE_HOST=rag_handoff and RAG_SERVICE_PORT=8001 in Nick's container definition before recreating it. Network attachment does not change a running container's environment. Reattach after recreation if needed.")

    def stop(self):
        container = self.owned_container()  # Never remove a container merely because its name matches.
        if container:
            directory = self.evidence_dir("stop")
            run_command(["docker", "logs", self.state["container"]], directory / "service.log", check=False)
            run_command(["docker", "rm", "-f", self.state["container"]], directory / "stop.log")
        self.state["service_status"] = "STOPPED"
        self.save()
        print("STOPPED: owned service container removed; indexes, cache, evidence, image, and network retained.")

    def status(self):
        keys = ("project", "image_id", "image_code_sha256", "manifest", "snapshot", "publication_status", "consumer_id", "restore_receipt", "verification_file", "last_check_dir", "service_status", "base_url", "container", "network", "work_dir")
        summary = {key: self.state.get(key) for key in keys}
        try:
            container = self.owned_container()
            summary["container_running"] = bool(container and container.get("State", {}).get("Running"))
            summary["container_matches_selection"] = bool(container and container.get("Image") == self.state.get("image_id") and (container.get("Config", {}).get("Labels") or {}).get(SELECTION_LABEL) == self.selection_hash())
        except (HandoffError, OSError) as exc:
            summary["container_inspection"] = str(exc)
        print(json.dumps(summary, indent=2))  # Do not print Docker's environment or credential contents.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    commands = parser.add_subparsers(dest="action", required=True)
    init = commands.add_parser("init", help="Prepare isolated local state without cloud access")
    init.add_argument("--project")
    init.add_argument("--adc-file")
    init.add_argument("--cache-dir")
    init.add_argument("--host-port", "--port", dest="host_port", type=int)
    commands.add_parser("build", help="Build the existing locked RAG Dockerfile")
    publish = commands.add_parser("publish", help="Publish the retained snapshot to the new bucket and verify it")
    publish.add_argument("--source-run-dir", type=Path)
    restore = commands.add_parser("restore", help="Restore and verify a new independent consumer copy")
    restore.add_argument("--manifest-uri")
    restore.add_argument("--manifest-generation", type=int)
    commands.add_parser("start", help="Leave the local RAG HTTP service running")
    check = commands.add_parser("check", help="Check readiness and optionally generate one real report")
    check.add_argument("--generate", action="store_true")
    attach = commands.add_parser("attach", help="Attach an explicitly selected orchestrator to the RAG network")
    attach.add_argument("--container", required=True)
    commands.add_parser("stop", help="Remove only this checkout's owned service container")
    commands.add_parser("status", help="Show non-secret artifact and service state")
    args = parser.parse_args()
    try:
        if args.action == "init":
            initialize(args.repo, args)
            return
        handoff = Handoff(args.repo)
        if args.action == "publish":
            handoff.publish(args.source_run_dir)
        elif args.action == "restore":
            handoff.restore(args.manifest_uri, args.manifest_generation)
        elif args.action == "check":
            handoff.check(args.generate)
        elif args.action == "attach":
            handoff.attach(args.container)
        else:
            getattr(handoff, args.action)()
    except (HandoffError, OSError, ValueError, KeyError) as exc:
        print(f"STOP: {exc}", file=sys.stderr)  # Keep failure explicit without deleting useful diagnosis or changing other services.
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
