# Describe the scope of this component: Publish, restore, and serve the verified RAG snapshot for a teammate handoff.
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

# Pin the completed producer run selected for this handoff.
BUILD_ID = "rag-20261101-174719-62c46847"
# Identify the version of the permits and rules behind that run.
DATA_VERSION = "data-2026-10-26_v3"
# Identify the source revision associated with this published run.
SOURCE_REVISION = "3fb7f0fbf5f0b38fd2ac51134cf0e11fc6994862"
# Use the expected archive digest to detect a changed or incomplete download.
EXPECTED_SHA256 = "592d0a60a01fd2cf4ea64f6f0a03eff88bb3dfa038970c44cf78238debbdda56"
# Require the measured totals for permits, rule chunks and the collection.
EXPECTED_COUNTS = {"rule": 1127, "permit": 20000, "total": 21127}
# Use the known nearest-neighbor IDs as a retrieval regression check.
EXPECTED_RETRIEVED_IDS = {"rule": ["rule_368"], "permit": ["permit_3735"]}
# Set the destination prefix for the published index objects.
OUTPUT_URI = "gs://landmarkersai/rag-indexes"
# Mark Docker objects with the checkout that owns them.
OWNER_LABEL = "org.landmarkersai.rag-handoff.owner"
# Tag the built image with the fingerprint of the source used.
CODE_LABEL = "org.landmarkersai.rag-handoff.code-sha256"
# Tag containers with the chosen index and runtime configuration.
SELECTION_LABEL = "org.landmarkersai.rag-handoff.selection"
SOURCE_PATHS = [  # These files determine the restored-index runtime in the image.
    # Track the build instructions and project dependencies in the image fingerprint.
    "services/rag_service/Dockerfile",
    "services/rag_service/pyproject.toml",
    # Include the exact dependency resolution and HTTP service entrypoint.
    "services/rag_service/uv.lock",
    "services/rag_service/src/app.py",
    # Include retrieval and configuration because both affect serving behavior.
    "services/rag_service/src/vector_db.py",
    "services/rag_service/src/config.py",
    # Include restoration and indexing because both define how the snapshot is consumed.
    "services/rag_service/src/rag_restore.py",
    "services/rag_service/src/rag_index.py",
    # Include cloud publication code in the source identity.
    "services/rag_service/src/rag_cloud.py",
    # Finish constructing SOURCE_PATHS.
]


# An actionable boundary failure that preserves files and other containers.
class HandoffError(RuntimeError):
    # Describe the scope of this component: An actionable boundary failure that preserves files and other containers.
    """An actionable boundary failure that preserves files and other containers."""


# Give receipts a timestamp that readers in other time zones can compare.
def utc_now():
    return datetime.now(timezone.utc).isoformat()  # Record an unambiguous operation time.


# Build a unique evidence-directory suffix so separate runs keep their own files.
def stamp(prefix):
    return f"{prefix}-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"  # Reserve a fresh name.


# Fingerprint the contents of an artifact in chunks.
def file_sha256(path):
    digest = hashlib.sha256()  # Stream the archive rather than loading 58 MiB into memory.
    # Open the archive for binary reads to avoid decoding or newline changes.
    with Path(path).open("rb") as stream:
        # Feed each one-megabyte block to the digest until the read returns empty.
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            # Extend the SHA-256 calculation with the next block’s bytes.
            digest.update(block)
    # Return the digest in the same hexadecimal format used by the manifest.
    return digest.hexdigest()


# Digest structured state consistently across equivalent key orderings.
def json_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()  # Ignore dictionary insertion order.


# Load a handoff record as structured fields for validation.
def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))  # Read metadata, never the ADC credential contents.


# Replace a complete JSON record atomically so interrupted writers cannot truncate it.
def write_json(path, value):
    # For path, represent path as a filesystem path.
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)  # Create only this operation's destination.
    # For temporary, choose a sibling path named path.name + '.tmp'.
    temporary = path.with_name(path.name + ".tmp")
    # Write the assembled text to temporary.
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)  # Prevent an interrupted write from leaving half a state file.


# Fingerprint every input defining the restored-index service image.
def source_hashes(repo):
    # For repo, represent repo as a filesystem path.
    repo = Path(repo)
    names = set(SOURCE_PATHS)  # Require the tested serving, restore, and publishing implementation.
    # Merge the new values into names.
    names.update(str(p.relative_to(repo)) for p in (repo / "services/rag_service/src").rglob("*.py"))
    # For missing, collect matching entries from sorted(names).
    missing = [name for name in sorted(names) if not (repo / name).is_file()]
    # Detect the case reported as “Apply the RAG serving increment first; missing:”.
    if missing:
        # Stop this operation and report Apply the RAG serving increment first; missing:.
        raise HandoffError("Apply the RAG serving increment first; missing: " + ", ".join(missing))
    # Return the result of {name: file_sha256(repo / name) for name in sorted(names)}.
    return {name: file_sha256(repo / name) for name in sorted(names)}


# Locate the handoff state belonging to this specific checkout.
def state_path(repo):
    # Return the result of Path(repo) / 'var/rag-handoff/session.json'.
    return Path(repo) / "var/rag-handoff/session.json"


# Read recorded image and index selections and check the checkout identity.
def load_state(repo):
    # For path, call state_path with repo.
    path = state_path(repo)
    # Detect the case reported as “Run init for this checkout first”.
    if not path.is_file():
        # Stop this operation and report Run init for this checkout first.
        raise HandoffError("Run init for this checkout first.")
    # For state, read structured evidence from path.
    state = read_json(path)
    # Detect the case reported as “This session belongs to another checkout; do not copy session.json between checkouts”.  # noqa: E501
    if state.get("repository") != str(Path(repo).resolve()):
        # Stop this operation and report This session belongs to another checkout; do not copy session.json between checkouts.  # noqa: E501
        raise HandoffError("This session belongs to another checkout; do not copy session.json between checkouts.")
    # Return the result of state.
    return state


# Timestamp the operation and persist the selected state.
def save_state(repo, state):
    state["updated_utc"] = utc_now()  # Keep the latest operation timestamp alongside its exact identities.
    # Write the structured record to state_path(repo).
    write_json(state_path(repo), state)


