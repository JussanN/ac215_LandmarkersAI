#!/usr/bin/env python3
"""Reject unsafe or unpinned GKE manifests before applying them."""
import re
import sys
import yaml
from release_inputs import SERVICES, load_reviewed


def check(path):
    lock, _, _ = load_reviewed()
    target, vertex, rag, app = lock["target"], lock["vertex"], lock["rag"], lock["application"]
    docs = [doc for doc in yaml.safe_load_all(open(path)) if doc]
    by_kind = {}
    for doc in docs:
        by_kind.setdefault(doc["kind"], []).append(doc)
    deployments = {doc["metadata"]["name"]: doc for doc in by_kind["Deployment"]}
    services = {doc["metadata"]["name"]: doc for doc in by_kind["Service"]}
    assert set(deployments) == set(services) == set(SERVICES)
    assert all(doc["spec"]["type"] == "ClusterIP" for doc in services.values())
    assert len(by_kind["Gateway"]) == len(by_kind["HTTPRoute"]) == 1
    gateway, route = by_kind["Gateway"][0], by_kind["HTTPRoute"][0]
    assert gateway["metadata"]["annotations"]["networking.gke.io/certmap"] == target["certificate_map"]
    assert gateway["spec"]["addresses"] == [{"type": "NamedAddress", "value": target["address"]}]
    assert gateway["spec"]["listeners"] == [
        {"name": "https", "hostname": target["hostname"], "protocol": "HTTPS", "port": 443}
    ]
    assert route["spec"]["hostnames"] == [target["hostname"]]
    assert route["spec"]["parentRefs"] == [{"name": target["cluster"], "sectionName": "https"}]
    assert len(route["spec"]["rules"]) == 1
    assert route["spec"]["rules"][0]["backendRefs"] == [{"name": "research-desk", "port": 18100}]
    config = next(doc["data"] for doc in by_kind["ConfigMap"] if doc["metadata"]["name"] == "runtime-config")
    expected_config = {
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
    for key, value in expected_config.items():
        assert config.get(key) == str(value), key
    expected_env = {
        "research-desk": {
            "DESK_MODE": app["desk_mode"],
            "DESK_ANALYST_MODEL": app["desk_analyst_model"],
            "DESK_REVIEWER_MODEL": app["desk_reviewer_model"],
            "DESK_CRITIC_MODEL": app["desk_critic_model"],
            "DESK_CHAIR_MODEL": app["desk_chair_model"],
            "DESK_CHAIR_THINKING_LEVEL": app["desk_chair_thinking_level"],
        },
        "rag-service": {"GENERATIVE_MODEL": app["rag_generation_model"]},
    }
    for name, deployment in deployments.items():
        pod = deployment["spec"]["template"]["spec"]
        assert pod["serviceAccountName"] == name
        assert "google-adc" not in str(pod)
        image = pod["containers"][0]["image"]
        prefix = f"{lock['region']}-docker.pkg.dev/{lock['project']}/{target['registry']}/{name}@sha256:"
        assert re.fullmatch(re.escape(prefix) + r"[0-9a-f]{64}", image), image
        env_items = pod["containers"][0].get("env", [])
        assert len({item["name"] for item in env_items}) == len(env_items), "duplicate environment variable"
        env = {item["name"]: item.get("value") for item in env_items}
        for key, value in expected_env.get(name, {}).items():
            assert env.get(key) == str(value), key
        if name == "research-desk":
            assert env.get("DESK_PUBLIC_HTTPS") == "1"
    print("GKE manifest checked against reviewed target and release pins")


if __name__ == "__main__":
    try:
        check(sys.argv[1])
    except (OSError, KeyError, ValueError, AssertionError, IndexError) as exc:
        sys.exit(f"GKE render check failed: {exc}")
