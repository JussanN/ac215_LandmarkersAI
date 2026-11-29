"""Build, restore, and verify the separate Chroma HTTP service for the M3 handoff."""

import argparse  # Keep expensive or state-changing steps explicit.
from datetime import datetime, timezone  # Record unambiguous evidence timestamps.
import hashlib  # Bind runtime evidence to the actual source and image.
import json  # Read state and emit small, reviewable evidence files.
import os  # Use the WSL user's identity and existing credential location.
from pathlib import Path  # Keep generated files beneath this checkout.
import re  # Validate caller/container names before invoking Docker.
import socket  # Detect a host-port conflict before starting a new stack.
import subprocess  # Pass commands as argument lists, without a shell.
import sys  # Select this Python interpreter for host-side helpers.
import time  # Bound readiness polling instead of declaring startup successful early.
import urllib.error  # Preserve HTTP failure details in diagnostics.
import urllib.request  # Test the application API without installing host dependencies.
import uuid  # Give each checkout its own Compose project and network.

PROJECT = "apcomp-215-508000"  # Select the shared team project used by the saved artifact and optional cloud path.
DATA_VERSION = "data-2026-10-26_v3"  # Keep this serving run tied to the prepared dataset release.
BUILD_ID = (
    "rag-20261101-174719-62c46847"  # Identify the already-built index; serving does not start a new ingestion run.
)
MANIFEST_URI = f"gs://landmarkersai/rag-indexes/{DATA_VERSION}/{BUILD_ID}/manifest.json"  # Locate the producer manifest in the agreed new bucket.  # noqa: E501
MANIFEST_GENERATION = (
    1794127841762576  # Pin the exact GCS object generation, so a later overwrite is not silently selected.
)
SNAPSHOT_SHA256 = "592d0a60a01fd2cf4ea64f6f0a03eff88bb3dfa038970c44cf78238debbdda56"  # Require the previously verified archive bytes when restoring this index.  # noqa: E501
COUNTS = {
    "rule": 1127,
    "permit": 20000,
    "total": 21127,
}  # Use measured source-type counts as acceptance criteria for live queries.
OWNER_LABEL = "org.landmarkersai.chroma-http.owner"  # Name the Docker label that distinguishes this checkout from unrelated stacks.  # noqa: E501
CODE_LABEL = (
    "org.landmarkersai.chroma-http.code-sha256"  # Name the Docker label that binds an image to the hashed source files.
)
STATE_RELATIVE = Path(
    "var/chroma-http/state.json"
)  # Keep session paths and observed checkpoints in the ignored runtime directory.
COMPOSE_RELATIVE = Path(
    "docker-compose.chroma-http.yml"
)  # Use the separate Compose definition instead of replacing the team application stack.


class StackError(RuntimeError):  # Distinguish workflow failures that should stop the current checkpoint.
    """An actionable failure that preserves unrelated services and existing artifacts."""


def read_json(path):  # Decode one selected state or evidence file.
    return json.loads(Path(path).read_text(encoding="utf-8"))  # Read only explicitly selected metadata.


def write_json(path, value):  # Publish a complete JSON record through an atomic file replacement.
    path = Path(path)  # Normalize the caller's destination.
    path.parent.mkdir(parents=True, exist_ok=True)  # Create only the requested parent.
    temporary = path.with_name(path.name + ".tmp")  # Do not expose a partially written state file.
    temporary.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )  # Write readable, consistently ordered JSON before exposing it as the current record.
    temporary.replace(path)  # Atomically select the completed JSON record.


def sha256(path):  # Compute a file identity from its exact bytes, including explanatory comments.
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()  # Source files are small enough to hash in memory.


def object_hash(value):  # Compute a stable identity for a collection of settings or source hashes.
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()  # Canonical key order and compact separators make equivalent settings hash identically.


def now():  # Timestamp an observation in a timezone-independent format.
    return datetime.now(timezone.utc).isoformat()  # Use UTC in machine-readable evidence.


def stamp(prefix):  # Create a distinct directory name for each attempt and preserve earlier results.
    return f"{prefix}-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"  # Combine the checkpoint label, UTC time, and random suffix to avoid collisions.  # noqa: E501


def run(
    command, *, cwd=None, env=None, timeout=300, log=None, check=True
):  # Execute an explicit command and keep diagnostic output local.
    """Run one operation; retain output locally and raise on an actual failure."""
    try:  # Handle a timeout separately from a completed command with a failing exit code.
        result = subprocess.run(
            command,
            cwd=cwd,
            env=env,
            text=True,
            stdout=subprocess.PIPE,  # Capture command output rather than mixing it with the helper's structured result.
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )  # Capture errors too, enforce the deadline, and evaluate the return code below.
    except subprocess.TimeoutExpired as error:  # Turn an expired process deadline into an actionable workflow error.
        output = error.stdout or ""  # Preserve a timed-out command's useful diagnostic output.
        if isinstance(
            output, bytes
        ):  # Timeout output may be bytes even though normal command output is requested as text.
            output = output.decode(
                "utf-8", errors="replace"
            )  # Decode diagnostics while preserving readable content if an invalid byte occurs.
        if log:  # Save partial timeout output only when the caller selected a log destination.
            Path(log).parent.mkdir(
                parents=True, exist_ok=True
            )  # Create the log folder without changing unrelated directories.
            Path(log).write_text(output, encoding="utf-8")  # Retain the output available before the command timed out.
        raise StackError(
            f"Command exceeded {timeout}s. Diagnostic log: {log or 'not saved'}"
        ) from error  # Stop this checkpoint and identify where its partial diagnostics were saved.
    if log:  # Save completed-command diagnostics when a log path was requested.
        Path(log).parent.mkdir(
            parents=True, exist_ok=True
        )  # Create the selected log folder if this is its first attempt.
        Path(log).write_text(
            result.stdout + result.stderr, encoding="utf-8"
        )  # Keep both normal output and errors in the same diagnostic log.
    if check and result.returncode:  # Treat a nonzero exit as failure unless the caller explicitly wants to inspect it.
        print(
            (result.stdout + result.stderr)[-12000:], file=sys.stderr
        )  # Keep errors actionable without flooding the terminal.
        raise StackError(
            f"Command failed with exit {result.returncode}. Log: {log or 'terminal output'}"
        )  # Prevent later success records from being written after a failed prerequisite.
    return result  # Let the caller inspect stdout, stderr, and the actual exit status.


def source_hashes(repo):  # Bind the image to the Python files and build inputs that it packages.
    """Hash every Python runtime input, the lockfiles, and the actual Dockerfile."""
    repo = Path(repo)  # Normalize the checkout root for relative-path reporting.
    paths = list(
        (repo / "services/rag_service/src").rglob("*.py")
    )  # Include every application module so additions and removals affect the fingerprint.
    paths += list(
        (repo / "services/rag_service/tests").rglob("*.py")
    )  # Bind focused test evidence to the tests packaged in the image as well.
    paths += list((repo / "data").rglob("*.py"))  # The image also copies the team's data package.
    paths += [
        repo / "services/rag_service" / name for name in ("Dockerfile", "pyproject.toml", "uv.lock")
    ]  # Include dependency definitions and the container recipe as well as Python code.
    return {
        str(path.relative_to(repo)): sha256(path) for path in sorted(paths)
    }  # Store deterministic relative-path hashes for later image and evidence comparisons.


def docker_object(kind, name, missing_ok=False):  # Read Docker metadata for one explicitly selected resource.
    result = run(
        ["docker", kind, "inspect", name], timeout=30, check=False
    )  # Inspect without raising yet, so an allowed missing resource can be distinguished.
    if result.returncode:  # Handle an unsuccessful inspection before parsing its output as JSON.
        diagnosis = (
            result.stdout + result.stderr
        )  # Retain Docker's error text to distinguish absence from permission or daemon failures.
        if missing_ok and (
            "No such" in diagnosis or "not found" in diagnosis.lower()
        ):  # Accept absence only when the caller requested it and Docker reports not-found.
            return None  # A genuine absent object differs from a daemon or permission failure.
        raise StackError(
            diagnosis.strip()
        )  # Preserve other Docker failures instead of treating them as missing resources.
    return json.loads(result.stdout)[0]  # Return the single inspected resource description.


def validate_port(value):  # Validate published host ports before writing persistent session settings.
    if (
        type(value) is not int or not 1024 <= value <= 65535
    ):  # Reject booleans, privileged ports, and values outside the TCP port range.
        raise StackError(
            "Choose an unprivileged host port between 1024 and 65535."
        )  # Require a valid user-selected host port rather than silently substituting one.
    return value  # Return the validated integer for configuration and reporting.