# Create independent paths, ownership, and default configuration for this checkout.
def initialize(repo, args):
    # For repo, normalize this path against the filesystem.
    repo = Path(repo).resolve()
    source_hashes(repo)  # Stop before creating runtime state if the serving implementation is missing.
    # Detect the case reported as “Missing scripts/check_rag_serving.py from the tested serving increment”.
    if not (repo / "scripts/check_rag_serving.py").is_file():
        # Stop this operation and report Missing scripts/check_rag_serving.py from the tested serving increment.
        raise HandoffError("Missing scripts/check_rag_serving.py from the tested serving increment.")
    # Select this path when state_path(repo).is_file().
    if state_path(repo).is_file():
        state = load_state(repo)  # A repeated init preserves image, artifact, and running-service identities.
        # Process each (key, value) from (('host_port', args.host_port), ('project', args.project)).
        for key, value in (("host_port", args.host_port), ("project", args.project)):
            # Detect the case reported as “Existing session uses”.
            if value is not None and value != state[key]:
                # Stop this operation and report Existing session uses.
                raise HandoffError(
                    f"Existing session uses {key}={state[key]}; use a separate checkout for another configuration."
                )
        # Process each key from ('adc_file', 'cache_dir').
        for key in ("adc_file", "cache_dir"):
            # For value, call getattr with args.
            value = getattr(args, key)
            # Detect the case reported as “Existing session uses another”.
            if value is not None and str(Path(value).expanduser().resolve()) != state[key]:
                # Stop this operation and report Existing session uses another.
                raise HandoffError(f"Existing session uses another {key}; its configuration was preserved.")
        # Display the current command’s result.
        print(json.dumps({"status": "ALREADY_INITIALIZED", "state": str(state_path(repo))}, indent=2))
        # Return the result of state.
        return state
    # For port, use args.host_port or 18001.
    port = args.host_port or 18001
    # Detect the case reported as “Choose an unprivileged host port from 1024 through 65535”.
    if not 1024 <= port <= 65535:
        # Stop this operation and report Choose an unprivileged host port from 1024 through 65535.
        raise HandoffError("Choose an unprivileged host port from 1024 through 65535.")
    owner = hashlib.sha256(str(repo).encode()).hexdigest()[:12]  # Isolate Docker resources by checkout path.
    # For runtime, resolve the relative path repo / 'var/rag-handoff'.
    runtime = repo / "var/rag-handoff"
    # For state, assemble fields schema_version, session_id, created_utc, repository, owner, work_dir, cache_dir, adc_file, proj.  # noqa: E501
    state = {
        # Supply schema version in the structured record that encloses this entry.
        "schema_version": 1,
        "session_id": stamp("handoff"),
        "created_utc": utc_now(),
        # Supply repository in the structured record that encloses this entry.
        "repository": str(repo),
        "owner": owner,
        "work_dir": str(runtime / "work"),
        # Supply cache dir in the structured record that encloses this entry.
        "cache_dir": str(
            Path(args.cache_dir or os.getenv("RAG_CACHE_DIR", str(repo / "var/rag-model-cache"))).expanduser().resolve()
        ),
        # Supply adc file in the structured record that encloses this entry.
        "adc_file": str(
            Path(args.adc_file or os.getenv("RAG_ADC_FILE", "~/.config/gcloud/application_default_credentials.json"))
            .expanduser()
            .resolve()
        ),
        # Supply project in the structured record that encloses this entry.
        "project": args.project or "apcomp-215-508000",
        "host_port": port,
        "container_port": 8001,
        # Supply network in the structured record that encloses this entry.
        "network": f"landmarkers-rag-{owner}",
        "container": f"landmarkers-rag-{owner}",
        # Supply network alias in the structured record that encloses this entry.
        "network_alias": "rag_handoff",
        "base_url": f"http://127.0.0.1:{port}",
        # Supply image tag in the structured record that encloses this entry.
        "image_tag": f"landmarkers-rag-handoff:{owner}",
        # Supply generation model in the structured record that encloses this entry.
        "generation_model": os.getenv("GENERATIVE_MODEL", "gemini-3.1-flash-lite"),
        # Supply generation location in the structured record that encloses this entry.
        "generation_location": os.getenv("GCP_LOCATION", "global"),
        # Finish constructing state.
    }
    # Create the destination directory Path(state['work_dir']).
    Path(state["work_dir"]).mkdir(parents=True, exist_ok=True)
    # Create the destination directory Path(state['cache_dir']).
    Path(state["cache_dir"]).mkdir(parents=True, exist_ok=True)
    save_state(repo, state)  # Store only the ADC path; credentials are never read or copied by this helper.
    # Display the current command’s result.
    print(
        json.dumps(
            {
                "status": "INITIALIZED",
                "state": str(state_path(repo)),
                "adc_file": state["adc_file"],
                "base_url": state["base_url"],
            },
            indent=2,
        )
    )
    # Return the result of state.
    return state


# Capture the result of an external command and optionally persist its diagnostics.
def run_command(command, log=None, check=True):
    result = subprocess.run(
        command, text=True, capture_output=True
    )  # Arguments remain literal; no shell interpolation occurs.
    # Select this path when log.
    if log:
        # Create the destination directory Path(log).parent.
        Path(log).parent.mkdir(parents=True, exist_ok=True)
        # Write the assembled text to Path(log).
        Path(log).write_text(result.stdout + "\n--- STDERR ---\n" + result.stderr, encoding="utf-8")
    # Select this path when check and result.returncode.
    if check and result.returncode:
        # For detail, use f' See {log}.' if log else ' Check Docker is running and your user can access it.'.
        detail = f" See {log}." if log else " Check Docker is running and your user can access it."
        # Stop this operation and report Command failed (.
        raise HandoffError(f"Command failed ({result.returncode}): {' '.join(command[:3])}.{detail}")
    # Return the result of result.
    return result


# Read the identity and metadata for the named Docker object.
def inspect_docker(kind, name):
    result = run_command(
        ["docker", kind, "inspect", name], check=False
    )  # Capture inspection output without printing container environment values.
    # Select this path when result.returncode.
    if result.returncode:
        # For message, call result.stderr.lower to complete this step.
        message = result.stderr.lower()
        # Select this path when 'no such' in message or 'not found' in message.
        if "no such" in message or "not found" in message:
            # Return the result of None.
            return None
        # Stop this operation and report Cannot inspect Docker.
        raise HandoffError(f"Cannot inspect Docker {kind} {name}; check Docker access.")
    # Return the result of json.loads(result.stdout)[0].
    return json.loads(result.stdout)[0]


