#!/usr/bin/env python3
"""Require the existing production namespace and public route for app updates."""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from release_inputs import load_reviewed  # noqa: E402


LOCK, _, _ = load_reviewed()
TARGET = LOCK["target"]
CONTEXT = f"gke_{LOCK['project']}_{TARGET['zone']}_{TARGET['cluster']}"
NAMESPACE = TARGET["namespace"]


def has_fields(actual, expected):
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(has_fields(actual.get(key), value) for key, value in expected.items())
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(actual) == len(expected)
            and all(has_fields(item, value) for item, value in zip(actual, expected))
        )
    return actual == expected


def get_resource(kind, name, namespace=False):
    command = ["kubectl", "--context", CONTEXT]
    if namespace:
        command.extend(["-n", NAMESPACE])
    command.extend(["get", kind, name, "-o", "json"])
    return json.loads(subprocess.check_output(command, text=True))


def require_live():
    namespace = get_resource("namespace", NAMESPACE)
    gateway = get_resource("gateway", TARGET["cluster"], namespace=True)
    route = get_resource("httproute", TARGET["cluster"], namespace=True)
    for resource in (namespace, gateway, route):
        if resource.get("metadata", {}).get("deletionTimestamp"):
            raise ValueError("The production namespace or public route is being deleted")
    if namespace.get("status", {}).get("phase") != "Active":
        raise ValueError("The production namespace is not Active")
    spec = gateway.get("spec", {})
    if spec.get("gatewayClassName") != "gke-l7-global-external-managed":
        raise ValueError("The existing Gateway uses an unexpected class")
    if not has_fields(spec.get("addresses"), [{"type": "NamedAddress", "value": TARGET["address"]}]):
        raise ValueError("The existing Gateway uses an unexpected address")
    if not has_fields(
        spec.get("listeners"), [{"name": "https", "hostname": TARGET["hostname"], "protocol": "HTTPS", "port": 443}]
    ):
        raise ValueError("The existing Gateway uses an unexpected listener")
    annotations = gateway.get("metadata", {}).get("annotations", {})
    if annotations.get("networking.gke.io/certmap") != TARGET["certificate_map"]:
        raise ValueError("The existing Gateway uses an unexpected certificate map")
    route_spec = route.get("spec", {})
    if route_spec.get("hostnames") != [TARGET["hostname"]]:
        raise ValueError("The existing HTTPRoute uses an unexpected hostname")
    if not has_fields(route_spec.get("parentRefs"), [{"name": TARGET["cluster"], "sectionName": "https"}]):
        raise ValueError("The existing HTTPRoute uses an unexpected Gateway")
    if not has_fields(route_spec.get("rules"), [{"backendRefs": [{"name": "research-desk", "port": 18100}]}]):
        raise ValueError("The existing HTTPRoute uses an unexpected backend")
    print("Existing production namespace, Gateway, and HTTPRoute verified")


if __name__ == "__main__":
    try:
        require_live()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Normal GKE deploy refused: public application is absent or changed: {exc}")
