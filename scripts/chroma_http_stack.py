"""Build, restore, and verify the separate Chroma HTTP service for the M3 handoff."""

import argparse  # Keep expensive or state-changing steps explicit.
from datetime import datetime, timezone  # Record unambiguous evidence timestamps.
import hashlib  # Bind runtime evidence to the actual source and image.
import json  # Read state and emit small, reviewable evidence files.
import os  # Use the WSL user's identity and existing credential location.
from pathlib import Path  # Keep generated files beneath this checkout.
import re  # Validate caller/container names before invoking Docker.
import shutil  # Copy only selected small evidence files into Git.
import socket  # Detect a host-port conflict before starting a new stack.
import subprocess  # Pass commands as argument lists, without a shell.
import sys  # Select this Python interpreter for host-side helpers.
import time  # Bound readiness polling instead of declaring startup successful early.
import urllib.error  # Preserve HTTP failure details in diagnostics.
import urllib.request  # Test the application API without installing host dependencies.
import uuid  # Give each checkout its own Compose project and network.

PROJECT = "apcomp-215-508000"
DATA_VERSION = "data-2026-10-26_v3"
BUILD_ID = "rag-20261101-174719-62c46847"
MANIFEST_URI = f"gs://landmarkersai/rag-indexes/{DATA_VERSION}/{BUILD_ID}/manifest.json"
MANIFEST_GENERATION = 1794127841762576
SNAPSHOT_SHA256 = "592d0a60a01fd2cf4ea64f6f0a03eff88bb3dfa038970c44cf78238debbdda56"
COUNTS = {"rule": 1127, "permit": 20000, "total": 21127}
OWNER_LABEL = "org.landmarkersai.chroma-http.owner"
CODE_LABEL = "org.landmarkersai.chroma-http.code-sha256"
STATE_RELATIVE = Path("var/chroma-http/state.json")
COMPOSE_RELATIVE = Path("docker-compose.chroma-http.yml")


class StackError(RuntimeError):
    """An actionable failure that preserves unrelated services and existing artifacts."""


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))  # Read only explicitly selected metadata.


def write_json(path, value):
    path = Path(path)  # Normalize the caller's destination.
    path.parent.mkdir(parents=True, exist_ok=True)  # Create only the requested parent.
    temporary = path.with_name(path.name + ".tmp")  # Do not expose a partially written state file.
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)  # Atomically select the completed JSON record.


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()  # Source files are small enough to hash in memory.


def object_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()  # Use UTC in machine-readable evidence.


def stamp(prefix):
    return f"{prefix}-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"