def validate_retrieval(body):  # Check the RAG response identifies the intended live HTTP collection and real matches.
    index = body.get("index", {})  # Validate the application boundary independently of server startup.
    expected = {
        "connection_mode": "http",
        "collection": "nyc_landmarks",
        "count": COUNTS["total"],  # Require the selected client mode, collection name, and observed total count.
        "data_version": DATA_VERSION,
        "index_build_id": BUILD_ID,
    }  # Also require the producer dataset version and build identity in the response.
    if any(
        index.get(key) != value for key, value in expected.items()
    ):  # Reject a response whose reported selection differs in any required field.
        raise StackError(
            "RAG HTTP response does not identify the expected HTTP-mode collection and artifact."
        )  # Keep a reachable but wrong index from passing the integration check.
    for kind, field in (
        ("rule", "retrieved_rules"),
        ("permit", "retrieved_permits"),
    ):  # Verify both rule and permit retrieval, rather than accepting only one source type.
        matches = body.get("matches", {}).get(
            kind, []
        )  # Inspect structured source matches as well as the combined context text.
        if (
            not isinstance(body.get(field), str) or not body[field].strip() or not matches
        ):  # Require nonempty context text and at least one traceable source match.
            raise StackError(
                f"RAG response has no actual {kind} retrieval results."
            )  # Stop when the application returned no usable context for this source type.
        if any(
            (item.get("metadata") or {}).get("type") != kind for item in matches
        ):  # Ensure type-filtered results actually carry the expected source metadata.
            raise StackError(
                f"RAG {kind} result has inconsistent type metadata."
            )  # Reject a response that labels rule and permit results inconsistently.
    return body  # Return the checked response so it can be saved as evidence.


def initialize(repo, args):  # Create one explicit local serving session, or reuse an identical existing session.
    repo = repo.resolve()  # Make every stored mount path independent of future shell directories.
    if not (
        repo / COMPOSE_RELATIVE
    ).is_file():  # Require the delivered Compose definition before creating runtime state.
        raise StackError(
            "Install this bundle into the existing v3 integration checkout first."
        )  # Explain which installation step is missing rather than creating partial state.
    path = repo / STATE_RELATIVE  # Select the checkout-local state file used by all later helper commands.
    if path.exists():  # Preserve an existing session instead of creating new resource identities.
        existing = read_json(path)  # Load its saved paths, ports, and ownership settings.
        if existing.get("repo") != str(
            repo
        ):  # Detect state copied from another checkout, whose mounts would point elsewhere.
            raise StackError(
                "This state belongs to another checkout; do not copy runtime state between repos."
            )  # Stop before operating on another checkout's resources.
        if (existing["chroma_host_port"], existing["rag_host_port"]) != (
            args.chroma_port,
            args.rag_port,
        ):  # Keep the existing port contract stable when init is repeated.
            raise StackError(
                "Existing session uses different ports. Reuse its ports or use a separate checkout."
            )  # Require the user to reconcile a port change rather than silently redirect callers.
        print("CHROMA_HTTP_SESSION_EXISTS")  # Report that the earlier session was retained.
        return  # Finish without rewriting an already configured session.
    chroma_port, rag_port = validate_port(args.chroma_port), validate_port(
        args.rag_port
    )  # Validate both host ports before allocating any Docker resource names.
    if chroma_port == rag_port:  # Prevent the two services from competing for one published host socket.
        raise StackError(
            "Chroma and RAG need distinct host ports."
        )  # Require separate published host ports for the database and application.
    owner = (
        "liam-chroma-http-" + uuid.uuid4().hex[:8]
    )  # Give this checkout a distinct Compose project and ownership-label value.
    work = (
        repo / "var/chroma-http/work"
    )  # Keep restored data, logs, and check records beneath the ignored runtime directory.
    previous_path = (
        repo / "var/rag-handoff/session.json"
    )  # Look for the earlier RAG session only to reuse compatible local cache settings.
    previous = (
        read_json(previous_path) if previous_path.is_file() else {}
    )  # Reuse prior metadata when it exists; otherwise use the explicit/default settings.
    cache = (
        Path(args.cache_dir or previous.get("cache_dir") or Path.home() / ".cache/chroma").expanduser().resolve()
    )  # Prefer an explicit cache, then the earlier cache, then the standard user cache.
    adc = (
        Path(
            args.adc_file
            or os.getenv("RAG_ADC_FILE", str(Path.home() / ".config/gcloud/application_default_credentials.json"))
        )
        .expanduser()
        .resolve()
    )  # Select an existing ADC path without reading or printing its credential contents.
    for directory in (work, cache):  # Prepare the local work and model-cache folders before they become Docker mounts.
        directory.mkdir(
            parents=True, exist_ok=True
        )  # Create missing directories while preserving any existing contents.
    for path_value in (
        work,
        cache,
        adc,
        repo,
    ):  # Validate all paths that will be supplied to Docker bind-mount arguments.
        if any(
            character in str(path_value) for character in (",", "\n", "\r")
        ):  # Reject characters that would be ambiguous in Docker's comma-delimited mount syntax.
            raise StackError(
                "Docker bind-mount paths in this helper cannot contain commas or line breaks."
            )  # Stop before Docker could interpret part of a path as another mount option.
    state = {
        "format_version": 1,
        "repo": str(repo),
        "owner": owner,
        "project": PROJECT,  # Record session format, absolute checkout, ownership, and project identity.
        "image_tag": "landmarkers-chroma-http:"
        + owner.rsplit("-", 1)[
            -1
        ],  # Use a checkout-specific image tag while later checks bind to the immutable image ID.
        "work_dir": str(work),
        "cache_dir": str(cache),
        "adc_file": str(adc),  # Record mount paths only; credential contents are never copied into this state.
        "chroma_host_port": chroma_port,
        "rag_host_port": rag_port,  # Keep both published host ports explicit and reproducible.
        "generation_location": os.getenv(
            "GCP_LOCATION", "global"
        ),  # Capture the chosen optional Gemini location at session creation.
        "generation_model": os.getenv(
            "GENERATIVE_MODEL", "gemini-3.1-flash-lite"
        ),  # Capture the chosen optional Gemini model without calling it during initialization.
        "manifest": {"uri": MANIFEST_URI, "generation": MANIFEST_GENERATION},
        "created_utc": now(),
    }  # Store the immutable manifest selection and the session creation timestamp.
    write_json(path, state)  # Save the completed session for all subsequent commands.
    print(
        json.dumps(
            {
                "status": "CHROMA_HTTP_CONFIGURED",
                "owner": owner,  # Report only non-secret configuration and local URLs.
                "chroma_url": f"http://127.0.0.1:{chroma_port}",  # Describe the database address reachable from this Docker host.  # noqa: E501
                "retrieval_url": f"http://127.0.0.1:{rag_port}/retrieve",
            },
            indent=2,
        )
    )  # Describe the separate retrieval-only application address on this host.


