"""Render the five MS5 Deployments and Services as one kubectl-compatible JSON list."""

import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

NAMESPACE = "landmarkers-ms5"
INDEX_PREFIX = "gs://landmarkersai/rag-indexes/data-2026-10-26_v3/rag-20261101-174719-62c46847"
DEFAULTS = {
    "GCS_MODEL_BUCKET": "landmarkersai",
    "GCS_DATASET_PREFIX": "datasets/prepared/",
    "RAG_MANIFEST_URI": INDEX_PREFIX + "/manifest.json",
    "RAG_MANIFEST_GENERATION": "1794127841762576",
    "GCP_LOCATION": "global",
    "GENERATIVE_MODEL": "gemini-3.1-flash-lite",
    "DESK_LOCATION": "global",
    "DESK_ANALYST_MODEL": "gemini-3.1-flash-lite",
    "DESK_REVIEWER_MODEL": "gemini-3.5-flash",
    "DESK_CRITIC_MODEL": "gemini-3.5-flash",
    "DESK_CHAIR_MODEL": "gemini-3.5-flash",
    "DESK_CHAIR_THINKING_LEVEL": "HIGH",
}


def building_source(settings):
    path = Path(settings.get("MODEL_SOURCE_FILE") or "var/ms5/model-source.json")
    if not path.exists() and not settings.get("MODEL_SOURCE_FILE"):
        return {}
    entry = json.loads(path.read_text())["lpc_buildings.csv"]
    uri = urlsplit(entry["uri"])
    prefix, _, filename = uri.path.lstrip("/").rpartition("/")
    generation = str(entry["generation"])
    if uri.scheme != "gs" or not uri.netloc or filename != "lpc_buildings.csv" or uri.query or uri.fragment:
        raise ValueError("Model source manifest must identify the prepared GCS lpc_buildings.csv object")
    if not generation.isdigit() or int(generation) < 1:
        raise ValueError("Model source manifest must pin the prepared building object's positive generation")
    return {
        "GCS_MODEL_BUCKET": uri.netloc,
        "GCS_DATASET_PREFIX": prefix + "/" if prefix else "",
        "PREPARED_BUILDINGS_GENERATION": generation,
    }