def run(command, *, cwd=None, env=None, timeout=300, log=None, check=True):
    """Run one operation; retain output locally and raise on an actual failure."""
    try:
        result = subprocess.run(command, cwd=cwd, env=env, text=True, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as error:
        output = error.stdout or ""  # Preserve a timed-out command's useful diagnostic output.
        if isinstance(output, bytes):
            output = output.decode("utf-8", errors="replace")
        if log:
            Path(log).parent.mkdir(parents=True, exist_ok=True)
            Path(log).write_text(output, encoding="utf-8")
        raise StackError(f"Command exceeded {timeout}s. Diagnostic log: {log or 'not saved'}") from error
    if log:
        Path(log).parent.mkdir(parents=True, exist_ok=True)
        Path(log).write_text(result.stdout + result.stderr, encoding="utf-8")
    if check and result.returncode:
        print((result.stdout + result.stderr)[-12000:], file=sys.stderr)  # Keep errors actionable without flooding the terminal.
        raise StackError(f"Command failed with exit {result.returncode}. Log: {log or 'terminal output'}")
    return result


def source_hashes(repo):
    """Hash every Python runtime input, the lockfiles, and the actual Dockerfile."""
    repo = Path(repo)
    paths = list((repo / "services/rag_service/src").rglob("*.py"))
    paths += list((repo / "services/rag_service/tests").rglob("*.py"))  # Bind focused test evidence to the tests packaged in the image as well.
    paths += list((repo / "data").rglob("*.py"))  # The image also copies the team's data package.
    paths += [repo / "services/rag_service" / name for name in ("Dockerfile", "pyproject.toml", "uv.lock")]
    return {str(path.relative_to(repo)): sha256(path) for path in sorted(paths)}


def docker_object(kind, name, missing_ok=False):
    result = run(["docker", kind, "inspect", name], timeout=30, check=False)
    if result.returncode:
        diagnosis = result.stdout + result.stderr
        if missing_ok and ("No such" in diagnosis or "not found" in diagnosis.lower()):
            return None  # A genuine absent object differs from a daemon or permission failure.
        raise StackError(diagnosis.strip())
    return json.loads(result.stdout)[0]


def validate_port(value):
    if type(value) is not int or not 1024 <= value <= 65535:
        raise StackError("Choose an unprivileged host port between 1024 and 65535.")
    return value


def validate_retrieval(body):
    index = body.get("index", {})  # Validate the application boundary independently of server startup.
    expected = {"connection_mode": "http", "collection": "nyc_landmarks", "count": COUNTS["total"],
                "data_version": DATA_VERSION, "index_build_id": BUILD_ID}
    if any(index.get(key) != value for key, value in expected.items()):
        raise StackError("RAG HTTP response does not identify the expected HTTP-mode collection and artifact.")
    for kind, field in (("rule", "retrieved_rules"), ("permit", "retrieved_permits")):
        matches = body.get("matches", {}).get(kind, [])
        if not isinstance(body.get(field), str) or not body[field].strip() or not matches:
            raise StackError(f"RAG response has no actual {kind} retrieval results.")
        if any((item.get("metadata") or {}).get("type") != kind for item in matches):
            raise StackError(f"RAG {kind} result has inconsistent type metadata.")
    return body


def initialize(repo, args):
    repo = repo.resolve()  # Make every stored mount path independent of future shell directories.
    if not (repo / COMPOSE_RELATIVE).is_file():
        raise StackError("Install this bundle into the existing v3 integration checkout first.")
    path = repo / STATE_RELATIVE
    if path.exists():
        existing = read_json(path)
        if existing.get("repo") != str(repo):
            raise StackError("This state belongs to another checkout; do not copy runtime state between repos.")
        if (existing["chroma_host_port"], existing["rag_host_port"]) != (args.chroma_port, args.rag_port):
            raise StackError("Existing session uses different ports. Reuse its ports or use a separate checkout.")
        print("CHROMA_HTTP_SESSION_EXISTS")
        return
    chroma_port, rag_port = validate_port(args.chroma_port), validate_port(args.rag_port)
    if chroma_port == rag_port:
        raise StackError("Chroma and RAG need distinct host ports.")
    owner = "liam-chroma-http-" + uuid.uuid4().hex[:8]
    work = repo / "var/chroma-http/work"
    previous_path = repo / "var/rag-handoff/session.json"
    previous = read_json(previous_path) if previous_path.is_file() else {}
    cache = Path(args.cache_dir or previous.get("cache_dir") or Path.home() / ".cache/chroma").expanduser().resolve()
    adc = Path(args.adc_file or os.getenv("RAG_ADC_FILE", str(Path.home() / ".config/gcloud/application_default_credentials.json"))).expanduser().resolve()
    for directory in (work, cache):
        directory.mkdir(parents=True, exist_ok=True)
    for path_value in (work, cache, adc, repo):
        if any(character in str(path_value) for character in (",", "\n", "\r")):
            raise StackError("Docker bind-mount paths in this helper cannot contain commas or line breaks.")
    state = {"format_version": 1, "repo": str(repo), "owner": owner, "project": PROJECT,
             "image_tag": "landmarkers-chroma-http:" + owner.rsplit("-", 1)[-1],
             "work_dir": str(work), "cache_dir": str(cache), "adc_file": str(adc),
             "chroma_host_port": chroma_port, "rag_host_port": rag_port,
             "generation_location": os.getenv("GCP_LOCATION", "global"),
             "generation_model": os.getenv("GENERATIVE_MODEL", "gemini-3.1-flash-lite"),
             "manifest": {"uri": MANIFEST_URI, "generation": MANIFEST_GENERATION}, "created_utc": now()}
    write_json(path, state)
    print(json.dumps({"status": "CHROMA_HTTP_CONFIGURED", "owner": owner,
                      "chroma_url": f"http://127.0.0.1:{chroma_port}",
                      "retrieval_url": f"http://127.0.0.1:{rag_port}/retrieve"}, indent=2))


class Stack:
    def __init__(self, repo):
        self.repo = Path(repo).resolve()
        self.state_path = self.repo / STATE_RELATIVE
        if not self.state_path.is_file():
            raise StackError("Run init first.")
        self.state = read_json(self.state_path)
        if self.state.get("repo") != str(self.repo):
            raise StackError("Runtime state belongs to another checkout.")
        self.work = Path(self.state["work_dir"])

    def save(self):
        write_json(self.state_path, self.state)  # Persist only observed outcomes and non-secret settings.

    def attempt(self, label):
        path = self.work / "checks" / stamp(label)
        path.mkdir(parents=True)
        return path

    def require_image(self):
        hashes = source_hashes(self.repo)
        if self.state.get("code_sha256") != object_hash(hashes) or not self.state.get("image_id"):
            raise StackError("Runtime source changed or has no matching image. Run build before testing it.")
        image = docker_object("image", self.state["image_id"])
        labels = image.get("Config", {}).get("Labels") or {}
        if labels.get(OWNER_LABEL) != self.state["owner"] or labels.get(CODE_LABEL) != self.state["code_sha256"]:
            raise StackError("Recorded image ownership or source label does not match this checkout.")
        if image.get("Architecture") != "amd64":
            raise StackError("The handoff image must be linux/amd64 for the planned Cloud Run path.")
        return image["Id"]

    def environment(self):
        values = {"CHROMA_HTTP_IMAGE": self.state.get("image_id", "image-not-built"),
                  "CHROMA_HTTP_OWNER": self.state["owner"], "CHROMA_HTTP_UID": str(os.getuid()),
                  "CHROMA_HTTP_GID": str(os.getgid()), "CHROMA_HTTP_WORK": self.state["work_dir"],
                  "CHROMA_HTTP_CACHE": self.state["cache_dir"], "CHROMA_HTTP_ADC": self.state["adc_file"],
                  "CHROMA_HTTP_PORT": str(self.state["chroma_host_port"]),
                  "CHROMA_HTTP_RAG_PORT": str(self.state["rag_host_port"]),
                  "CHROMA_HTTP_PROJECT": self.state["project"],
                  "CHROMA_HTTP_GENERATION_LOCATION": self.state["generation_location"],
                  "CHROMA_HTTP_GENERATION_MODEL": self.state["generation_model"]}
        return {**os.environ, **values}  # Pass settings directly; do not source or print credentials.

    def compose(self, *arguments, log=None, timeout=300, check=True):
        return run(["docker", "compose", "--project-name", self.state["owner"], "--file",
                    str(self.repo / COMPOSE_RELATIVE), *arguments], cwd=self.repo,
                   env=self.environment(), timeout=timeout, log=log, check=check)

    def container(self, service, required=True):
        result = self.compose("ps", "--all", "--quiet", service, timeout=30)
        identities = result.stdout.split()
        if not identities:
            if required:
                raise StackError(f"The {service} service has not been created. Run start.")
            return None
        if len(identities) != 1:
            raise StackError(f"Expected exactly one {service} container for this demo stack.")
        container = docker_object("container", identities[0])
        labels = container.get("Config", {}).get("Labels") or {}
        if labels.get(OWNER_LABEL) != self.state["owner"] or labels.get("com.docker.compose.project") != self.state["owner"]:
            raise StackError("Container ownership differs from the selected stack.")
        return container

    def selection(self):
        return object_hash({"image": self.state.get("image_id"), "source": self.state.get("code_sha256"),
                            "manifest": self.state["manifest"], "compose": sha256(self.repo / COMPOSE_RELATIVE),
                            "ports": [self.state["chroma_host_port"], self.state["rag_host_port"]],
                            "project": self.state["project"], "generation_model": self.state["generation_model"],
                            "generation_location": self.state["generation_location"]})

    def running_identity(self):
        self.require_image()
        result = {}
        for name in ("chroma", "rag_http"):
            container = self.container(name)
            if not container.get("State", {}).get("Running") or container.get("Image") != self.state["image_id"]:
                raise StackError(f"{name} is stopped or uses a different image; inspect logs and run start.")
            result[name] = {"id": container["Id"], "started_at": container["State"]["StartedAt"]}
        return result

    def build(self):
        run(["docker", "info", "--format", "{{.ServerVersion}}"], timeout=30)
        hashes = source_hashes(self.repo)
        code = object_hash(hashes)
        directory = self.attempt("build")
        print(f"Building the locked image. Log: {directory / 'build.log'}", flush=True)
        run(["docker", "build", "--platform", "linux/amd64", "--label", f"{OWNER_LABEL}={self.state['owner']}",
             "--label", f"{CODE_LABEL}={code}", "-t", self.state["image_tag"], "-f",
             str(self.repo / "services/rag_service/Dockerfile"), str(self.repo)], timeout=2400,
            log=directory / "build.log")
        if source_hashes(self.repo) != hashes:
            raise StackError("Source changed during the image build; build again with stable files.")
        image = docker_object("image", self.state["image_tag"])
        self.state.update(image_id=image["Id"], code_sha256=code, code_hashes=hashes)
        self.save()
        self.require_image()
        write_json(directory / "build.json", {"status": "CHROMA_HTTP_IMAGE_BUILT", "image_id": image["Id"],
                                             "code_sha256": code, "code_hashes": hashes})
        print(json.dumps({"status": "CHROMA_HTTP_IMAGE_BUILT", "image_id": image["Id"]}, indent=2))

    def docker_options(self, credentials=False, network=False):
        options = ["--user", f"{os.getuid()}:{os.getgid()}", "--env", "HOME=/tmp/rag-home",
                   "--env", "UV_CACHE_DIR=/tmp/uv-cache", "--env", "PYTHONUNBUFFERED=1",
                   "--env", "ANONYMIZED_TELEMETRY=False", "--env", f"RAG_GCP_PROJECT={self.state['project']}"]
        for source, target in ((self.state["work_dir"], "/work"),
                               (self.state["cache_dir"], "/tmp/rag-home/.cache/chroma")):
            options += ["--mount", f"type=bind,source={source},target={target}"]
        if credentials:
            if not Path(self.state["adc_file"]).is_file():
                raise StackError("Configured user ADC file is missing. Authenticate the account granted bucket access.")
            options += ["--mount", f"type=bind,source={self.state['adc_file']},target=/credentials/adc.json,readonly",
                        "--env", "GOOGLE_APPLICATION_CREDENTIALS=/credentials/adc.json"]
        if network:
            options += ["--network", self.state["owner"] + "_default"]
        return options

    def prepare(self):
        image = self.require_image()
        existing = self.container("chroma", required=False)
        if existing and existing.get("State", {}).get("Running"):
            raise StackError("Chroma is running. Use check; preparation must not touch a live server directory.")
        directory = self.attempt("restore")
        command = ["docker", "run", "--rm", *self.docker_options(credentials=True), image,
                   "uv", "run", "--no-sync", "python", "-m", "src.chroma_server", "--prepare-only",
                   "--restore-dir", "/work/server", "--manifest-uri", MANIFEST_URI,
                   "--manifest-generation", str(MANIFEST_GENERATION), "--project", self.state["project"]]
        print(f"Restoring the pinned snapshot for the server. Log: {directory / 'restore.log'}", flush=True)
        result = run(command, timeout=900, log=directory / "restore.log")
        receipt = read_json(self.work / "server/restore-receipt.json")
        if receipt.get("manifest") != self.state["manifest"] or receipt.get("snapshot", {}).get("sha256") != SNAPSHOT_SHA256:
            raise StackError("Server restore receipt differs from the selected new-bucket artifact.")
        self.state["prepared_receipt"] = str(self.work / "server/restore-receipt.json")
        self.save()
        print(result.stdout[-3000:])
        print("CHROMA_HTTP_ARTIFACT_PREPARED")

    def unit(self):
        image = self.require_image()  # Test the exact source already packaged in the selected image.
        directory = self.attempt("unit")
        command = ["docker", "run", "--rm", *self.docker_options(), image,
                   "uv", "run", "--no-sync", "--with", "pytest==8.3.5", "python", "-m", "pytest", "-q",
                   "tests/test_chroma_http_server.py", "tests/test_chroma_http_serving.py",
                   "tests/test_rag_restore_increment.py", "tests/test_rag_serving_increment.py"]
        result = run(command, timeout=600, log=directory / "unit.log")
        print(result.stdout)  # These focused tests use controlled boundaries and make no Gemini request.
        write_json(directory / "unit.json", {"status": "CHROMA_HTTP_UNIT_TESTS_PASSED",
                                            "image_id": image, "code_sha256": self.state["code_sha256"]})
        self.state["unit_check"] = str(directory / "unit.json")
        self.save()

    def wait_ready(self):
        deadline = time.monotonic() + 180
        last = "Startup has not yet completed."
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.state['rag_host_port']}/health", timeout=5) as response:
                    body = json.load(response)
                if body.get("connection_mode") == "http" and body.get("count") == COUNTS["total"]:
                    return body
                last = "RAG readiness did not report the expected HTTP-mode collection."
            except (OSError, ValueError) as error:
                last = str(error)
            time.sleep(2)
        raise StackError(f"Readiness timed out: {last}. Run logs; do not rebuild the embeddings.")

    def start(self):
        self.require_image()
        if not (self.work / "server/restore-receipt.json").is_file():
            raise StackError("Run prepare before starting the local server.")
        if not Path(self.state["adc_file"]).is_file():
            raise StackError("The selected RAG application's ADC mount is missing.")
        network = docker_object("network", self.state["owner"] + "_default", missing_ok=True)
        if network and (network.get("Labels") or {}).get("com.docker.compose.project") != self.state["owner"]:
            raise StackError("The requested network already belongs to another stack.")
        for service, port in (("chroma", self.state["chroma_host_port"]), ("rag_http", self.state["rag_host_port"])):
            container = self.container(service, required=False)
            if not container or not container.get("State", {}).get("Running"):
                with socket.socket() as probe:
                    try:
                        probe.bind(("127.0.0.1", port))
                    except OSError as error:
                        raise StackError(f"Host port {port} is already occupied. Keep unrelated services intact.") from error
        self.compose("config", "--quiet")
        directory = self.attempt("start")
        self.compose("up", "--detach", "chroma", "rag_http", log=directory / "start.log", timeout=300)
        self.wait_ready()
        self.state["started_selection"] = self.selection()
        self.state["last_started_utc"] = now()
        self.save()
        print("CHROMA_HTTP_STACK_READY: run check to verify HTTP queries and contents.")

    def check(self, generate=False, restart=False):
        identities = self.running_identity()
        if self.state.get("started_selection") != self.selection():
            raise StackError("Compose or image selection changed. Run start before checking this configuration.")
        directory = self.attempt("after-restart" if restart else "http")
        relative = directory.relative_to(self.work)
        image = self.require_image()
        print(f"Checking real HTTP retrieval. Evidence: {directory}", flush=True)
        command = ["docker", "run", "--rm", *self.docker_options(network=True), image,
                   "uv", "run", "--no-sync", "python", "-m", "src.chroma_http_check", "--host", "chroma",
                   "--port", "8000", "--output", f"/work/{relative}/chroma-http.json"]
        run(command, timeout=600, log=directory / "chroma-check.log")
        chroma = read_json(directory / "chroma-http.json")
        if chroma.get("status") != "CHROMA_HTTP_VERIFIED" or chroma.get("counts") != COUNTS:
            raise StackError("The HTTP checker did not confirm the expected collection counts.")
        payload = json.dumps({"query": "window repairs"}).encode()
        request = urllib.request.Request(f"http://127.0.0.1:{self.state['rag_host_port']}/retrieve",
                                         data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=180) as response:
            retrieval = validate_retrieval(json.load(response))
        if "report" in retrieval or retrieval.get("generation_performed") is not False:
            raise StackError("The retrieval-only route unexpectedly returned a generated report.")
        write_json(directory / "retrieval.json", retrieval)
        record = {"status": "CHROMA_HTTP_AND_RETRIEVAL_PASSED", "checked_utc": now(),
                  "selection": self.selection(), "image_id": image, "code_sha256": self.state["code_sha256"],
                  "containers": identities, "manifest": self.state["manifest"],
                  "snapshot_sha256": SNAPSHOT_SHA256, "chroma_check": chroma,
                  "gemini_check": "NOT_REQUESTED", "actual_caller_check": "PENDING"}
        if generate:
            generation_request = urllib.request.Request(f"http://127.0.0.1:{self.state['rag_host_port']}/query",
                                                        data=payload, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(generation_request, timeout=240) as response:
                generated = validate_retrieval(json.load(response))
            if not isinstance(generated.get("report"), str) or not generated["report"].strip():
                raise StackError("The combined route did not return an actual generated report.")
            write_json(directory / "generation.json", generated)
            record["gemini_check"] = "PASSED"
        if identities != self.running_identity():
            raise StackError("A service restarted during the check. Rerun against stable containers.")
        write_json(directory / "check.json", record)
        self.state["last_check"] = str(directory / "check.json")
        if generate:
            self.state["last_generation_check"] = str(directory / "check.json")  # Retain generation evidence when a later retrieval-only restart check runs.
        self.save()
        print(json.dumps({"status": record["status"], "gemini_check": record["gemini_check"],
                          "evidence": str(directory)}, indent=2))
        return record

    def restart_check(self):
        before = self.running_identity()["chroma"]
        self.compose("restart", "chroma", timeout=90)
        self.wait_ready()
        after = self.running_identity()["chroma"]
        if before["started_at"] == after["started_at"]:
            raise StackError("Docker did not report a new Chroma start time.")
        check = self.check(restart=True)
        record = {"status": "CHROMA_HTTP_RESTART_PASSED", "before": before, "after": after,
                  "selection": self.selection(), "check_file": self.state["last_check"],
                  "checked_utc": check["checked_utc"]}
        path = Path(self.state["last_check"]).with_name("restart.json")
        write_json(path, record)
        self.state["restart_check"] = str(path)
        self.save()
        print("CHROMA_HTTP_RESTART_PASSED")

    def attach(self, name):
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", name):
            raise StackError("Supply the actual existing Docker container name.")
        self.running_identity()
        target = docker_object("container", name)
        if not target.get("State", {}).get("Running"):
            raise StackError("The selected caller is not running; start it through its own workflow.")
        network = self.state["owner"] + "_default"
        if network not in target.get("NetworkSettings", {}).get("Networks", {}):
            run(["docker", "network", "connect", network, name], timeout=30)
        print(json.dumps({"status": "CALLER_NETWORK_ATTACHED", "container": name, "network": network,
                          "chroma": "http://chroma:8000", "retrieval": "http://rag_http:8001/retrieve",
                          "next": "Run peer. Network attachment alone is not application integration."}, indent=2))

    def peer(self, name, python_executable="python", direct=False):
        server_identities = self.running_identity()
        target = docker_object("container", name)
        if not target.get("State", {}).get("Running"):
            raise StackError("The selected caller is not running.")
        if self.state["owner"] + "_default" not in target.get("NetworkSettings", {}).get("Networks", {}):
            raise StackError("Attach this explicitly selected caller to the HTTP stack network first.")
        if not re.fullmatch(r"[a-zA-Z0-9_./-]+", python_executable):
            raise StackError("Supply a plain Python executable path inside the caller.")
        script = (self.repo / "scripts/check_chroma_peer.py").read_text(encoding="utf-8")
        directory = self.attempt("peer")
        command = ["docker", "exec", "-i", "--env", "NICK_CHROMA_URL=http://chroma:8000",
                   "--env", "NICK_RETRIEVAL_URL=http://rag_http:8001/retrieve"]  # Bind this probe to this stack without changing the caller's persistent configuration.
        if direct:
            command += ["--env", "CHROMA_CALLER_DIRECT=1"]  # Request an actual SDK query in the caller's own environment.
        process = subprocess.run([*command, name, python_executable, "-"], input=script,
                                 text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=240)
        (directory / "peer.log").write_text(process.stdout + process.stderr, encoding="utf-8")
        if process.returncode:
            raise StackError(f"Caller probe failed. See {directory / 'peer.log'}; it must run in Nick's actual container.")
        result = json.loads(process.stdout)
        if result.get("status") != "CHROMA_CALLER_BOUNDARY_PASSED":
            raise StackError("Caller did not report a successful boundary check.")
        if result.get("chroma_url") != "http://chroma:8000" or result.get("retrieval_url") != "http://rag_http:8001/retrieve":
            raise StackError("Caller probe reached another configured destination.")
        current_target = docker_object("container", name)
        if current_target.get("Id") != target["Id"] or current_target.get("State", {}).get("StartedAt") != target["State"]["StartedAt"] or server_identities != self.running_identity():
            raise StackError("Caller or server changed during the probe; repeat it against the current running services.")
        result.update(container_name=name, container_id=target["Id"], caller_started_at=target["State"]["StartedAt"],
                      servers=server_identities, selection=self.selection(), checked_utc=now(),
                      scope="Named caller can reach Chroma and retrieval API; full orchestrator /analyze remains separate.")
        write_json(directory / "peer.json", result)
        self.state["peer_check"] = str(directory / "peer.json")
        self.save()
        print(json.dumps(result, indent=2))

    def collect(self):
        identities = self.running_identity()
        check_path = Path(self.state.get("last_check", "/missing"))
        restart_path = Path(self.state.get("restart_check", "/missing"))
        if not check_path.is_file() or not restart_path.is_file():
            raise StackError("Run check and restart-check before collecting a completed local server handoff.")
        check, restart = read_json(check_path), read_json(restart_path)
        if check.get("selection") != self.selection() or restart.get("selection") != self.selection():
            raise StackError("Saved checks refer to another image/configuration; repeat the checks.")
        if check.get("containers") != identities or restart.get("after") != identities["chroma"]:
            raise StackError("The running services changed after verification; repeat check and restart-check.")
        directory = self.repo / "docs/evidence/milestone3/chroma-http" / stamp("server")
        directory.mkdir(parents=True)
        selected = [(check_path, "http-check.json"), (restart_path, "restart.json"),
                    (check_path.parent / "retrieval.json", "retrieval.json"),
                    (self.work / "server/restore-receipt.json", "restore-receipt.json")]
        peer_status = "PENDING"
        generation_status = "NOT_REQUESTED"
        unit_status = "NOT_RECORDED"
        unit_path = Path(self.state.get("unit_check", "/missing"))
        if unit_path.is_file():
            unit = read_json(unit_path)  # Associate the focused tests with the actual image and source used by the runtime checks.
            if unit.get("status") == "CHROMA_HTTP_UNIT_TESTS_PASSED" and unit.get("image_id") == self.state["image_id"] and unit.get("code_sha256") == self.state["code_sha256"]:
                selected.append((unit_path, "unit-tests.json"))
                unit_status = "PASSED"
        generation_path = Path(self.state.get("last_generation_check", "/missing"))
        if generation_path.is_file():
            generation = read_json(generation_path)
            if generation.get("selection") == self.selection() and generation.get("gemini_check") == "PASSED":
                selected.append((generation_path, "generation-check.json"))
                selected.append((generation_path.parent / "generation.json", "generation.json"))
                generation_status = "PASSED"
        peer_path = Path(self.state.get("peer_check", "/missing"))
        if peer_path.is_file():
            peer = read_json(peer_path)
            caller = docker_object("container", peer.get("container_id", "missing"), missing_ok=True)
            current_caller = caller and caller.get("State", {}).get("Running") and caller["State"]["StartedAt"] == peer.get("caller_started_at")
            if peer.get("selection") == self.selection() and peer.get("servers") == identities and current_caller:
                selected.append((peer_path, "peer.json"))
                peer_status = "DIRECT_SDK_PASSED" if peer.get("direct_chroma_query") == "PASSED" else "BOUNDARY_PASSED"
        v3_status, v3_peer_status = "PENDING", "PENDING"
        v3_path = Path(self.state.get("v3_check", "/missing"))
        if v3_path.is_file():
            v3 = read_json(v3_path)
            common = docker_object("container", self.state.get("v3_container_id", "missing"), missing_ok=True)
            expected_v3 = object_hash({"stack": self.selection(), "base_compose": sha256(self.repo / "docker-compose.yml"),
                                       "port": self.state.get("v3_port", 18002)})
            common_identity = {"id": common["Id"], "started_at": common["State"]["StartedAt"]} if common else None
            valid_v3 = common and common.get("State", {}).get("Running") and common.get("Image") == self.state["image_id"]
            valid_v3 = valid_v3 and v3.get("selection") == expected_v3 and v3.get("containers") == {"chroma": identities["chroma"], "rag_service": common_identity}
            if valid_v3:
                selected.append((v3_path, "v3.json"))
                v3_status = "PASSED"
                v3_peer_path = Path(self.state.get("v3_peer", "/missing"))
                if v3_peer_path.is_file():
                    common_peer = read_json(v3_peer_path)
                    peer_container = docker_object("container", common_peer.get("caller_container_id", "missing"), missing_ok=True)
                    valid_peer = peer_container and peer_container.get("State", {}).get("Running") and peer_container["State"]["StartedAt"] == common_peer.get("caller_started_at")
                    if valid_peer and common_peer.get("selection") == expected_v3 and common_peer.get("containers") == v3["containers"]:
                        selected.append((v3_peer_path, "v3-peer.json"))
                        v3_peer_status = "BOUNDARY_PASSED"
            else:
                v3_status = "STALE_NEEDS_RECHECK"  # Preserve an earlier pass without presenting it as current integration evidence.
        for source, destination in selected:
            value = read_json(source)
            if destination == "restore-receipt.json":
                value.pop("index_dir", None)  # Keep host/container paths out of the shared artifact identity.
                value.pop("chroma_dir", None)
            write_json(directory / destination, value)
        commit = run(["git", "-C", str(self.repo), "rev-parse", "HEAD"]).stdout.strip()
        handoff = {"status": "LOCAL_CHROMA_HTTP_VERIFIED", "created_utc": now(),
                   "checkout_commit_at_collection": commit, "code_sha256": self.state["code_sha256"],
                   "code_hashes": self.state["code_hashes"], "image_id": self.state["image_id"],
                   "manifest": self.state["manifest"], "snapshot_sha256": SNAPSHOT_SHA256,
                   "collection": "nyc_landmarks", "counts": COUNTS,
                   "embedding": {"model": "all-MiniLM-L6-v2", "dimension": 384},
                   "chroma_host_url": f"http://127.0.0.1:{self.state['chroma_host_port']}",
                   "same_network_chroma": "http://chroma:8000", "same_network_retrieval": "http://rag_http:8001/retrieve",
                   "peer_check": peer_status, "v3_integration": v3_status, "v3_caller_check": v3_peer_status,
                   "unit_tests": unit_status, "gemini_check": generation_status, "full_analyze_check": "NOT_ASSERTED",
                   "cloud_deployment": "SEE_SEPARATE_CLOUD_EVIDENCE"}
        write_json(directory / "handoff.json", handoff)
        (directory / "README.md").write_text(
            "# Separate Chroma HTTP handoff\n\n"
            "Local Chroma HTTP query, retrieval-only API, and restart checks passed.\n\n"
            f"Focused tests for the selected image: **{unit_status}**.\n\n"
            f"Standalone caller boundary: **{peer_status}**. Common v3 integration: **{v3_status}**.\n\n"
            f"Common v3 caller boundary: **{v3_peer_status}**. Complete `/analyze`: **not asserted**.\n\n"
            "This proves serving/persistence boundaries, not retrieval relevance or model accuracy. "
            "Code hashes identify the tested source; report the eventual Git commit separately. "
            "Loopback URLs are only for the Docker host that ran these checks.\n", encoding="utf-8")
        print(f"CHROMA_HTTP_HANDOFF_READY: {directory}")

    def status(self):
        fields = {key: self.state.get(key) for key in ("owner", "project", "image_id", "code_sha256", "manifest",
                                                     "chroma_host_port", "rag_host_port", "last_check", "restart_check", "peer_check")}
        print(json.dumps(fields, indent=2))  # Never print ADC contents, environment dumps, or tokens.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    actions = parser.add_subparsers(dest="action", required=True)
    init = actions.add_parser("init")
    init.add_argument("--chroma-port", type=int, default=18000)
    init.add_argument("--rag-port", type=int, default=18003)
    init.add_argument("--adc-file")
    init.add_argument("--cache-dir")
    for name in ("build", "unit", "prepare", "start", "restart-check", "collect", "status", "logs", "stop"):
        actions.add_parser(name)
    check = actions.add_parser("check")
    check.add_argument("--generate", action="store_true", help="Make one additional real Gemini request through /query")
    attach = actions.add_parser("attach")
    attach.add_argument("--container", required=True)
    peer = actions.add_parser("peer")
    peer.add_argument("--container", required=True)
    peer.add_argument("--python", default="python")
    peer.add_argument("--direct", action="store_true", help="Also query Chroma using chromadb==1.5.9 installed in the actual caller")
    args = parser.parse_args()
    try:
        if args.action == "init":
            initialize(args.repo, args)
            return
        stack = Stack(args.repo)
        if args.action == "check":
            stack.check(args.generate)
        elif args.action == "restart-check":
            stack.restart_check()
        elif args.action == "attach":
            stack.attach(args.container)
        elif args.action == "peer":
            stack.peer(args.container, args.python, args.direct)
        elif args.action == "logs":
            result = stack.compose("logs", "--no-color", "--tail", "120", "chroma", "rag_http")
            print(result.stdout)
        elif args.action == "stop":
            stack.compose("stop", "chroma", "rag_http")  # Retain the index and every unrelated container.
            print("CHROMA_HTTP_STACK_STOPPED")
        else:
            getattr(stack, args.action)()
    except (StackError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        raise SystemExit(f"STOP: {error}") from error


if __name__ == "__main__":
    main()