# Require the restored build, data version and measured counts to match the expected index.
def validate_index_metadata(index):
    # For expected, assemble fields status, data_version, index_build_id, collection, counts.
    expected = {
        "status": "complete",
        "data_version": DATA_VERSION,
        "index_build_id": BUILD_ID,
        "collection": "nyc_landmarks",
        "counts": EXPECTED_COUNTS,
    }
    # Detect the case reported as “Producer metadata is not the selected completed 21,127-record index”.
    if any(index.get(key) != value for key, value in expected.items()):
        # Stop this operation and report Producer metadata is not the selected completed 21,127-record index.
        raise HandoffError("Producer metadata is not the selected completed 21,127-record index.")
    # For source, read the 'source' setting with the supplied fallback when present.
    source = index.get("source", {})
    # For inputs, read the 'inputs' setting with the supplied fallback when present.
    inputs = source.get("inputs", {})
    # Detect the case reported as “Producer metadata does not identify the selected v3 DVC revision”.
    if source.get("kind") != "dvc" or source.get("revision") != SOURCE_REVISION:
        # Stop this operation and report Producer metadata does not identify the selected v3 DVC revision.
        raise HandoffError("Producer metadata does not identify the selected v3 DVC revision.")
    # Detect the case reported as “Producer source hashes do not match the selected permits and rules”.
    if (
        inputs.get("permits", {}).get("md5") != "dd613d91b845aa4ff0f4d8b7f0f1a8d9"
        or inputs.get("rules", {}).get("md5") != "4d59c4d4e7abad7db7d182219687c3a3"
    ):
        # Stop this operation and report Producer source hashes do not match the selected permits and rules.
        raise HandoffError("Producer source hashes do not match the selected permits and rules.")


# Prepare the producer artifacts for publication while preserving the source run.
def copy_producer(source, destination):
    # For (source, destination), group Path(source).resolve(), Path(destination).resolve().
    source, destination = Path(source).resolve(), Path(destination).resolve()
    # Detect the case reported as “Publication must use an isolated copy, not the original producer run”.
    if source == destination:
        # Stop this operation and report Publication must use an isolated copy, not the original producer run.
        raise HandoffError("Publication must use an isolated copy, not the original producer run.")
    # For (index_path, archive), group source / 'index/manifest.json', source / 'chroma.tar.gz'.
    index_path, archive = source / "index/manifest.json", source / "chroma.tar.gz"
    # For snapshot, read structured evidence from source / 'snapshot.json'.
    snapshot = read_json(source / "snapshot.json")
    # Call validate_index_metadata with read_json(index_path).
    validate_index_metadata(read_json(index_path))
    # Detect the case reported as “Snapshot SHA-256 does not match the previously verified published artifact”.
    if snapshot.get("sha256") != EXPECTED_SHA256 or file_sha256(archive) != EXPECTED_SHA256:
        # Stop this operation and report Snapshot SHA-256 does not match the previously verified published artifact.
        raise HandoffError("Snapshot SHA-256 does not match the previously verified published artifact.")
    # Detect the case reported as “Snapshot size or archived-manifest identity does not match snapshot.json”.
    if archive.stat().st_size != snapshot.get("bytes") or file_sha256(index_path) != snapshot.get(
        "index_manifest_sha256"
    ):
        # Stop this operation and report Snapshot size or archived-manifest identity does not match snapshot.json.
        raise HandoffError("Snapshot size or archived-manifest identity does not match snapshot.json.")
    # Detect the case reported as “The producer snapshot lacks the expected successful restoration record”.
    if (
        snapshot.get("verification", {}).get("status") != "verified"
        or snapshot["verification"].get("counts") != EXPECTED_COUNTS
    ):
        # Stop this operation and report The producer snapshot lacks the expected successful restoration record.
        raise HandoffError("The producer snapshot lacks the expected successful restoration record.")
    # Process each relative from ('index/manifest.json', 'snapshot.json', 'chroma.tar.gz').
    for relative in ("index/manifest.json", "snapshot.json", "chroma.tar.gz"):
        target = (
            destination / relative
        )  # Only these three immutable producer inputs enter the new publication workspace.
        # Create the destination directory target.parent.
        target.parent.mkdir(parents=True, exist_ok=True)
        # Select this path when target.exists().
        if target.exists():
            # Detect the case reported as “Existing isolated publication input differs:”.
            if file_sha256(target) != file_sha256(source / relative):
                # Stop this operation and report Existing isolated publication input differs:.
                raise HandoffError(f"Existing isolated publication input differs: {target}")
        # Handle the alternate case after the preceding condition.
        else:
            # Scope resource cleanup to (source / relative).open('rb'), target.open('xb').
            with (source / relative).open("rb") as incoming, target.open("xb") as outgoing:
                shutil.copyfileobj(incoming, outgoing)  # Preserve the original run and its old-bucket receipts.
    # Return the result of destination.
    return destination


