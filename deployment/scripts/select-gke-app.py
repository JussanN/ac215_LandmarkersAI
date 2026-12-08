#!/usr/bin/env python3
"""Write only workload resources from a validated full GKE release render."""

import argparse
from pathlib import Path
import sys

import yaml


PUBLIC_KINDS = {"Namespace", "Gateway", "HTTPRoute"}
APP_KINDS = {"ConfigMap", "ServiceAccount", "Deployment", "Service", "HealthCheckPolicy", "GCPBackendPolicy"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("rendered")
    parser.add_argument("output")
    args = parser.parse_args()
    documents = [item for item in yaml.safe_load_all(Path(args.rendered).read_text()) if item]
    kinds = [item["kind"] for item in documents]
    if set(kinds) - PUBLIC_KINDS - APP_KINDS:
        raise ValueError(f"Unexpected GKE resource kinds: {set(kinds) - PUBLIC_KINDS - APP_KINDS}")
    if kinds.count("Namespace") != 1 or kinds.count("Gateway") != 1 or kinds.count("HTTPRoute") != 1:
        raise ValueError("Expected one Namespace, Gateway, and HTTPRoute in the full release")
    application = [item for item in documents if item["kind"] in APP_KINDS]
    if not application:
        raise ValueError("No workload resources in the release")
    Path(args.output).write_text(yaml.safe_dump_all(application, sort_keys=False))
    print(f"Selected {len(application)} app resources; public resources excluded")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, yaml.YAMLError) as exc:
        sys.exit(f"GKE app selection failed: {exc}")