def render(settings):
    config = DEFAULTS.copy()
    overrides = json.loads(settings.get("LIVE_CONFIG_JSON") or "{}")
    if not isinstance(overrides, dict) or overrides.keys() - DEFAULTS.keys():
        raise ValueError("LIVE_CONFIG_JSON must be an object with keys listed in render.py DEFAULTS")
    if any(not isinstance(v, str) or (not v.strip() and k != "DESK_CHAIR_THINKING_LEVEL") for k, v in overrides.items()):
        raise ValueError("Live configuration values must be strings")
    if ("RAG_MANIFEST_URI" in overrides) != ("RAG_MANIFEST_GENERATION" in overrides):
        raise ValueError("Override the manifest URI and generation together")
    config.update(overrides)
    if not config["RAG_MANIFEST_GENERATION"].isdigit() or int(config["RAG_MANIFEST_GENERATION"]) < 1:
        raise ValueError("RAG_MANIFEST_GENERATION must be a positive object generation")
    if not config["GCS_DATASET_PREFIX"].endswith("/"):
        raise ValueError("GCS_DATASET_PREFIX must end with /")
    project, prefix, tag, model = (settings[key] for key in ("GCP_PROJECT", "IMAGE_PREFIX", "IMAGE_TAG", "MODEL_URI"))
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}", tag) or tag == "latest":
        raise ValueError("Use a unique release image tag")
    if not re.fullmatch(r"gs://[^/\s]+/[^\s]+", model):
        raise ValueError("MODEL_URI must name the approved model's GCS object prefix")
    if not project or not re.fullmatch(r"[a-z0-9.-]+-docker\.pkg\.dev/[a-z0-9.-]+/[a-z0-9._-]+", prefix):
        raise ValueError("Set GCP_PROJECT and a regional Artifact Registry IMAGE_PREFIX")

    common = {"GOOGLE_CLOUD_PROJECT": project, "HOME": "/tmp"}
    desk = {k: v for k, v in config.items() if k.startswith("DESK_")}
    desk.update(DESK_MODE="live", DESK_ANALYZE_URL="http://orchestrator:8080/analyze")
    orchestrator = {
        "PORT": "8080",
        "PROPERTY_RESOLVER_URL": "http://property-resolver:8000/resolve",
        "RAG_SERVICE_URL": "http://rag-service:8001/query",
        "CLASSIFIER_URL": "http://classifier:8080/predict",
        "GCS_MODEL_BUCKET": config["GCS_MODEL_BUCKET"],
        "GCS_DATASET_PREFIX": config["GCS_DATASET_PREFIX"],
        **building_source(settings),
    }
    rag = {k: config[k] for k in ("RAG_MANIFEST_URI", "RAG_MANIFEST_GENERATION", "GCP_LOCATION", "GENERATIVE_MODEL")}
    rag.update(GCP_PROJECT=project, PORT="8001", CHROMA_REQUIRE_HTTP="0")
    services = [
        ("research-desk", 18100, "/api/config", desk, "250m", "512Mi", "1Gi"),
        ("orchestrator", 8080, "/health", orchestrator, "1", "3Gi", "1Gi"),
        ("property-resolver", 8000, "/health", {"PORT": "8000"}, "250m", "512Mi", "1Gi"),
        ("rag-service", 8001, "/health", rag, "1", "4Gi", "3Gi"),
        ("classifier", 8080, "/health", {"AIP_STORAGE_URI": model, "MODEL_GATE_REQUIRED": "1"}, "500m", "2Gi", "1Gi"),
    ]
    items = []
    for name, port, path, env, cpu, memory, disk in services:
        labels = {"app": name, "app.kubernetes.io/part-of": "landmarkers"}
        meta = {"name": name, "namespace": NAMESPACE, "labels": labels}
        selector = {"app": name}
        resources = {"cpu": cpu, "memory": memory, "ephemeral-storage": disk}
        probe = {"httpGet": {"path": path, "port": "http"}, "timeoutSeconds": 5, "periodSeconds": 10}
        container = {
            "name": name,
            "image": f"{prefix}/{name}:{tag}",
            "ports": [{"name": "http", "containerPort": port}],
            "env": [{"name": k, "value": v} for k, v in {**common, **env}.items()],
            "startupProbe": {**probe, "failureThreshold": 90},
            "readinessProbe": {**probe, "failureThreshold": 8 if name == "rag-service" else 3},
            "resources": {"requests": resources, "limits": resources},
            "securityContext": {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}},
        }
        if name == "rag-service":
            # Warm the exact default query encoder before accepting timed showcase requests.
            container["command"] = ["/bin/sh", "-ec"]
            container["args"] = [
                "python -c 'from chromadb.api.types import DefaultEmbeddingFunction; "
                'DefaultEmbeddingFunction()(["window repair"])\'\n'
                "exec /bin/sh /app/rag_service/start-cloud-run.sh"
            ]
        if name == "classifier":
            # All classifier dependencies are already present in the image's locked virtualenv.
            container["command"] = ["/app/modeling/.venv/bin/python", "model-deploy/model_server.py"]
        pod = {"containers": [container], "serviceAccountName": "ms5-runtime"}
        if name == "property-resolver":
            pod.update(serviceAccountName="default", automountServiceAccountToken=False)
        spec = {
            "replicas": 1,
            "revisionHistoryLimit": 5,
            "progressDeadlineSeconds": 1500,
            "strategy": {"type": "RollingUpdate", "rollingUpdate": {"maxUnavailable": 0, "maxSurge": 1}},
            "selector": {"matchLabels": selector},
            "template": {"metadata": {"labels": labels}, "spec": pod},
        }
        if name == "research-desk":
            # Its session key and analysis cache live in one process.
            spec["strategy"] = {"type": "Recreate"}
        items.append({"apiVersion": "apps/v1", "kind": "Deployment", "metadata": meta, "spec": spec})
        public = name == "research-desk"
        items.append({
            "apiVersion": "v1",
            "kind": "Service",
            "metadata": meta,
            "spec": {
                "type": "LoadBalancer" if public else "ClusterIP",
                "selector": selector,
                "ports": [{"name": "http", "port": 80 if public else port, "targetPort": "http"}],
            },
        })
    return {"apiVersion": "v1", "kind": "List", "items": items}


if __name__ == "__main__":
    try:
        json.dump(render(os.environ), sys.stdout, indent=2)
        sys.stdout.write("\n")
    except (KeyError, OSError, TypeError, ValueError) as error:
        sys.exit(f"Cannot render deployment: {error}")