# Tie publication, restoration, serving and checks to one checkout’s recorded selection.
class Handoff:
    # Bind this helper to the selected repository and its handoff state.
    def __init__(self, repo):
        # For self.repo, normalize this path against the filesystem.
        self.repo = Path(repo).resolve()
        # For self.state, call load_state with self.repo.
        self.state = load_state(self.repo)

    # Persist changes to the handoff state after the operation reaches this point.
    def save(self):
        # Call save_state with self.repo.
        save_state(self.repo, self.state)

    # Reserve a fresh directory for receipts and logs from this operation.
    def evidence_dir(self, action):
        # For path, resolve the relative path self.repo / 'var/rag-handoff/evidence' / stamp(action).
        path = self.repo / "var/rag-handoff/evidence" / stamp(action)
        # Create the destination directory path.
        path.mkdir(parents=True)
        # Return the result of path.
        return path

    # Verify the built image identity before an operation uses it.
    def require_image(self):
        digest = json_hash(source_hashes(self.repo))  # Refuse to test new source files using an old Docker image.
        # Detect the case reported as “No matching built image for this source; run build before continuing”.
        if not self.state.get("image_id") or digest != self.state.get("image_code_sha256"):
            # Stop this operation and report No matching built image for this source; run build before continuing.
            raise HandoffError("No matching built image for this source; run build before continuing.")
        # For image, inspect Docker’s recorded configuration for 'image', self.state['image_id'].
        image = inspect_docker("image", self.state["image_id"])
        # For labels, use (image or {}).get('Config', {}).get('Labels') or {}.
        labels = (image or {}).get("Config", {}).get("Labels") or {}
        # Detect the case reported as “Recorded Docker image is absent or its ownership/source labels differ; run build”.  # noqa: E501
        if (
            not image
            or image.get("Id") != self.state["image_id"]
            or labels.get(OWNER_LABEL) != self.state["owner"]
            or labels.get(CODE_LABEL) != digest
        ):
            # Stop this operation and report Recorded Docker image is absent or its ownership/source labels differ; run build.  # noqa: E501
            raise HandoffError("Recorded Docker image is absent or its ownership/source labels differ; run build.")
        # Return the result of image['Id'].
        return image["Id"]

    # Build the RAG image and record the source and image identities used.
    def build(self):
        # For hashes, call source_hashes with self.repo.
        hashes = source_hashes(self.repo)
        # For digest, call json_hash with hashes.
        digest = json_hash(hashes)
        # For directory, call self.evidence_dir with 'build'.
        directory = self.evidence_dir("build")
        # Display Building the locked RAG image; build log:.
        print(f"Building the locked RAG image; build log: {directory / 'build.log'}", flush=True)
        # Run ['docker', 'build', '--label', f"{OWNER_LABEL}={self.state['owner']}", '… using the handoff command wrapper.  # noqa: E501
        run_command(
            [
                "docker",
                "build",
                "--label",
                f"{OWNER_LABEL}={self.state['owner']}",
                "--label",
                f"{CODE_LABEL}={digest}",
                "-t",
                self.state["image_tag"],
                "-f",
                str(self.repo / "services/rag_service/Dockerfile"),
                str(self.repo),
            ],
            directory / "build.log",
        )
        # Detect the case reported as “Source changed while Docker was building; repeat build with stable files”.
        if source_hashes(self.repo) != hashes:
            # Stop this operation and report Source changed while Docker was building; repeat build with stable files.
            raise HandoffError("Source changed while Docker was building; repeat build with stable files.")
        # For image, inspect Docker’s recorded configuration for 'image', self.state['image_tag'].
        image = inspect_docker("image", self.state["image_tag"])
        # Detect the case reported as “Docker did not retain the built image”.
        if not image:
            # Stop this operation and report Docker did not retain the built image.
            raise HandoffError("Docker did not retain the built image.")
        # Merge the new values into self.state.
        self.state.update(
            image_id=image["Id"], image_code_sha256=digest, image_source_hashes=hashes, last_build_dir=str(directory)
        )
        # Persist the updated selection before leaving this step.
        self.save()
        self.require_image()  # Check the actual stored image labels before reporting a successful build.
        # Write the structured record to directory / 'build.json'.
        write_json(
            directory / "build.json",
            {"status": "BUILT", "image_id": image["Id"], "source_sha256": digest, "source_hashes": hashes},
        )
        # Display the current command’s result.
        print(json.dumps({"status": "BUILT", "image_id": image["Id"]}, indent=2))

    # Prepare the mounts, identities and environment the container needs.
    def docker_options(self):
        # Locate the configured file that Docker will mount for application credentials.
        adc = Path(self.state["adc_file"])
        # Check that the requested mount source already exists.
        if not adc.is_file():
            # Give the operator the missing credential path so they can correct it.
            raise HandoffError(
                f"Existing user ADC file is required at {adc}; authenticate using your authorized account."
            )
        options = ["--user", f"{os.getuid()}:{os.getgid()}"]  # Keep newly restored files owned by the host user.
        # Keep embedded Chroma local, direct cloud calls to the project and model in state, and point Google clients to the mounted credential file.  # noqa: E501
        environment = {
            "HOME": "/tmp/rag-home",
            "UV_CACHE_DIR": "/tmp/uv-cache",
            "USER": "rag",
            "LOGNAME": "rag",
            "PYTHONUNBUFFERED": "1",
            "GOOGLE_APPLICATION_CREDENTIALS": "/credentials/adc.json",
            "RAG_GCP_PROJECT": self.state["project"],
            "GCP_PROJECT": self.state["project"],
            "RAG_WORK_DIR": "/work",
            "GCP_LOCATION": self.state["generation_location"],
            "GENERATIVE_MODEL": self.state["generation_model"],
            "CHROMA_SERVER_HOST": "",
        }
        # Translate each environment setting into Docker’s argument-list form.
        for key, value in environment.items():
            # Send the setting as one argument so its value is preserved.
            options += ["--env", f"{key}={value}"]
        # Mount the writable work and cache directories and the read-only credential file.
        for source, target, readonly in (
            (self.state["work_dir"], "/work", False),
            (self.state["cache_dir"], "/tmp/rag-home/.cache/chroma", False),
            (str(adc), "/credentials/adc.json", True),
        ):
            # Reject a source path containing the separator interpreted by Docker’s --mount parser.
            if "," in source:
                # Explain which path syntax this wrapper cannot safely express.
                raise HandoffError("Docker mount paths cannot contain commas in this wrapper.")
            # Emit each bind mount and set readonly only on the designated source.
            options += ["--mount", f"type=bind,source={source},target={target}" + (",readonly" if readonly else "")]
        # Return the complete list of runtime options for subsequent Docker commands.
        return options

    # Run the requested Python module inside the handoff image with the selected storage.
    def tool(self, module, arguments, log, extra_env=None):
        # For image, verify that the expected image is available before continuing.
        image = self.require_image()
        # For options, call self.docker_options to complete this step.
        options = self.docker_options()
        # Process each (key, value) from (extra_env or {}).items().
        for key, value in (extra_env or {}).items():
            # Update options using ['--env', f'{key}={value}'].
            options += ["--env", f"{key}={value}"]
        # Return the result of run_command(['docker', 'run', '--rm', '--label', f"{OWNER_LABEL}={self.state['owner']}"] + options +….  # noqa: E501
        return run_command(
            ["docker", "run", "--rm", "--label", f"{OWNER_LABEL}={self.state['owner']}"]
            + options
            + [image, "uv", "run", "--no-sync", "python", "-m", module]
            + arguments,
            log,
        )

    # Upload the selected producer run and verify the published artifact.
    def publish(self, source_run_dir=None):
        # Verify that the expected image is available before continuing.
        self.require_image()
        # For source, use Path(source_run_dir) if source_run_dir else self.repo / 'services/rag_service/chroma_db/runs' / BUILD_ID.  # noqa: E501
        source = (
            Path(source_run_dir) if source_run_dir else self.repo / "services/rag_service/chroma_db/runs" / BUILD_ID
        )
        # For destination, resolve the relative path Path(self.state['work_dir']) / 'runs' / BUILD_ID.
        destination = Path(self.state["work_dir"]) / "runs" / BUILD_ID
        copy_producer(
            source, destination
        )  # Copy before publication, keeping the previous shared-bucket receipt intact.
        # For self.state['last_publish_dir'], call str with destination.
        self.state["last_publish_dir"] = str(destination)
        # For directory, call self.evidence_dir with 'publish'.
        directory = self.evidence_dir("publish")
        # For self.state['last_publish_log_dir'], call str with directory.
        self.state["last_publish_log_dir"] = str(directory)
        # Persist the updated selection before leaving this step.
        self.save()
        # Run the src.rag_index operation in the verified image.
        self.tool(
            "src.rag_index",
            ["publish", "--run-id", BUILD_ID],
            directory / "publish.log",
            {"RAG_OUTPUT_URI": OUTPUT_URI},
        )
        # For receipt, read structured evidence from destination / 'upload-receipt.json'.
        receipt = read_json(destination / "upload-receipt.json")
        # Detect the case reported as “Publication did not produce a receipt for the selected new bucket”.
        if receipt.get("status") != "PUBLISHED" or not receipt.get("snapshot", {}).get("uri", "").startswith(
            OUTPUT_URI + "/"
        ):
            # Stop this operation and report Publication did not produce a receipt for the selected new bucket.
            raise HandoffError("Publication did not produce a receipt for the selected new bucket.")
        # Merge the new values into self.state.
        self.state.update(manifest=receipt["manifest"], snapshot=receipt["snapshot"], publication_status="PUBLISHED")
        self.save()  # Preserve the factual published state even if the following independent verification fails.
        # Run the src.rag_index operation in the verified image.
        self.tool("src.rag_index", ["verify-upload", "--run-id", BUILD_ID], directory / "verify-upload.log")
        # For verified, read structured evidence from destination / 'remote-verification.json'.
        verified = read_json(destination / "remote-verification.json")
        # Detect the case reported as “New-bucket remote verification did not confirm the selected snapshot”.
        if verified.get("status") != "REMOTE_VERIFIED" or verified.get("snapshot", {}).get("sha256") != EXPECTED_SHA256:
            # Stop this operation and report New-bucket remote verification did not confirm the selected snapshot.
            raise HandoffError("New-bucket remote verification did not confirm the selected snapshot.")
        # For self.state['publication_status'], use 'REMOTE_VERIFIED'.
        self.state["publication_status"] = "REMOTE_VERIFIED"
        # Persist the updated selection before leaving this step.
        self.save()
        # Display the current command’s result.
        print(
            json.dumps(
                {
                    "status": "REMOTE_VERIFIED",
                    "manifest": self.state["manifest"],
                    "receipt": str(destination / "upload-receipt.json"),
                },
                indent=2,
            )
        )

    # Create a new consumer copy from the pinned snapshot and verify its index.
    def restore(self, manifest_uri=None, manifest_generation=None):
        # Verify that the expected image is available before continuing.
        self.require_image()
        # For manifest, use dict(self.state.get('manifest', {})) if manifest_uri is None else {'uri': manifest_uri}.
        manifest = dict(self.state.get("manifest", {})) if manifest_uri is None else {"uri": manifest_uri}
        # Select this path when manifest_generation is not None.
        if manifest_generation is not None:
            # For manifest['generation'], use manifest_generation.
            manifest["generation"] = manifest_generation
        # Detect the case reported as “Supply the selected new-bucket manifest URI under gs://landmarkersai/rag-indexes/”.  # noqa: E501
        if not manifest.get("uri", "").startswith(OUTPUT_URI + "/"):
            # Stop this operation and report Supply the selected new-bucket manifest URI under gs://landmarkersai/rag-indexes/.  # noqa: E501
            raise HandoffError("Supply the selected new-bucket manifest URI under gs://landmarkersai/rag-indexes/.")
        consumer = stamp("consumer")  # Every invocation restores independently; no existing consumer is overwritten.
        # For directory, call self.evidence_dir with 'restore'.
        directory = self.evidence_dir("restore")
        # For host, resolve the relative path Path(self.state['work_dir']) / 'consumers' / consumer.
        host = Path(self.state["work_dir"]) / "consumers" / consumer
        # For arguments, group '--manifest-uri', manifest['uri'], '--output-dir', f'/work/consumers/{consumer}'.
        arguments = [
            "--manifest-uri",
            manifest["uri"],
            "--output-dir",
            f"/work/consumers/{consumer}",
            "--project",
            self.state["project"],
        ]
        # Select this path when manifest.get('generation') is not None.
        if manifest.get("generation") is not None:
            # Detect the case reported as “Manifest generation must be a positive integer”.
            if type(manifest["generation"]) is not int or manifest["generation"] <= 0:
                # Stop this operation and report Manifest generation must be a positive integer.
                raise HandoffError("Manifest generation must be a positive integer.")
            # Update arguments using ['--manifest-generation', str(manifest['generation'])].
            arguments += ["--manifest-generation", str(manifest["generation"])]
        # Run the src.rag_restore operation in the verified image.
        self.tool("src.rag_restore", arguments, directory / "restore.log")
        # For receipt, read structured evidence from host / 'restore-receipt.json'.
        receipt = read_json(host / "restore-receipt.json")
        # Detect the case reported as “Restoration receipt does not identify the selected new-bucket snapshot”.
        if (
            receipt.get("status") != "RESTORED"
            or receipt.get("data_version") != DATA_VERSION
            or receipt.get("index_build_id") != BUILD_ID
            or receipt.get("expected_counts") != EXPECTED_COUNTS
            or receipt.get("snapshot", {}).get("sha256") != EXPECTED_SHA256
            or not receipt["snapshot"].get("uri", "").startswith(OUTPUT_URI + "/")
        ):
            # Stop this operation and report Restoration receipt does not identify the selected new-bucket snapshot.
            raise HandoffError("Restoration receipt does not identify the selected new-bucket snapshot.")
        # For result, run the src.rag_index operation in the verified image.
        result = self.tool(
            "src.rag_index",
            ["verify", "--index-dir", f"/work/consumers/{consumer}/index", "--query", "window repairs"],
            directory / "index-verification.log",
        )
        # For verification, decode the serialized JSON into fields the caller can inspect.
        verification = json.loads(result.stdout)
        write_json(
            directory / "index-verification.json", verification
        )  # Preserve actual observations even if they fail the expected-result comparison.
        # Detect the case reported as “Restored database verification did not confirm the expected counts”.
        if (
            verification.get("status") != "verified"
            or verification.get("data_version") != DATA_VERSION
            or verification.get("counts") != EXPECTED_COUNTS
        ):
            # Stop this operation and report Restored database verification did not confirm the expected counts.
            raise HandoffError("Restored database verification did not confirm the expected counts.")
        # Detect the case reported as “Restored database query did not reproduce the selected snapshot's saved rule and permit IDs”.  # noqa: E501
        if verification.get("query") != "window repairs" or verification.get("retrieved_ids") != EXPECTED_RETRIEVED_IDS:
            # Stop this operation and report Restored database query did not reproduce the selected snapshot's saved rule and permit IDs.  # noqa: E501
            raise HandoffError(
                "Restored database query did not reproduce the selected snapshot's saved rule and permit IDs."
            )
        # Merge the new values into self.state.
        self.state.update(
            consumer_id=consumer,
            restore_receipt=str(host / "restore-receipt.json"),
            verification_file=str(directory / "index-verification.json"),
            manifest=receipt["manifest"],
            snapshot=receipt["snapshot"],
            restore_status="VERIFIED",
        )
        # For self.state['service_status'], use 'RESTORED_NOT_SERVING'.
        self.state["service_status"] = "RESTORED_NOT_SERVING"
        self.state.pop(
            "last_check_dir", None
        )  # An old HTTP success cannot establish that this new consumer is serving.
        # Call self.state.pop with 'last_check_image_id'.
        self.state.pop("last_check_image_id", None)
        self.save()  # Select the consumer only after both restoration and a real database query succeed.
        # Display the current command’s result.
        print(
            json.dumps(
                {
                    "status": "CONSUMER_VERIFIED",
                    "consumer_id": consumer,
                    "restore_receipt": self.state["restore_receipt"],
                    "manifest": receipt["manifest"],
                },
                indent=2,
            )
        )

    # Fingerprint the chosen artifact and service configuration for container comparison.
    def selection_hash(self):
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
        # Return the result of json_hash({key: self.state.get(key) for key in keys}).
        return json_hash({key: self.state.get(key) for key in keys})

    # Require a verified independent restored consumer before serving it.
    def selected_consumer(self):
        # Detect the case reported as “Run restore to create and verify a consumer index first”.
        if (
            self.state.get("restore_status") != "VERIFIED"
            or not Path(self.state.get("restore_receipt", "/missing")).is_file()
        ):
            # Stop this operation and report Run restore to create and verify a consumer index first.
            raise HandoffError("Run restore to create and verify a consumer index first.")
        # For receipt, read structured evidence from self.state['restore_receipt'].
        receipt = read_json(self.state["restore_receipt"])
        # Detect the case reported as “Selected consumer receipt and session identities differ; run restore”.
        if (
            receipt.get("manifest") != self.state.get("manifest")
            or receipt.get("snapshot", {}).get("sha256") != EXPECTED_SHA256
        ):
            # Stop this operation and report Selected consumer receipt and session identities differ; run restore.
            raise HandoffError("Selected consumer receipt and session identities differ; run restore.")
        # Return the result of self.state['consumer_id'].
        return self.state["consumer_id"]

    # Find or create this checkout’s network and check its ownership.
    def ensure_network(self):
        # For network, inspect Docker’s recorded configuration for 'network', self.state['network'].
        network = inspect_docker("network", self.state["network"])
        # Select this path when network.
        if network:
            # Detect the case reported as “Network name already belongs to another workflow; it will not be changed”.
            if (network.get("Labels") or {}).get(OWNER_LABEL) != self.state["owner"]:
                # Stop this operation and report Network name already belongs to another workflow; it will not be changed.  # noqa: E501
                raise HandoffError("Network name already belongs to another workflow; it will not be changed.")
        # Handle the alternate case after the preceding condition.
        else:
            # Run ['docker', 'network', 'create', '--label',… using the handoff command wrapper.
            run_command(
                [
                    "docker",
                    "network",
                    "create",
                    "--label",
                    f"{OWNER_LABEL}={self.state['owner']}",
                    self.state["network"],
                ]
            )

    # Identify the service container through recorded ownership and optional selection checks.
    def owned_container(self, matching=False):
        # For container, inspect Docker’s recorded configuration for 'container', self.state['container'].
        container = inspect_docker("container", self.state["container"])
        # Select this path when container.
        if container:
            # For labels, use container.get('Config', {}).get('Labels') or {}.
            labels = container.get("Config", {}).get("Labels") or {}
            # Detect the case reported as “Container name belongs to another workflow; it will not be changed”.
            if labels.get(OWNER_LABEL) != self.state["owner"]:
                # Stop this operation and report Container name belongs to another workflow; it will not be changed.
                raise HandoffError("Container name belongs to another workflow; it will not be changed.")
            # Detect the case reported as “Owned container uses another image/index/configuration; run stop, then start”.  # noqa: E501
            if matching and (
                container.get("Image") != self.state.get("image_id")
                or labels.get(SELECTION_LABEL) != self.selection_hash()
            ):
                # Stop this operation and report Owned container uses another image/index/configuration; run stop, then start.  # noqa: E501
                raise HandoffError("Owned container uses another image/index/configuration; run stop, then start.")
        # Return the result of container.
        return container

    # Start the service using the chosen image, restored index and network.
    def start(self):
        # For image, verify that the expected image is available before continuing.
        image = self.require_image()
        # For consumer, call self.selected_consumer to complete this step.
        consumer = self.selected_consumer()
        # Call self.ensure_network to complete this step.
        self.ensure_network()
        # For container, call self.owned_container to complete this step.
        container = self.owned_container(matching=True)
        # Select this path when container.
        if container:
            # Select this path when not container.get('State', {}).get('Running').
            if not container.get("State", {}).get("Running"):
                run_command(
                    ["docker", "start", self.state["container"]]
                )  # Resume only the exact matching owned container.
        # Handle the alternate case after the preceding condition.
        else:
            # For directory, call self.evidence_dir with 'start'.
            directory = self.evidence_dir("start")
            # For options, use self.docker_options() + ['--env', 'PORT=8001', '--env', 'RAG_REQUIRE_INDEX=1', '--env',….
            options = self.docker_options() + [
                "--env",
                "PORT=8001",
                "--env",
                "RAG_REQUIRE_INDEX=1",
                "--env",
                f"CHROMA_PERSIST_DIR=/work/consumers/{consumer}/index/chroma",
            ]
            # Run ['docker', 'run', '-d', '--name', self.state['container'], '--label',… using the handoff command wrapper.  # noqa: E501
            run_command(
                [
                    "docker",
                    "run",
                    "-d",
                    "--name",
                    self.state["container"],
                    "--label",
                    f"{OWNER_LABEL}={self.state['owner']}",
                    "--label",
                    f"{SELECTION_LABEL}={self.selection_hash()}",
                    "--network",
                    self.state["network"],
                    "--network-alias",
                    "rag_handoff",
                    "-p",
                    f"127.0.0.1:{self.state['host_port']}:8001",
                ]
                + options
                + [image, "uv", "run", "--no-sync", "python", "-m", "src.app"],
                directory / "start.log",
            )
        # Merge the new values into self.state.
        self.state.update(service_status="START_REQUESTED", serving_mode="standalone")
        # Persist the updated selection before leaving this step.
        self.save()
        # Display the current command’s result.
        print(
            json.dumps(
                {
                    "status": "START_REQUESTED",
                    "base_url": self.state["base_url"],
                    "same_network_url": "http://rag_handoff:8001/query",
                    "container": self.state["container"],
                    "next": "Run check; startup alone does not establish readiness.",
                },
                indent=2,
            )
        )

    # Run the HTTP check against the selected service and record its result.
    def check(self, generate=False):
        # Verify that the expected image is available before continuing.
        self.require_image()
        # Call self.selected_consumer to complete this step.
        self.selected_consumer()
        # For container, call self.owned_container to complete this step.
        container = self.owned_container(matching=True)
        # Detect the case reported as “Start the selected RAG service first; inspect its retained Docker logs if it exited”.  # noqa: E501
        if not container or not container.get("State", {}).get("Running"):
            # Stop this operation and report Start the selected RAG service first; inspect its retained Docker logs if it exited.  # noqa: E501
            raise HandoffError("Start the selected RAG service first; inspect its retained Docker logs if it exited.")
        # For directory, call self.evidence_dir with 'http'.
        directory = self.evidence_dir("http")
        # For self.state['last_check_dir'], call str with directory.
        self.state["last_check_dir"] = str(directory)
        # Call self.state.pop with 'last_check_image_id'.
        self.state.pop("last_check_image_id", None)
        self.save()  # Retain the attempt's location even when the actual HTTP request fails.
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
            command.append("--generate")  # The existing checker makes exactly one real Gemini request.
        # Attempt the following operation within its explicit error-handling scope.
        try:
            # Run command using the handoff command wrapper.
            run_command(command, directory / "check.log")
        # Run the cleanup and record diagnostics whether the operation succeeded or failed.
        finally:
            # Run ['docker', 'logs', self.state['container']] using the handoff command wrapper.
            run_command(["docker", "logs", self.state["container"]], directory / "service.log", check=False)
        # For record, read structured evidence from directory / 'serving-check.json'.
        record = read_json(directory / "serving-check.json")
        # Merge the new values into self.state.
        self.state.update(
            last_check_image_id=self.state["image_id"], service_status=record["status"], serving_mode="standalone"
        )
        # Persist the updated selection before leaving this step.
        self.save()
        # Display the current command’s result.
        print(
            json.dumps(
                {"status": record["status"], "evidence": str(directory), "base_url": self.state["base_url"]}, indent=2
            )
        )

    # Attach an explicitly named caller container so it can reach RAG over Docker DNS.
    def attach(self, target):
        # Verify that the expected image is available before continuing.
        self.require_image()
        # Detect the case reported as “Start this RAG service before attaching an orchestrator”.
        if not self.owned_container(matching=True):
            # Stop this operation and report Start this RAG service before attaching an orchestrator.
            raise HandoffError("Start this RAG service before attaching an orchestrator.")
        # For container, inspect Docker’s recorded configuration for 'container', target.
        container = inspect_docker("container", target)
        # Detect the case reported as “The explicitly selected orchestrator container does not exist”.
        if not container:
            # Stop this operation and report The explicitly selected orchestrator container does not exist.
            raise HandoffError("The explicitly selected orchestrator container does not exist.")
        # Select this path when self.state['network'] not in container.get('NetworkSettings', {}).get('Networks', {}).
        if self.state["network"] not in container.get("NetworkSettings", {}).get("Networks", {}):
            run_command(
                ["docker", "network", "connect", self.state["network"], target]
            )  # Attach only the container explicitly named by the operator.
        # Display Network attached.
        print(
            "Network attached. Configure RAG_SERVICE_HOST=rag_handoff and RAG_SERVICE_PORT=8001 in Nick's container definition before recreating it. Network attachment does not change a running container's environment. Reattach after recreation if needed."  # noqa: E501
        )

    # Capture diagnostics and remove the container owned by this handoff.
    def stop(self):
        container = self.owned_container()  # Never remove a container merely because its name matches.
        # Select this path when container.
        if container:
            # For directory, call self.evidence_dir with 'stop'.
            directory = self.evidence_dir("stop")
            # Run ['docker', 'logs', self.state['container']] using the handoff command wrapper.
            run_command(["docker", "logs", self.state["container"]], directory / "service.log", check=False)
            # Run ['docker', 'rm', '-f', self.state['container']] using the handoff command wrapper.
            run_command(["docker", "rm", "-f", self.state["container"]], directory / "stop.log")
        # For self.state['service_status'], use 'STOPPED'.
        self.state["service_status"] = "STOPPED"
        # Persist the updated selection before leaving this step.
        self.save()
        # Display STOPPED: owned service container removed; indexes, cache, evidence, image, and networ.
        print("STOPPED: owned service container removed; indexes, cache, evidence, image, and network retained.")

    # Summarize the observed service status alongside the recorded artifact selection.
    def status(self):
        # For keys, group 'project', 'image_id', 'image_code_sha256', 'manifest'.
        keys = (
            "project",
            "image_id",
            "image_code_sha256",
            "manifest",
            "snapshot",
            "publication_status",
            "consumer_id",
            "restore_receipt",
            "verification_file",
            "last_check_dir",
            "service_status",
            "base_url",
            "container",
            "network",
            "work_dir",
        )
        # For summary, build the key/value mapping from keys.
        summary = {key: self.state.get(key) for key in keys}
        # Attempt the following operation within its explicit error-handling scope.
        try:
            # For container, call self.owned_container to complete this step.
            container = self.owned_container()
            # For summary['container_running'], call bool with container and container.get('State', {}).get('Running').
            summary["container_running"] = bool(container and container.get("State", {}).get("Running"))
            # For summary['container_matches_selection'], call bool with container and container.get('Image') == self.state.get('image_id') and….  # noqa: E501
            summary["container_matches_selection"] = bool(
                container
                and container.get("Image") == self.state.get("image_id")
                and (container.get("Config", {}).get("Labels") or {}).get(SELECTION_LABEL) == self.selection_hash()
            )
        # Handle (HandoffError, OSError) as exc while preserving the documented failure path.
        except (HandoffError, OSError) as exc:
            # For summary['container_inspection'], call str with exc.
            summary["container_inspection"] = str(exc)
        print(json.dumps(summary, indent=2))  # Do not print Docker's environment or credential contents.


