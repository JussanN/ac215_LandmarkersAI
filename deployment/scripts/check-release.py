#!/usr/bin/env python3
"""Check the local release lock against the kind manifest and mounted schema."""

import hashlib
from pathlib import Path
import sys

import yaml


ROOT = Path(__file__).resolve().parents[2]
lock = yaml.safe_load((ROOT / "var/kubernetes/release-lock.yaml").read_text())
config = yaml.safe_load((ROOT / "deployment/k8s/base/configmap.yaml").read_text())["data"]
schema = ROOT / lock["vertex"]["schema_file"]
checks = {
    "project": (config["GOOGLE_CLOUD_PROJECT"], lock["project"]),
    "region": (config["VERTEX_LOCATION"], lock["region"]),
    "endpoint": (config["ENDPOINT_NAME"], lock["vertex"]["endpoint"]),
    "prepared data bucket": (config["GCS_MODEL_BUCKET"], "landmarkersai"),
    "prepared data prefix": (config["GCS_DATASET_PREFIX"], "datasets/prepared/"),
    "schema digest": (config["LANDMARKERS_CLASSIFIER_SCHEMA_SHA256"], lock["vertex"]["schema_sha256"]),
    "manifest": (config["RAG_MANIFEST_URI"], lock["rag"]["manifest_uri"]),
    "manifest generation": (str(config["RAG_MANIFEST_GENERATION"]), str(lock["rag"]["manifest_generation"])),
    "index build": (config["RAG_EXPECTED_INDEX_BUILD_ID"], lock["rag"]["index_build_id"]),
    "snapshot digest": (config["RAG_EXPECTED_SNAPSHOT_SHA256"], lock["rag"]["snapshot_sha256"]),
}
for name, (actual, expected) in checks.items():
    if actual != expected:
        sys.exit(f"Release mismatch: {name}. Reconcile the release lock and base ConfigMap before deployment.")
if hashlib.sha256(schema.read_bytes()).hexdigest() != lock["vertex"]["schema_sha256"]:
    sys.exit("The local verified classifier schema differs from the release lock.")
print(f"Release lock and schema verified: {lock['rag']['index_build_id']}")