class Stack:  # Group operations around one selected checkout and its saved serving session.
    def __init__(self, repo):  # Load an existing session before any build, serving, or evidence operation.
        self.repo = Path(repo).resolve()  # Resolve the checkout once so all generated paths remain absolute.
        self.state_path = (
            self.repo / STATE_RELATIVE
        )  # Locate the saved session using the same checkout-relative convention as init.
        if not self.state_path.is_file():  # Require initialization rather than inventing ports or resource ownership.
            raise StackError("Run init first.")  # Tell the user which prerequisite establishes the missing session.
        self.state = read_json(self.state_path)  # Load the recorded runtime selection without modifying it.
        if self.state.get("repo") != str(self.repo):  # Check that the loaded state belongs to this actual checkout.
            raise StackError(
                "Runtime state belongs to another checkout."
            )  # Avoid controlling resources recorded by a different copy of the repository.
        self.work = Path(self.state["work_dir"])  # Resolve the retained work directory from the selected session.

    def save(self):  # Save changes to the selected session after successful operations.
        write_json(self.state_path, self.state)  # Persist only observed outcomes and non-secret settings.

    def attempt(self, label):  # Allocate a fresh evidence/log directory for one operation.
        path = (
            self.work / "checks" / stamp(label)
        )  # Use a timestamped name so a later attempt does not overwrite earlier diagnostics.
        path.mkdir(parents=True)  # Create the attempt directory and fail on an unexpected collision.
        return path  # Return the directory for the operation's logs and JSON records.

    def require_image(self):  # Require the image to match both the current source bytes and this session owner.
        hashes = source_hashes(self.repo)  # Recompute packaged-input hashes rather than trusting a stale build record.
        if self.state.get("code_sha256") != object_hash(hashes) or not self.state.get(
            "image_id"
        ):  # Reject missing images and source changes, including comment changes in image inputs.
            raise StackError(
                "Runtime source changed or has no matching image. Run build before testing it."
            )  # Require a new build before attributing runtime checks to changed source bytes.
        image = docker_object(
            "image", self.state["image_id"]
        )  # Inspect the exact image ID recorded by the successful build.
        labels = (
            image.get("Config", {}).get("Labels") or {}
        )  # Read the image labels used to check ownership and source identity.
        if (
            labels.get(OWNER_LABEL) != self.state["owner"] or labels.get(CODE_LABEL) != self.state["code_sha256"]
        ):  # Require both labels to agree with the selected session and source fingerprint.
            raise StackError(
                "Recorded image ownership or source label does not match this checkout."
            )  # Reject an image from a different checkout or source selection.
        if image.get("Architecture") != "amd64":  # Check the architecture required by the selected deployment workflow.
            raise StackError(
                "The handoff image must be linux/amd64 for the planned Cloud Run path."
            )  # Prevent an incompatible local image from being presented as cloud-ready.
        return image["Id"]  # Return the immutable image ID used by all subsequent commands.

    def environment(self):  # Translate session settings into the variables expected by the Compose definition.
        values = {
            "CHROMA_HTTP_IMAGE": self.state.get(
                "image_id", "image-not-built"
            ),  # Select the built image, or an explicit unusable sentinel before a build exists.
            "CHROMA_HTTP_OWNER": self.state["owner"],
            "CHROMA_HTTP_UID": str(os.getuid()),  # Pass ownership and the invoking user's numeric UID into Compose.
            "CHROMA_HTTP_GID": str(os.getgid()),
            "CHROMA_HTTP_WORK": self.state[
                "work_dir"
            ],  # Preserve group ownership and identify the persisted work-directory mount.
            "CHROMA_HTTP_CACHE": self.state["cache_dir"],
            "CHROMA_HTTP_ADC": self.state[
                "adc_file"
            ],  # Pass model-cache and existing ADC paths without exposing credential contents.
            "CHROMA_HTTP_PORT": str(self.state["chroma_host_port"]),  # Publish Chroma on the recorded host port.
            "CHROMA_HTTP_RAG_PORT": str(
                self.state["rag_host_port"]
            ),  # Publish the standalone RAG application on its separate recorded host port.
            "CHROMA_HTTP_PROJECT": self.state["project"],  # Supply the project selected for this session.
            "CHROMA_HTTP_GENERATION_LOCATION": self.state[
                "generation_location"
            ],  # Supply the optional generation location captured during init.
            "CHROMA_HTTP_GENERATION_MODEL": self.state["generation_model"],
        }  # Supply the optional generation model captured during init.
        return {**os.environ, **values}  # Pass settings directly; do not source or print credentials.

    def compose(
        self, *arguments, log=None, timeout=300, check=True
    ):  # Run Compose only with this checkout's selected file, project, and environment.
        return run(
            [
                "docker",
                "compose",
                "--project-name",
                self.state["owner"],
                "--file",  # Keep these service operations inside the explicitly owned Compose project.
                str(self.repo / COMPOSE_RELATIVE),
                *arguments,
            ],
            cwd=self.repo,  # Choose the separate Compose definition and pass literal command arguments.
            env=self.environment(),
            timeout=timeout,
            log=log,
            check=check,
        )  # Apply the selected variables, timeout, diagnostics, and exit-code policy.

    def container(self, service, required=True):  # Resolve exactly one owned container for a named service.
        result = self.compose(
            "ps", "--all", "--quiet", service, timeout=30
        )  # List containers in this Compose project, including stopped ones.
        identities = result.stdout.split()  # Parse container IDs without relying on human-formatted table columns.
        if not identities:  # Distinguish a service that has never been created from an existing container.
            if required:  # Require a container for operations that need an already-started service.
                raise StackError(
                    f"The {service} service has not been created. Run start."
                )  # Explain that start must create the selected service first.
            return None  # Allow callers such as prepare to inspect a legitimately absent service.
        if len(identities) != 1:  # Keep the demonstration checks unambiguous when multiple replicas are present.
            raise StackError(
                f"Expected exactly one {service} container for this demo stack."
            )  # Reject multiple container identities rather than checking an arbitrary replica.
        container = docker_object(
            "container", identities[0]
        )  # Read the sole container's actual image, labels, state, and start time.
        labels = (
            container.get("Config", {}).get("Labels") or {}
        )  # Read labels safely even when Docker provides no label mapping.
        if (
            labels.get(OWNER_LABEL) != self.state["owner"]
            or labels.get("com.docker.compose.project") != self.state["owner"]
        ):  # Require both the custom owner and the Compose project to match the session.
            raise StackError(
                "Container ownership differs from the selected stack."
            )  # Avoid stopping, attaching to, or certifying an unrelated container.
        return container  # Return the verified resource description to the requesting operation.

    def selection(self):  # Fingerprint the configuration whose success records are reusable together.
        return object_hash(
            {
                "image": self.state.get("image_id"),
                "source": self.state.get("code_sha256"),  # Include the exact image and packaged-source identities.
                "manifest": self.state["manifest"],
                "compose": sha256(
                    self.repo / COMPOSE_RELATIVE
                ),  # Include artifact selection and the raw Compose file bytes, even comments.
                "ports": [
                    self.state["chroma_host_port"],
                    self.state["rag_host_port"],
                ],  # Include the published host ports because they determine the tested addresses.
                "project": self.state["project"],
                "generation_model": self.state[
                    "generation_model"
                ],  # Include the project and optional generation model.
                "generation_location": self.state["generation_location"],
            }
        )  # Include the optional generation location before finalizing the configuration hash.

    def running_identity(self):  # Describe the currently running services and reject a mismatched image.
        self.require_image()  # Verify the selected image still matches the current packaged source.
        result = {}  # Accumulate one stable identity record for each required service.
        for name in ("chroma", "rag_http"):  # Require both the Chroma server and the standalone retrieval application.
            container = self.container(name)  # Inspect the selected owned container for this service.
            if (
                not container.get("State", {}).get("Running") or container.get("Image") != self.state["image_id"]
            ):  # Require an actively running container built from the recorded image ID.
                raise StackError(
                    f"{name} is stopped or uses a different image; inspect logs and run start."
                )  # Prevent a stopped or outdated service from satisfying a current check.
            result[name] = {
                "id": container["Id"],
                "started_at": container["State"]["StartedAt"],
            }  # Record both the container ID and start time to detect replacement or restart.
        return result  # Return identities used to bind later query evidence to these running processes.

    def build(self):  # Build the locked image and record the source bytes actually used.
        run(
            ["docker", "info", "--format", "{{.ServerVersion}}"], timeout=30
        )  # Fail promptly if Docker is unavailable before attempting a long build.
        hashes = source_hashes(self.repo)  # Capture the packaged inputs before Docker reads the build context.
        code = object_hash(hashes)  # Combine the individual file identities into the image's source label.
        directory = self.attempt("build")  # Allocate a distinct build log and result directory.
        print(
            f"Building the locked image. Log: {directory / 'build.log'}", flush=True
        )  # Show where progress and failures can be inspected while the build runs.
        run(
            [
                "docker",
                "build",
                "--platform",
                "linux/amd64",
                "--label",
                f"{OWNER_LABEL}={self.state['owner']}",  # Build for the selected architecture and label the image with this session owner.  # noqa: E501
                "--label",
                f"{CODE_LABEL}={code}",
                "-t",
                self.state["image_tag"],
                "-f",  # Also label the source fingerprint and assign the checkout-specific image tag.
                str(self.repo / "services/rag_service/Dockerfile"),
                str(self.repo),
            ],
            timeout=2400,  # Use the existing RAG Dockerfile and repository context with a bounded build time.
            log=directory / "build.log",
        )  # Retain Docker's build output in this attempt's log.
        if source_hashes(self.repo) != hashes:  # Recheck source bytes to detect edits made while Docker was building.
            raise StackError(
                "Source changed during the image build; build again with stable files."
            )  # Require a stable rebuild rather than attaching a misleading source fingerprint.
        image = docker_object(
            "image", self.state["image_tag"]
        )  # Resolve the finished tag to Docker's immutable image ID.
        self.state.update(
            image_id=image["Id"], code_sha256=code, code_hashes=hashes
        )  # Record the image ID and exact per-file hashes for later verification.
        self.save()  # Persist the successful build selection before running dependent checks.
        self.require_image()  # Check that Docker's result carries the expected ownership and source labels.
        write_json(
            directory / "build.json",
            {
                "status": "CHROMA_HTTP_IMAGE_BUILT",
                "image_id": image["Id"],  # Write a small build receipt identifying the actual result.
                "code_sha256": code,
                "code_hashes": hashes,
            },
        )  # Retain both the aggregate and individual source hashes for inspection.
        print(
            json.dumps({"status": "CHROMA_HTTP_IMAGE_BUILT", "image_id": image["Id"]}, indent=2)
        )  # Report build completion without claiming a live query or caller test has passed.

    def docker_options(
        self, credentials=False, network=False
    ):  # Assemble shared options for disposable test/preparation containers.
        options = [
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "--env",
            "HOME=/tmp/rag-home",  # Run as the WSL user and provide a writable temporary home.
            "--env",
            "UV_CACHE_DIR=/tmp/uv-cache",
            "--env",
            "PYTHONUNBUFFERED=1",  # Keep uv cache writable and flush Python diagnostic output promptly.
            "--env",
            "ANONYMIZED_TELEMETRY=False",
            "--env",
            f"RAG_GCP_PROJECT={self.state['project']}",
        ]  # Disable optional telemetry and supply the selected project setting.
        for source, target in (
            (self.state["work_dir"], "/work"),  # Mount the retained work directory for receipts and restored artifacts.
            (self.state["cache_dir"], "/tmp/rag-home/.cache/chroma"),
        ):  # Reuse the model cache so repeated queries need not download MiniLM again.
            options += [
                "--mount",
                f"type=bind,source={source},target={target}",
            ]  # Pass bind mounts as literal Docker arguments, without shell interpolation.
        if credentials:  # Mount user credentials only for operations that explicitly request them.
            if not Path(
                self.state["adc_file"]
            ).is_file():  # Require the configured ADC file before starting a credential-dependent container.
                raise StackError(
                    "Configured user ADC file is missing. Authenticate the account granted bucket access."
                )  # Stop with an authentication prerequisite rather than mounting a missing file.
            options += [
                "--mount",
                f"type=bind,source={self.state['adc_file']},target=/credentials/adc.json,readonly",  # Expose the existing ADC file read-only at a fixed container path.  # noqa: E501
                "--env",
                "GOOGLE_APPLICATION_CREDENTIALS=/credentials/adc.json",
            ]  # Point application libraries at that runtime mount, not at baked-in credentials.
        if network:  # Attach disposable HTTP checkers only when they need to reach the stack.
            options += [
                "--network",
                self.state["owner"] + "_default",
            ]  # Use the selected stack's own network for service-name resolution.
        return options  # Return options for the requested container operation.

    def prepare(self):  # Prepare the dedicated server directory from the pinned published snapshot.
        image = self.require_image()  # Use the verified built image for the restoration code.
        existing = self.container(
            "chroma", required=False
        )  # Check whether the server already owns the destination database directory.
        if existing and existing.get("State", {}).get(
            "Running"
        ):  # Never prepare or restore over a database currently served by Chroma.
            raise StackError(
                "Chroma is running. Use check; preparation must not touch a live server directory."
            )  # Direct the user to check the running server instead of replacing its files.
        directory = self.attempt("restore")  # Keep this restore attempt's diagnostics separate from earlier restores.
        command = [
            "docker",
            "run",
            "--rm",
            *self.docker_options(credentials=True),
            image,  # Run a temporary preparation container with the existing ADC mount.
            "uv",
            "run",
            "--no-sync",
            "python",
            "-m",
            "src.chroma_server",
            "--prepare-only",  # Invoke the restore wrapper in preparation-only mode without changing locked packages.
            "--restore-dir",
            "/work/server",
            "--manifest-uri",
            MANIFEST_URI,  # Select the dedicated database directory and producer-manifest URI.
            "--manifest-generation",
            str(MANIFEST_GENERATION),
            "--project",
            self.state["project"],
        ]  # Pin the manifest generation and pass the selected project explicitly.
        print(
            f"Restoring the pinned snapshot for the server. Log: {directory / 'restore.log'}", flush=True
        )  # Report where the bounded restore operation writes its diagnostics.
        result = run(
            command, timeout=900, log=directory / "restore.log"
        )  # Wait for the restore wrapper to finish successfully before checking its receipt.
        receipt = read_json(
            self.work / "server/restore-receipt.json"
        )  # Read the resulting manifest/archive verification receipt.
        if (
            receipt.get("manifest") != self.state["manifest"]
            or receipt.get("snapshot", {}).get("sha256") != SNAPSHOT_SHA256
        ):  # Require the exact manifest selection and expected archive SHA-256.
            raise StackError(
                "Server restore receipt differs from the selected new-bucket artifact."
            )  # Reject a restored artifact that differs from the agreed handoff.
        self.state["prepared_receipt"] = str(
            self.work / "server/restore-receipt.json"
        )  # Record the validated receipt location for later operations.
        self.save()  # Persist the successful preparation checkpoint.
        print(result.stdout[-3000:])  # Show the tail of the restore result while keeping the full output in its log.
        print(
            "CHROMA_HTTP_ARTIFACT_PREPARED"
        )  # Report preparation only; listening and retrieval still need start/check.

    def unit(self):  # Run focused serving and restore tests inside the selected image.
        image = self.require_image()  # Test the exact source already packaged in the selected image.
        directory = self.attempt("unit")  # Allocate a fresh test log and outcome record.
        command = [
            "docker",
            "run",
            "--rm",
            *self.docker_options(),
            image,  # Run a disposable test container with the shared work and cache mounts.
            "uv",
            "run",
            "--no-sync",
            "--with",
            "pytest==8.3.5",
            "python",
            "-m",
            "pytest",
            "-q",  # Use the locked environment and a pinned pytest runner with concise output.
            "tests/test_chroma_http_server.py",
            "tests/test_chroma_http_serving.py",  # Exercise the new server and HTTP application boundaries.
            "tests/test_rag_restore_increment.py",
            "tests/test_rag_serving_increment.py",
        ]  # Also cover the pre-existing restore and serving behavior affected by integration.
        result = run(
            command, timeout=600, log=directory / "unit.log"
        )  # Require a successful test exit status before writing a pass record.
        print(result.stdout)  # These focused tests use controlled boundaries and make no Gemini request.
        write_json(
            directory / "unit.json",
            {
                "status": "CHROMA_HTTP_UNIT_TESTS_PASSED",  # Create a test receipt only after the test process succeeds.  # noqa: E501
                "image_id": image,
                "code_sha256": self.state["code_sha256"],
            },
        )  # Bind those tests to the exact image and packaged-source fingerprint.
        self.state["unit_check"] = str(
            directory / "unit.json"
        )  # Select the latest passing image-test record for evidence collection.
        self.save()  # Save the test checkpoint for later collect calls.

    def wait_ready(self):  # Poll readiness with a fixed deadline after a start or restart.
        deadline = (
            time.monotonic() + 180
        )  # Use monotonic elapsed time so wall-clock adjustments cannot extend the deadline.
        last = "Startup has not yet completed."  # Keep the most recent readiness problem for a useful timeout message.
        while time.monotonic() < deadline:  # Retry only within the startup window.
            try:  # Allow transient connection or JSON errors while the service is becoming ready.
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{self.state['rag_host_port']}/health", timeout=5
                ) as response:  # Probe the standalone RAG health route through its published host port.
                    body = json.load(response)  # Read the health response as structured JSON.
                if (
                    body.get("connection_mode") == "http" and body.get("count") == COUNTS["total"]
                ):  # Require HTTP database mode and the measured corpus count before readiness succeeds.
                    return body  # Return the observed ready state to the caller.
                last = "RAG readiness did not report the expected HTTP-mode collection."  # Retain a precise diagnosis when a responding service describes the wrong selection.  # noqa: E501
            except (
                OSError,
                ValueError,
            ) as error:  # Treat unavailable sockets or malformed responses as retryable during startup.
                last = str(error)  # Remember the latest failure for the final bounded timeout.
            time.sleep(2)  # Pause briefly between probes instead of busy-polling the local service.
        raise StackError(
            f"Readiness timed out: {last}. Run logs; do not rebuild the embeddings."
        )  # Stop on persistent startup failure and direct the user to diagnostics.

    def start(self):  # Start or update only the two services owned by this session.
        self.require_image()  # Refuse to start an image that no longer matches the packaged source.
        if not (
            self.work / "server/restore-receipt.json"
        ).is_file():  # Require a prepared database receipt before starting the server.
            raise StackError(
                "Run prepare before starting the local server."
            )  # Explain that the snapshot must first be restored into the dedicated directory.
        if not Path(
            self.state["adc_file"]
        ).is_file():  # Check the existing ADC mount used by the optional RAG generation route.
            raise StackError(
                "The selected RAG application's ADC mount is missing."
            )  # Stop before Compose would create a missing-path mount instead of a credential file.
        network = docker_object(
            "network", self.state["owner"] + "_default", missing_ok=True
        )  # Inspect the expected network while allowing its first creation.
        if (
            network and (network.get("Labels") or {}).get("com.docker.compose.project") != self.state["owner"]
        ):  # Detect a network name already owned by another Compose project.
            raise StackError(
                "The requested network already belongs to another stack."
            )  # Preserve unrelated networks instead of reusing them accidentally.
        for service, port in (
            ("chroma", self.state["chroma_host_port"]),
            ("rag_http", self.state["rag_host_port"]),
        ):  # Check each published host port that a newly started service will need.
            container = self.container(
                service, required=False
            )  # Inspect any existing owned container before testing its published port.
            if not container or not container.get("State", {}).get(
                "Running"
            ):  # Skip the bind probe for a running owned container that already occupies its port.
                with socket.socket() as probe:  # Use a short-lived socket solely to check whether the host port is available.  # noqa: E501
                    try:  # Convert a failed bind into an actionable port-conflict error.
                        probe.bind(
                            ("127.0.0.1", port)
                        )  # Attempt to reserve the configured loopback port, then release it with the context.
                    except (
                        OSError
                    ) as error:  # Distinguish an occupied/unusable host port from later container startup errors.
                        raise StackError(
                            f"Host port {port} is already occupied. Keep unrelated services intact."
                        ) from error  # Stop instead of killing whichever unrelated service currently uses the port.
        self.compose(
            "config", "--quiet"
        )  # Validate resolved Compose configuration without printing environment values.
        directory = self.attempt("start")  # Give this start attempt its own log.
        self.compose(
            "up", "--detach", "chroma", "rag_http", log=directory / "start.log", timeout=300
        )  # Start/update the database and retrieval app in the background within this project.
        self.wait_ready()  # Wait for the application to observe the expected live HTTP collection.
        self.state["started_selection"] = (
            self.selection()
        )  # Bind the started services to the current image/artifact/Compose settings.
        self.state["last_started_utc"] = (
            now()
        )  # Record when readiness was observed, independently of container start timestamps.
        self.save()  # Persist this successful startup selection.
        print(
            "CHROMA_HTTP_STACK_READY: run check to verify HTTP queries and contents."
        )  # Report readiness while making clear that real queries are a separate checkpoint.

    def check(
        self, generate=False, restart=False
    ):  # Verify the database HTTP API and application retrieval against the selected artifact.
        identities = self.running_identity()  # Capture the two running service identities before making test requests.
        if (
            self.state.get("started_selection") != self.selection()
        ):  # Require the current configuration to be the one most recently started.
            raise StackError(
                "Compose or image selection changed. Run start before checking this configuration."
            )  # Prevent checks against services still using an older Compose/image selection.
        directory = self.attempt(
            "after-restart" if restart else "http"
        )  # Distinguish a normal query attempt from the one performed after restart.
        relative = directory.relative_to(
            self.work
        )  # Convert the host attempt path into the corresponding /work mount suffix.
        image = self.require_image()  # Select the exact built image for the disposable direct HTTP checker.
        print(
            f"Checking real HTTP retrieval. Evidence: {directory}", flush=True
        )  # Show where this attempt's query results and diagnostics will be retained.
        command = [
            "docker",
            "run",
            "--rm",
            *self.docker_options(network=True),
            image,  # Join a disposable checker container to the owned network without mounting ADC.
            "uv",
            "run",
            "--no-sync",
            "python",
            "-m",
            "src.chroma_http_check",
            "--host",
            "chroma",  # Run the direct Chroma checker against the server's Docker DNS name.
            "--port",
            "8000",
            "--output",
            f"/work/{relative}/chroma-http.json",
        ]  # Use the server's internal port and write a JSON result through the work mount.
        run(
            command, timeout=600, log=directory / "chroma-check.log"
        )  # Require the direct HTTP checker to finish successfully before trusting its result.
        chroma = read_json(
            directory / "chroma-http.json"
        )  # Read measured counts, vector information, and query outcomes from that checker.
        if (
            chroma.get("status") != "CHROMA_HTTP_VERIFIED" or chroma.get("counts") != COUNTS
        ):  # Require both the success marker and the exact per-type/total counts.
            raise StackError(
                "The HTTP checker did not confirm the expected collection counts."
            )  # Reject a reachable server whose collection does not match the expected corpus.
        payload = json.dumps(
            {"query": "window repairs"}
        ).encode()  # Use the same small query across the database and application acceptance checks.
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.state['rag_host_port']}/retrieve",  # Build a separate request to the standalone retrieval-only route.  # noqa: E501
            data=payload,
            headers={"Content-Type": "application/json"},
        )  # Encode the request as JSON rather than relying on a client library default.
        with urllib.request.urlopen(
            request, timeout=180
        ) as response:  # Send the retrieval request with a bounded allowance for query-model loading.
            retrieval = validate_retrieval(
                json.load(response)
            )  # Validate artifact identity, rule matches, and permit matches in the application result.
        if (
            "report" in retrieval or retrieval.get("generation_performed") is not False
        ):  # Require a retrieval-only response with no report and generation_performed false.
            raise StackError(
                "The retrieval-only route unexpectedly returned a generated report."
            )  # Reject a route that returns a generated report when only context was requested.
        write_json(directory / "retrieval.json", retrieval)  # Preserve the actual response as reviewable evidence.
        record = {
            "status": "CHROMA_HTTP_AND_RETRIEVAL_PASSED",
            "checked_utc": now(),  # Record success only after both HTTP database and application checks pass.
            "selection": self.selection(),
            "image_id": image,
            "code_sha256": self.state[
                "code_sha256"
            ],  # Bind the observation to the current configuration, image, and source bytes.
            "containers": identities,
            "manifest": self.state["manifest"],  # Bind it to the exact running service instances and selected manifest.
            "snapshot_sha256": SNAPSHOT_SHA256,
            "chroma_check": chroma,  # Retain the archive fingerprint and measured direct-check result.
            "gemini_check": "NOT_REQUESTED",
            "actual_caller_check": "PENDING",
        }  # Keep unperformed Gemini and actual-caller checks explicitly unclaimed.
        if generate:  # Call Gemini only when the operator explicitly requested the generation check.
            generation_request = urllib.request.Request(
                f"http://127.0.0.1:{self.state['rag_host_port']}/query",  # Use the existing combined /query route for that optional provider request.  # noqa: E501
                data=payload,
                headers={"Content-Type": "application/json"},
            )  # Reuse the query JSON so generation is compared with the same retrieval input.
            with urllib.request.urlopen(
                generation_request, timeout=240
            ) as response:  # Allow a bounded provider response time for the combined route.
                generated = validate_retrieval(
                    json.load(response)
                )  # Require the generated response to retain valid retrieval and artifact information.
            if (
                not isinstance(generated.get("report"), str) or not generated["report"].strip()
            ):  # Require actual nonempty generated report text before claiming generation success.
                raise StackError(
                    "The combined route did not return an actual generated report."
                )  # Stop rather than accepting an empty or missing provider answer.
            write_json(
                directory / "generation.json", generated
            )  # Keep the actual generated response separate from retrieval-only evidence.
            record["gemini_check"] = (
                "PASSED"  # Mark generation passed only after the real combined response was validated.
            )
        if (
            identities != self.running_identity()
        ):  # Check for restarts or replacements that occurred while requests were in flight.
            raise StackError(
                "A service restarted during the check. Rerun against stable containers."
            )  # Reject mixed-instance results and require another check against stable services.
        write_json(
            directory / "check.json", record
        )  # Publish the completed query checkpoint after all requested boundaries pass.
        self.state["last_check"] = str(
            directory / "check.json"
        )  # Select this query attempt as the latest current local check.
        if generate:  # Retain an independent pointer when this attempt also tested real generation.
            self.state["last_generation_check"] = str(
                directory / "check.json"
            )  # Retain generation evidence when a later retrieval-only restart check runs.
        self.save()  # Persist the latest successfully observed query checkpoints.
        print(
            json.dumps(
                {
                    "status": record["status"],
                    "gemini_check": record[
                        "gemini_check"
                    ],  # Summarize the actual result and whether generation was included.
                    "evidence": str(directory),
                },
                indent=2,
            )
        )  # Show the retained evidence directory for detailed inspection.
        return record  # Return the same validated record for restart-check to reference.

    def restart_check(self):  # Prove the prepared collection is still queryable after a real server restart.
        before = self.running_identity()["chroma"]  # Capture Chroma's container ID and start time before restarting it.
        self.compose(
            "restart", "chroma", timeout=90
        )  # Restart only this session's Chroma service, preserving its mounted database.
        self.wait_ready()  # Wait for the retrieval app to observe the database as ready again.
        after = self.running_identity()["chroma"]  # Read Chroma's identity after Docker reports the restart.
        if (
            before["started_at"] == after["started_at"]
        ):  # Require a changed process start time, rather than assuming restart succeeded.
            raise StackError(
                "Docker did not report a new Chroma start time."
            )  # Stop if Docker did not provide evidence of an actual restart.
        check = self.check(restart=True)  # Repeat the live query checks against the restarted server.
        record = {
            "status": "CHROMA_HTTP_RESTART_PASSED",
            "before": before,
            "after": after,  # Link the observed before/after identities to the successful post-restart check.
            "selection": self.selection(),
            "check_file": self.state["last_check"],  # Retain the tested selection and exact dependent query record.
            "checked_utc": check["checked_utc"],
        }  # Use the query observation time for the completed restart evidence.
        path = Path(self.state["last_check"]).with_name(
            "restart.json"
        )  # Place the restart receipt alongside the query it depends on.
        write_json(path, record)  # Write the verified restart receipt.
        self.state["restart_check"] = str(path)  # Record its location so collect can require a current restart result.
        self.save()  # Persist the completed restart checkpoint.
        print("CHROMA_HTTP_RESTART_PASSED")  # Report restart verification only after the repeated real query succeeds.

    def attach(self, name):  # Attach one explicitly chosen existing caller to the owned Docker network.
        if not re.fullmatch(
            r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", name
        ):  # Accept a plain Docker container name, avoiding ambiguous argument strings.
            raise StackError(
                "Supply the actual existing Docker container name."
            )  # Require the observed caller name instead of guessing a container.
        self.running_identity()  # Verify the serving stack is running with the selected image first.
        target = docker_object("container", name)  # Inspect the exact caller the operator selected.
        if not target.get("State", {}).get(
            "Running"
        ):  # Require a running caller before changing its network attachment.
            raise StackError(
                "The selected caller is not running; start it through its own workflow."
            )  # Leave the caller's own start/build process under its existing workflow.
        network = self.state["owner"] + "_default"  # Choose the network belonging to this serving session.
        if network not in target.get("NetworkSettings", {}).get(
            "Networks", {}
        ):  # Avoid reattaching a container that is already connected.
            run(
                ["docker", "network", "connect", network, name], timeout=30
            )  # Connect only the selected caller to the Chroma/RAG network.
        print(
            json.dumps(
                {
                    "status": "CALLER_NETWORK_ATTACHED",
                    "container": name,
                    "network": network,  # Report the caller and network that were actually attached.
                    "chroma": "http://chroma:8000",
                    "retrieval": "http://rag_http:8001/retrieve",  # Provide Docker-internal database and retrieval addresses on that network.  # noqa: E501
                    "next": "Run peer. Network attachment alone is not application integration.",
                },
                indent=2,
            )
        )  # Keep network attachment distinct from a successful caller request.

    def peer(
        self, name, python_executable="python", direct=False
    ):  # Run a boundary probe inside the actual selected caller environment.
        server_identities = (
            self.running_identity()
        )  # Capture serving identities before executing the caller-side request.
        target = docker_object("container", name)  # Inspect the caller's current container identity.
        if not target.get("State", {}).get(
            "Running"
        ):  # Require a running caller rather than silently starting another test environment.
            raise StackError("The selected caller is not running.")  # Stop when the actual caller is unavailable.
        if self.state["owner"] + "_default" not in target.get("NetworkSettings", {}).get(
            "Networks", {}
        ):  # Require the explicitly selected caller to be attached to the owned network.
            raise StackError(
                "Attach this explicitly selected caller to the HTTP stack network first."
            )  # Explain the missing network prerequisite before attempting service-name requests.
        if not re.fullmatch(
            r"[a-zA-Z0-9_./-]+", python_executable
        ):  # Accept a plain executable path that Docker can invoke directly.
            raise StackError(
                "Supply a plain Python executable path inside the caller."
            )  # Reject shell-style expressions in the caller interpreter selection.
        script = (self.repo / "scripts/check_chroma_peer.py").read_text(
            encoding="utf-8"
        )  # Read the delivered probe script to send to the caller's own interpreter.
        directory = self.attempt("peer")  # Retain this caller attempt in a distinct evidence directory.
        command = [
            "docker",
            "exec",
            "-i",
            "--env",
            "NICK_CHROMA_URL=http://chroma:8000",  # Execute within the existing container and pass this stack's database destination.  # noqa: E501
            "--env",
            "NICK_RETRIEVAL_URL=http://rag_http:8001/retrieve",
        ]  # Bind this probe to this stack without changing the caller's persistent configuration.
        if direct:  # Enable the additional direct SDK check only when explicitly selected.
            command += [
                "--env",
                "CHROMA_CALLER_DIRECT=1",
            ]  # Request an actual SDK query in the caller's own environment.
        process = subprocess.run(
            [*command, name, python_executable, "-"],
            input=script,  # Feed the probe over stdin without editing files inside the caller container.
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=240,
        )  # Capture its JSON output and diagnostics under a bounded execution time.
        (directory / "peer.log").write_text(
            process.stdout + process.stderr, encoding="utf-8"
        )  # Keep complete caller diagnostics locally for troubleshooting.
        if process.returncode:  # Require successful execution before interpreting output as a pass record.
            raise StackError(
                f"Caller probe failed. See {directory / 'peer.log'}; it must run in Nick's actual container."
            )  # Preserve failures from the actual caller instead of substituting a passing test container.
        result = json.loads(process.stdout)  # Parse the caller probe's structured result.
        if result.get("status") != "CHROMA_CALLER_BOUNDARY_PASSED":  # Require the probe's own completion marker.
            raise StackError(
                "Caller did not report a successful boundary check."
            )  # Reject output that does not attest the intended boundary check.
        if (
            result.get("chroma_url") != "http://chroma:8000"
            or result.get("retrieval_url") != "http://rag_http:8001/retrieve"
        ):  # Check the probe used this session's intended database and retrieval addresses.
            raise StackError(
                "Caller probe reached another configured destination."
            )  # Reject a pass against a different configured service.
        current_target = docker_object(
            "container", name
        )  # Inspect the caller again to detect replacement or restart during the probe.
        if (
            current_target.get("Id") != target["Id"]
            or current_target.get("State", {}).get("StartedAt") != target["State"]["StartedAt"]
            or server_identities != self.running_identity()
        ):  # Require stable caller and server identities throughout the operation.
            raise StackError(
                "Caller or server changed during the probe; repeat it against the current running services."
            )  # Repeat rather than combining evidence from different process instances.
        result.update(
            container_name=name,
            container_id=target["Id"],
            caller_started_at=target["State"]["StartedAt"],  # Record the caller's actual name, ID, and start time.
            servers=server_identities,
            selection=self.selection(),
            checked_utc=now(),  # Bind the result to the server instances, configuration, and observation time.
            scope="Named caller can reach Chroma and retrieval API; full orchestrator /analyze remains separate.",
        )  # State the limited boundary-test scope; the full /analyze flow is still separate.
        write_json(directory / "peer.json", result)  # Write the completed caller-boundary record.
        self.state["peer_check"] = str(
            directory / "peer.json"
        )  # Select this actual-caller observation for later evidence collection.
        self.save()  # Persist the observed caller checkpoint.
        print(json.dumps(result, indent=2))  # Report the actual caller result with its explicit scope.

    def collect(self):  # Collect only compatible, current small records for a reviewable Git handoff.
        identities = self.running_identity()  # Check the actual current services before accepting saved query evidence.
        check_path = Path(
            self.state.get("last_check", "/missing")
        )  # Locate the latest successful query record, or an intentionally missing sentinel.
        restart_path = Path(
            self.state.get("restart_check", "/missing")
        )  # Locate the saved restart receipt required for this completed handoff.
        if (
            not check_path.is_file() or not restart_path.is_file()
        ):  # Require both records before creating a completed-server evidence directory.
            raise StackError(
                "Run check and restart-check before collecting a completed local server handoff."
            )  # Explain the missing acceptance checks instead of assembling a partial success report.
        check, restart = read_json(check_path), read_json(
            restart_path
        )  # Load the selected query and restart observations for identity checks.
        if (
            check.get("selection") != self.selection() or restart.get("selection") != self.selection()
        ):  # Require both observations to refer to the current image and configuration.
            raise StackError(
                "Saved checks refer to another image/configuration; repeat the checks."
            )  # Reject saved pass records from another configuration.
        if (
            check.get("containers") != identities or restart.get("after") != identities["chroma"]
        ):  # Require the exact verified running instances and post-restart Chroma identity.
            raise StackError(
                "The running services changed after verification; repeat check and restart-check."
            )  # Reject evidence made stale by a subsequent service restart or replacement.
        directory = (
            self.repo / "docs/evidence/milestone3/chroma-http" / stamp("server")
        )  # Create a new Git-visible handoff directory while preserving earlier evidence.
        directory.mkdir(parents=True)  # Allocate that evidence directory only after required local checks are current.
        selected = [
            (check_path, "http-check.json"),
            (restart_path, "restart.json"),  # Select the query and restart receipts for the handoff.
            (
                check_path.parent / "retrieval.json",
                "retrieval.json",
            ),  # Include actual retrieved source matches, not only a success marker.
            (self.work / "server/restore-receipt.json", "restore-receipt.json"),
        ]  # Include the producer-manifest/archive restoration receipt.
        peer_status = "PENDING"  # Leave actual-caller integration pending unless current caller evidence is found.
        generation_status = "NOT_REQUESTED"  # Do not imply that this retrieval-only workflow has called Gemini.
        unit_status = "NOT_RECORDED"  # Do not infer passing image tests from the existence of unrelated test logs.
        unit_path = Path(
            self.state.get("unit_check", "/missing")
        )  # Locate the most recently recorded focused image-test result.
        if unit_path.is_file():  # Consider tests only when a retained result file exists.
            unit = read_json(
                unit_path
            )  # Associate the focused tests with the actual image and source used by the runtime checks.
            if (
                unit.get("status") == "CHROMA_HTTP_UNIT_TESTS_PASSED"
                and unit.get("image_id") == self.state["image_id"]
                and unit.get("code_sha256") == self.state["code_sha256"]
            ):  # Accept test success only for the selected image and source fingerprint.
                selected.append((unit_path, "unit-tests.json"))  # Include the matching test receipt in the handoff.
                unit_status = "PASSED"  # Report the selected image's focused tests as passed.
        generation_path = Path(
            self.state.get("last_generation_check", "/missing")
        )  # Locate the independently retained optional generation check.
        if generation_path.is_file():  # Consider generation only when a recorded provider request exists.
            generation = read_json(generation_path)  # Read that request's actual outcome and configuration identity.
            if (
                generation.get("selection") == self.selection() and generation.get("gemini_check") == "PASSED"
            ):  # Require a passing generation check for this same configuration selection.
                selected.append(
                    (generation_path, "generation-check.json")
                )  # Include its configuration-bound completion record.
                selected.append(
                    (generation_path.parent / "generation.json", "generation.json")
                )  # Include the actual generated output for review.
                generation_status = "PASSED"  # Report generation passed only for that matching saved result.
        peer_path = Path(self.state.get("peer_check", "/missing"))  # Locate any standalone caller-boundary evidence.
        if peer_path.is_file():  # Consider a caller check only when it was actually recorded.
            peer = read_json(peer_path)  # Load its observed caller and server identities.
            caller = docker_object(
                "container", peer.get("container_id", "missing"), missing_ok=True
            )  # Inspect the actual caller by its recorded immutable container ID.
            current_caller = (
                caller
                and caller.get("State", {}).get("Running")
                and caller["State"]["StartedAt"] == peer.get("caller_started_at")
            )  # Require the caller to still be running with the same start time.
            if (
                peer.get("selection") == self.selection() and peer.get("servers") == identities and current_caller
            ):  # Require the same configuration, server instances, and still-current caller.
                selected.append((peer_path, "peer.json"))  # Include the matching actual-caller record.
                peer_status = (
                    "DIRECT_SDK_PASSED" if peer.get("direct_chroma_query") == "PASSED" else "BOUNDARY_PASSED"
                )  # Distinguish a direct Chroma SDK query from a basic HTTP boundary check.
        v3_status, v3_peer_status = (
            "PENDING",
            "PENDING",
        )  # Keep common-v3 serving and its actual caller as separate unperformed checks.
        v3_path = Path(self.state.get("v3_check", "/missing"))  # Locate the last common-v3 serving record.
        if v3_path.is_file():  # Consider common-v3 integration only if a check was recorded.
            v3 = read_json(v3_path)  # Load its observed configuration and containers.
            common = docker_object(
                "container", self.state.get("v3_container_id", "missing"), missing_ok=True
            )  # Inspect the recorded common-v3 RAG container, allowing an absent old instance.
            expected_v3 = object_hash(
                {
                    "stack": self.selection(),
                    "base_compose": sha256(
                        self.repo / "docker-compose.yml"
                    ),  # Recompute common-v3 identity from this stack and the base Compose bytes.
                    "port": self.state.get("v3_port", 18002),
                }
            )  # Include the selected common-v3 host port in that identity.
            common_identity = (
                {"id": common["Id"], "started_at": common["State"]["StartedAt"]} if common else None
            )  # Describe the current common-v3 instance, if it still exists.
            valid_v3 = (
                common and common.get("State", {}).get("Running") and common.get("Image") == self.state["image_id"]
            )  # Require the common service to be running from the selected image.
            valid_v3 = (
                valid_v3
                and v3.get("selection") == expected_v3
                and v3.get("containers") == {"chroma": identities["chroma"], "rag_service": common_identity}
            )  # Also require matching configuration and exact Chroma/RAG process identities.
            if valid_v3:  # Only current common-v3 evidence may be promoted to a passing handoff field.
                selected.append((v3_path, "v3.json"))  # Include that validated common-v3 query record.
                v3_status = "PASSED"  # Report that common-v3 serving passed for the current selection.
                v3_peer_path = Path(
                    self.state.get("v3_peer", "/missing")
                )  # Locate any additional actual-caller check against common-v3.
                if v3_peer_path.is_file():  # Consider the caller check only when its own result was recorded.
                    common_peer = read_json(
                        v3_peer_path
                    )  # Read the caller identity and service configuration it tested.
                    peer_container = docker_object(
                        "container", common_peer.get("caller_container_id", "missing"), missing_ok=True
                    )  # Inspect the recorded caller instance instead of trusting its saved name.
                    valid_peer = (
                        peer_container
                        and peer_container.get("State", {}).get("Running")
                        and peer_container["State"]["StartedAt"] == common_peer.get("caller_started_at")
                    )  # Require the caller to still be running with the same observed start time.
                    if (
                        valid_peer
                        and common_peer.get("selection") == expected_v3
                        and common_peer.get("containers") == v3["containers"]
                    ):  # Require its selection and serving instances to match the accepted v3 result.
                        selected.append(
                            (v3_peer_path, "v3-peer.json")
                        )  # Include the valid common-v3 caller-boundary record.
                        v3_peer_status = (
                            "BOUNDARY_PASSED"  # Report a boundary pass without claiming full application orchestration.
                        )
            else:  # Keep an earlier common-v3 result visible as stale when current identities differ.
                v3_status = "STALE_NEEDS_RECHECK"  # Preserve an earlier pass without presenting it as current integration evidence.  # noqa: E501
        for source, destination in selected:  # Copy only the specifically selected small JSON records.
            value = read_json(source)  # Read each record so irrelevant local paths can be removed from its shared copy.
            if (
                destination == "restore-receipt.json"
            ):  # Sanitize restore-location paths without changing the stored artifact fingerprints.
                value.pop("index_dir", None)  # Keep host/container paths out of the shared artifact identity.
                value.pop("chroma_dir", None)  # Remove the local database-directory path from the shared receipt copy.
            write_json(
                directory / destination, value
            )  # Write the selected, scoped copy into the new handoff directory.
        commit = run(
            ["git", "-C", str(self.repo), "rev-parse", "HEAD"]
        ).stdout.strip()  # Record the source checkout commit separately from runtime file/image fingerprints.
        handoff = {
            "status": "LOCAL_CHROMA_HTTP_VERIFIED",
            "created_utc": now(),  # Create the handoff summary only after required local serving checks pass.
            "checkout_commit_at_collection": commit,
            "code_sha256": self.state[
                "code_sha256"
            ],  # Distinguish the commit at collection from the later commit that includes evidence.
            "code_hashes": self.state["code_hashes"],
            "image_id": self.state[
                "image_id"
            ],  # Retain per-file source identities and the image ID actually exercised.
            "manifest": self.state["manifest"],
            "snapshot_sha256": SNAPSHOT_SHA256,  # Record the immutable manifest selection and archive checksum.
            "collection": "nyc_landmarks",
            "counts": COUNTS,  # State the collection and measured corpus counts expected by the checks.
            "embedding": {
                "model": "all-MiniLM-L6-v2",
                "dimension": 384,
            },  # Document the query/corpus embedding model and vector dimension.
            "chroma_host_url": f"http://127.0.0.1:{self.state['chroma_host_port']}",  # Mark this published address as host loopback, not a remote teammate URL.  # noqa: E501
            "same_network_chroma": "http://chroma:8000",
            "same_network_retrieval": "http://rag_http:8001/retrieve",  # Document the database and retrieval addresses within the connected Docker network.  # noqa: E501
            "peer_check": peer_status,
            "v3_integration": v3_status,
            "v3_caller_check": v3_peer_status,  # Keep standalone-caller, common-v3, and v3-caller outcomes distinct.
            "unit_tests": unit_status,
            "gemini_check": generation_status,
            "full_analyze_check": "NOT_ASSERTED",  # Report test/generation scope and leave the complete application request unasserted.  # noqa: E501
            "cloud_deployment": "SEE_SEPARATE_CLOUD_EVIDENCE",
        }  # Keep cloud deployment proof in its separate deployment evidence records.
        write_json(
            directory / "handoff.json", handoff
        )  # Write the structured summary for reviewers and subsequent handoffs.
        (
            directory / "README.md"
        ).write_text(  # Render a short README from observed statuses without inventing unperformed results.
            "# Separate Chroma HTTP handoff\n\n"  # Begin the human-readable handoff heading.
            "Local Chroma HTTP query, retrieval-only API, and restart checks passed.\n\n"  # Describe the required local checks that completed successfully.  # noqa: E501
            f"Focused tests for the selected image: **{unit_status}**.\n\n"  # Show whether tests matched this selected image.  # noqa: E501
            f"Standalone caller boundary: **{peer_status}**. Common v3 integration: **{v3_status}**.\n\n"  # Report standalone caller and common-v3 outcomes independently.  # noqa: E501
            f"Common v3 caller boundary: **{v3_peer_status}**. Complete `/analyze`: **not asserted**.\n\n"  # Keep actual v3 caller and full /analyze status explicit.  # noqa: E501
            "This proves serving/persistence boundaries, not retrieval relevance or model accuracy. "  # Explain the limits of serving and persistence evidence.  # noqa: E501
            "Code hashes identify the tested source; report the eventual Git commit separately. "  # Separate runtime source fingerprints from the eventual Git evidence commit.  # noqa: E501
            "Loopback URLs are only for the Docker host that ran these checks.\n",
            encoding="utf-8",
        )  # Explain the local-only reachability of published loopback URLs.
        print(
            f"CHROMA_HTTP_HANDOFF_READY: {directory}"
        )  # Display the exact directory that is ready for review and Git staging.

    def status(self):  # Print a limited non-secret session summary for the operator.
        fields = {
            key: self.state.get(key)
            for key in (
                "owner",
                "project",
                "image_id",
                "code_sha256",
                "manifest",  # Select only identity, artifact, and checkpoint-path fields for display.
                "chroma_host_port",
                "rag_host_port",
                "last_check",
                "restart_check",
                "peer_check",
            )
        }  # Include published ports and the retained local/caller check locations.
        print(json.dumps(fields, indent=2))  # Never print ADC contents, environment dumps, or tokens.