# Parse the operator’s selection and dispatch the corresponding handoff operation.
def main():
    # For parser, call argparse.ArgumentParser to complete this step.
    parser = argparse.ArgumentParser(description=__doc__)
    # Accept --repo for this command.
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    # For commands, dispatch each requested operation to its own parser.
    commands = parser.add_subparsers(dest="action", required=True)
    # For init, register the init operation.
    init = commands.add_parser("init", help="Prepare isolated local state without cloud access")
    # Accept --project for this command.
    init.add_argument("--project")
    # Accept --adc-file for this command.
    init.add_argument("--adc-file")
    # Accept --cache-dir for this command.
    init.add_argument("--cache-dir")
    # Accept --host-port for this command.
    init.add_argument("--host-port", "--port", dest="host_port", type=int)
    # Register the build operation.
    commands.add_parser("build", help="Build the existing locked RAG Dockerfile")
    # For publish, register the publish operation.
    publish = commands.add_parser("publish", help="Publish the retained snapshot to the new bucket and verify it")
    # Accept --source-run-dir for this command.
    publish.add_argument("--source-run-dir", type=Path)
    # For restore, register the restore operation.
    restore = commands.add_parser("restore", help="Restore and verify a new independent consumer copy")
    # Accept --manifest-uri for this command.
    restore.add_argument("--manifest-uri")
    # Accept --manifest-generation for this command.
    restore.add_argument("--manifest-generation", type=int)
    # Register the start operation.
    commands.add_parser("start", help="Leave the local RAG HTTP service running")
    # For check, register the check operation.
    check = commands.add_parser("check", help="Check readiness and optionally generate one real report")
    # Accept --generate for this command.
    check.add_argument("--generate", action="store_true")
    # For attach, register the attach operation.
    attach = commands.add_parser("attach", help="Attach an explicitly selected orchestrator to the RAG network")
    # Accept --container for this command.
    attach.add_argument("--container", required=True)
    # Register the stop operation.
    commands.add_parser("stop", help="Remove only this checkout's owned service container")
    # Register the status operation.
    commands.add_parser("status", help="Show non-secret artifact and service state")
    # For args, read the command-line choices.
    args = parser.parse_args()
    # Attempt the following operation within its explicit error-handling scope.
    try:
        # Select this path when args.action == 'init'.
        if args.action == "init":
            # Call initialize with args.repo.
            initialize(args.repo, args)
            # Return to the caller.
            return
        # For handoff, call Handoff with args.repo.
        handoff = Handoff(args.repo)
        # Select this path when args.action == 'publish'.
        if args.action == "publish":
            # Call handoff.publish with args.source_run_dir.
            handoff.publish(args.source_run_dir)
        # Check the alternate condition args.action == "restore".
        elif args.action == "restore":
            # Call handoff.restore with args.manifest_uri.
            handoff.restore(args.manifest_uri, args.manifest_generation)
        # Check the alternate condition args.action == "check".
        elif args.action == "check":
            # Call handoff.check with args.generate.
            handoff.check(args.generate)
        # Check the alternate condition args.action == "attach".
        elif args.action == "attach":
            # Call handoff.attach with args.container.
            handoff.attach(args.container)
        # Handle the alternate case after the preceding condition.
        else:
            # Call getattr(handoff, args.action) to complete this step.
            getattr(handoff, args.action)()
    # Handle (HandoffError, OSError, ValueError, KeyError) as exc while preserving the documented failure path.
    except (HandoffError, OSError, ValueError, KeyError) as exc:
        print(
            f"STOP: {exc}", file=sys.stderr
        )  # Keep failure explicit without deleting useful diagnosis or changing other services.
        # Stop this operation and report SystemExit(1).
        raise SystemExit(1) from exc


# Run the command only when this file is invoked as a script.
if __name__ == "__main__":
    # Call main to complete this step.
    main()
