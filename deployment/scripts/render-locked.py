#!/usr/bin/env python3
"""Fill release placeholders in a Kustomize render from the reviewed lock."""
import argparse
from pathlib import Path
import sys
import yaml
from release_inputs import load_reviewed

PLACEHOLDER = "RELEASE_INJECTED"


def replace(actual, expected, label):
    if actual != PLACEHOLDER:
        raise ValueError(f"{label} must be {PLACEHOLDER} in source manifests")
    return str(expected)


def render(source, output, kind_offline=False, public_only=False):
    lock, _, _ = load_reviewed()
    target, vertex, rag, app = lock["target"], lock["vertex"], lock["rag"], lock["application"]
    config = {
        "GOOGLE_CLOUD_PROJECT": lock["project"],
        "VERTEX_LOCATION": lock["region"],
        "ENDPOINT_NAME": vertex["endpoint"],
        "GCS_MODEL_BUCKET": target["bucket"],
        "LANDMARKERS_CLASSIFIER_SCHEMA_SHA256": vertex["schema_sha256"],
        "RAG_MANIFEST_URI": rag["manifest_uri"],
        "RAG_MANIFEST_GENERATION": rag["manifest_generation"],
        "RAG_EXPECTED_INDEX_BUILD_ID": rag["index_build_id"],
        "RAG_EXPECTED_SNAPSHOT_SHA256": rag["snapshot_sha256"],
    }
    models = {
        "DESK_MODE": app["desk_mode"],
        "DESK_ANALYST_MODEL": app["desk_analyst_model"],
        "DESK_REVIEWER_MODEL": app["desk_reviewer_model"],
        "DESK_CRITIC_MODEL": app["desk_critic_model"],
        "DESK_CHAIR_MODEL": app["desk_chair_model"],
        "DESK_CHAIR_THINKING_LEVEL": app["desk_chair_thinking_level"],
        "GENERATIVE_MODEL": app["rag_generation_model"],
    }
    docs = list(yaml.safe_load_all(Path(source).read_text()))
    seen = set()
    for doc in docs:
        if not doc:
            continue
        kind, name = doc["kind"], doc["metadata"]["name"]
        if kind == "ConfigMap" and name == "runtime-config":
            for key, value in config.items():
                doc["data"][key] = replace(doc["data"].get(key), value, key)
            seen.add("config")
        elif kind == "Deployment":
            for container in doc["spec"]["template"]["spec"]["containers"]:
                for env in container.get("env", []):
                    if env["name"] in models:
                        if kind_offline and env["name"] == "DESK_MODE" and env.get("value") == "demo":
                            continue
                        env["value"] = replace(env.get("value"), models[env["name"]], env["name"])
            seen.add(name)
        elif kind == "Gateway":
            doc["metadata"]["annotations"]["networking.gke.io/certmap"] = replace(
                doc["metadata"]["annotations"]["networking.gke.io/certmap"],
                target["certificate_map"],
                "certificate map",
            )
            doc["spec"]["addresses"][0]["value"] = replace(
                doc["spec"]["addresses"][0]["value"], target["address"], "address"
            )
            doc["spec"]["listeners"][0]["hostname"] = replace(
                doc["spec"]["listeners"][0]["hostname"], target["hostname"], "hostname"
            )
            seen.add("gateway")
        elif kind == "HTTPRoute":
            doc["spec"]["hostnames"][0] = replace(doc["spec"]["hostnames"][0], target["hostname"], "route hostname")
            seen.add("route")
    if public_only:
        kinds = [doc["kind"] for doc in docs if doc]
        if (
            kinds.count("Gateway") != 1
            or kinds.count("HTTPRoute") != 1
            or set(kinds) - {"Gateway", "HTTPRoute", "HealthCheckPolicy", "GCPBackendPolicy"}
        ):
            raise ValueError("Public render requires one Gateway and HTTPRoute with only public policy resources")
        required = {"gateway", "route"}
    else:
        required = {"config", "research-desk", "orchestrator", "property-resolver", "rag-service"}
        if any(doc and doc["kind"] == "Gateway" for doc in docs):
            required |= {"gateway", "route"}
    if not required <= seen:
        raise ValueError(f"Missing resources: {required - seen}")
    Path(output).write_text(yaml.safe_dump_all(docs, sort_keys=False))


if __name__ == "__main__":
    try:
        parser = argparse.ArgumentParser()
        parser.add_argument("source")
        parser.add_argument("output")
        parser.add_argument("--kind-offline", action="store_true")
        parser.add_argument("--public-only", action="store_true")
        args = parser.parse_args()
        render(args.source, args.output, args.kind_offline, args.public_only)
    except (OSError, KeyError, ValueError) as exc:
        sys.exit(f"Release render failed: {exc}")
