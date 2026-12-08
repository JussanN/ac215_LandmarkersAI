"""Validate reviewed serving inputs and immutable GKE release bundles."""

import hashlib
import json
from pathlib import Path
import re
import subprocess

import yaml


ROOT = Path(__file__).resolve().parents[2]
LOCK_PATH = ROOT / "deployment/releases/production/release-lock.yaml"
BUNDLE_PATH = ROOT / "var/kubernetes/release-bundle.json"
SERVICES = ("research-desk", "orchestrator", "property-resolver", "rag-service")
SHA256 = re.compile(r"[0-9a-f]{64}\Z")


def _fields(value, expected, label):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise ValueError(f"{label} must contain exactly: {', '.join(expected)}")


def _positive_integer(value, label):
    if not str(value).isdigit() or int(value) <= 0:
        raise ValueError(f"{label} must be a positive integer")


def load_reviewed(lock_path=LOCK_PATH):
    """Read the versioned lock and schema; reject missing, changed, or unknown fields."""
    lock_path = Path(lock_path)
    raw = lock_path.read_bytes()
    expected_lock_sha = (lock_path.parent / "release-lock.sha256").read_text().strip()
    if not SHA256.fullmatch(expected_lock_sha) or hashlib.sha256(raw).hexdigest() != expected_lock_sha:
        raise ValueError("The release lock differs from its reviewed SHA-256")
    lock = yaml.safe_load(raw)
    _fields(lock, ("environment", "project", "region", "target", "vertex", "rag", "application"), "release lock")
    _fields(
        lock["target"],
        ("zone", "cluster", "namespace", "address", "registry", "bucket", "certificate", "certificate_map", "hostname"),
        "production target",
    )
    _fields(
        lock["vertex"],
        (
            "endpoint",
            "deployed_model_id",
            "traffic_percent",
            "registered_model_id",
            "model_version",
            "schema_sha256",
            "schema_file",
        ),
        "Vertex selection",
    )
    _fields(
        lock["rag"],
        (
            "manifest_uri",
            "manifest_generation",
            "snapshot_uri",
            "snapshot_generation",
            "snapshot_sha256",
            "index_build_id",
            "collection",
            "chroma_version",
            "embedding_model",
            "expected_counts",
        ),
        "RAG selection",
    )
    _fields(
        lock["application"],
        (
            "desk_mode",
            "desk_analyst_model",
            "desk_reviewer_model",
            "desk_critic_model",
            "desk_chair_model",
            "desk_chair_thinking_level",
            "rag_generation_model",
        ),
        "application selection",
    )
    if lock["environment"] != "gke" or lock["application"]["desk_mode"] != "live":
        raise ValueError("The production release must select GKE and live Desk mode")
    project, region = lock["project"], lock["region"]
    if not isinstance(project, str) or not isinstance(region, str):
        raise ValueError("Project and region must be strings")
    target = lock["target"]
    for name, value in target.items():
        if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", value):
            raise ValueError(f"Invalid production target {name}")
    if not target["zone"].startswith(region + "-"):
        raise ValueError("Production zone does not belong to the selected region")
    vertex, rag = lock["vertex"], lock["rag"]
    if not re.fullmatch(
        rf"projects/{re.escape(project)}/locations/{re.escape(region)}/endpoints/[0-9]+", str(vertex["endpoint"])
    ):
        raise ValueError("Vertex endpoint does not belong to the selected project and region")
    for name in ("deployed_model_id", "registered_model_id", "model_version"):
        _positive_integer(vertex[name], f"vertex.{name}")
    if vertex["traffic_percent"] != 100:
        raise ValueError("The selected Vertex deployment must receive 100% of traffic")
    schema_name = vertex["schema_file"]
    if (
        not isinstance(schema_name, str)
        or Path(schema_name).name != schema_name
        or schema_name != "classifier-schema.json"
    ):
        raise ValueError("The schema must be the reviewed classifier-schema.json beside the release lock")
    schema_path = lock_path.parent / schema_name
    schema_bytes = schema_path.read_bytes()
    schema_sha = hashlib.sha256(schema_bytes).hexdigest()
    if not isinstance(vertex["schema_sha256"], str) or not SHA256.fullmatch(vertex["schema_sha256"]):
        raise ValueError("Vertex schema SHA-256 is missing or malformed")
    if schema_sha != vertex["schema_sha256"]:
        raise ValueError("The reviewed classifier schema differs from the release lock")
    schema = json.loads(schema_bytes)
    if not isinstance(schema, dict) or not {"model_features", "required_inputs"} <= schema.keys():
        raise ValueError("The reviewed classifier schema is incomplete")
    for name in ("manifest_generation", "snapshot_generation"):
        _positive_integer(rag[name], f"rag.{name}")
    if not isinstance(rag["snapshot_sha256"], str) or not SHA256.fullmatch(rag["snapshot_sha256"]):
        raise ValueError("RAG snapshot SHA-256 is missing or malformed")
    prefix = f"gs://{target['bucket']}/rag-indexes/"
    manifest = rag["manifest_uri"]
    snapshot = rag["snapshot_uri"]
    if (
        not isinstance(manifest, str)
        or not manifest.startswith(prefix)
        or not manifest.endswith(f"/{rag['index_build_id']}/manifest.json")
    ):
        raise ValueError("RAG manifest does not match the selected index build")
    if snapshot != manifest.removesuffix("manifest.json") + "chroma.tar.gz":
        raise ValueError("RAG snapshot does not match the selected manifest")
    counts = rag["expected_counts"]
    _fields(counts, ("rule", "permit", "total"), "RAG expected counts")
    if (
        any(not isinstance(value, int) or value <= 0 for value in counts.values())
        or counts["rule"] + counts["permit"] != counts["total"]
    ):
        raise ValueError("RAG expected counts are inconsistent")
    return lock, raw, schema_path


def git_sha():
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def validate_images(images, project, region, registry):
    _fields(images, SERVICES, "release images")
    for service, ref in images.items():
        pattern = (
            rf"{re.escape(region)}-docker\.pkg\.dev/{re.escape(project)}"
            rf"/{re.escape(registry)}/{re.escape(service)}@sha256:[0-9a-f]{{64}}"
        )
        if not isinstance(ref, str) or not re.fullmatch(pattern, ref):
            raise ValueError(f"Missing or invalid immutable image for {service}")


def load_bundle(bundle_path=BUNDLE_PATH, lock_path=LOCK_PATH):
    """Bind the complete image set to this checkout's reviewed lock and schema."""
    lock, raw, _ = load_reviewed(lock_path)
    bundle = json.loads(Path(bundle_path).read_text())
    _fields(
        bundle,
        ("format_version", "source_sha", "lock_sha256", "schema_sha256", "selection", "images"),
        "release bundle",
    )
    if bundle["format_version"] != 1:
        raise ValueError("Unsupported release bundle format")
    if bundle["source_sha"] != git_sha():
        raise ValueError("Release bundle was built from a different Git SHA")
    if (
        bundle["lock_sha256"] != hashlib.sha256(raw).hexdigest()
        or bundle["schema_sha256"] != lock["vertex"]["schema_sha256"]
    ):
        raise ValueError("Release bundle does not match the reviewed lock and schema")
    if bundle["selection"] != lock:
        raise ValueError("Release bundle serving identifiers differ from the reviewed lock")
    validate_images(bundle["images"], lock["project"], lock["region"], lock["target"]["registry"])
    return bundle