def main():  # Parse one explicit workflow operation from the command line.
    parser = argparse.ArgumentParser(description=__doc__)  # Describe this helper in its built-in command help.
    parser.add_argument(
        "--repo", type=Path, default=Path.cwd()
    )  # Default to the current checkout while allowing an explicit repository path.
    actions = parser.add_subparsers(
        dest="action", required=True
    )  # Require an action so invoking the helper cannot silently start a workflow.
    init = actions.add_parser("init")  # Expose initialization separately from building or starting services.
    init.add_argument(
        "--chroma-port", type=int, default=18000
    )  # Choose the default host port for the separate Chroma API.
    init.add_argument(
        "--rag-port", type=int, default=18003
    )  # Choose a distinct default host port for the standalone retrieval app.
    init.add_argument("--adc-file")  # Allow an explicitly selected existing ADC file during initial configuration.
    init.add_argument("--cache-dir")  # Allow reuse of an explicit MiniLM cache directory.
    for name in (
        "build",
        "unit",
        "prepare",
        "start",
        "restart-check",
        "collect",
        "status",
        "logs",
        "stop",
    ):  # Expose the individually reviewable build, test, serving, and evidence checkpoints.
        actions.add_parser(name)  # Register each action without invoking it during argument parsing.
    check = actions.add_parser(
        "check"
    )  # Expose real database/application retrieval as a separate acceptance checkpoint.
    check.add_argument(
        "--generate", action="store_true", help="Make one additional real Gemini request through /query"
    )  # Make a real Gemini call an explicit opt-in addition to the retrieval check.
    attach = actions.add_parser("attach")  # Expose targeted network attachment for an existing caller.
    attach.add_argument(
        "--container", required=True
    )  # Require the actual selected caller name before attaching anything.
    peer = actions.add_parser("peer")  # Expose the check that executes inside the actual caller environment.
    peer.add_argument("--container", required=True)  # Require an explicit caller identity for integration evidence.
    peer.add_argument(
        "--python", default="python"
    )  # Use the caller's selected Python executable without installing anything into it.
    peer.add_argument(
        "--direct", action="store_true", help="Also query Chroma using chromadb==1.5.9 installed in the actual caller"
    )  # Make the caller's compatible Chroma SDK query an explicit additional check.
    args = parser.parse_args()  # Parse and validate the requested action and its options.
    try:  # Turn expected operational failures into concise stop messages.
        if args.action == "init":  # Handle initialization before constructing a Stack that requires existing state.
            initialize(args.repo, args)  # Create or validate the saved serving session.
            return  # Finish without starting or testing services as an initialization side effect.
        stack = Stack(args.repo)  # Load the selected session for all operations that depend on it.
        if args.action == "check":  # Dispatch the live retrieval check and its explicit generation option.
            stack.check(args.generate)  # Run the requested retrieval boundaries, optionally including Gemini.
        elif args.action == "restart-check":  # Dispatch the actual server-restart acceptance checkpoint.
            stack.restart_check()  # Restart the owned server and repeat live content checks.
        elif args.action == "attach":  # Dispatch attachment of the explicitly selected caller.
            stack.attach(args.container)  # Connect only that existing caller to the stack network.
        elif args.action == "peer":  # Dispatch the actual-caller boundary probe.
            stack.peer(
                args.container, args.python, args.direct
            )  # Use its selected interpreter and optional direct SDK query.
        elif args.action == "logs":  # Inspect diagnostics from only this stack's two services.
            result = stack.compose(
                "logs", "--no-color", "--tail", "120", "chroma", "rag_http"
            )  # Limit output to the recent logs without terminal color escapes.
            print(result.stdout)  # Show those selected diagnostics for troubleshooting.
        elif (
            args.action == "stop"
        ):  # Handle stopping explicitly so stored artifacts and unrelated projects are preserved.
            stack.compose("stop", "chroma", "rag_http")  # Retain the index and every unrelated container.
            print("CHROMA_HTTP_STACK_STOPPED")  # Report that only the owned serving stack was stopped.
        else:  # Dispatch the remaining registered zero-argument operations.
            getattr(stack, args.action)()  # Call the method named by the already validated action choice.
    except (
        StackError,
        OSError,
        ValueError,
        KeyError,
        subprocess.SubprocessError,
    ) as error:  # Catch expected workflow, filesystem, parsing, state, and subprocess failures.
        raise SystemExit(f"STOP: {error}") from error  # Exit unsuccessfully with the underlying actionable diagnosis.


if __name__ == "__main__":  # Keep importing these helpers safe for focused host tests.
    main()  # Run the workflow CLI only when this file is executed as the program.
