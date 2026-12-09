#!/usr/bin/env python3
"""Create, verify, and render a complete immutable GKE release bundle."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

import yaml

from release_inputs import BUNDLE_PATH, LOCK_PATH, ROOT, SERVICES, git_sha, load_bundle, load_reviewed, validate_images


def atomic_write(path, content, mode=0o600):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, prefix=f".{path.name}.", delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
            os.fchmod(handle.fileno(), mode)
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    os.replace(temp, path)


def create(args):
    lock, raw, _ = load_reviewed(args.lock)
    images = {}
    for item in args.image:
        service, separator, ref = item.partition("=")
        if not separator or service in images:
            raise ValueError(f"Invalid or duplicate --image entry: {item}")
        images[service] = ref
    if args.digest_list:
        for line in Path(args.digest_list).read_text().splitlines():
            service, ref = line.split()
            if service in images:
                raise ValueError(f"Duplicate image: {service}")
            images[service] = ref
    validate_images(images, lock["project"], lock["region"], lock["target"]["registry"])
    bundle = {
        "format_version": 1,
        "source_sha": git_sha(),
        "lock_sha256": hashlib.sha256(raw).hexdigest(),
        "schema_sha256": lock["vertex"]["schema_sha256"],
        "selection": lock,
        "images": images,
    }
    # GitHub's artifact uploader runs as the host user, not the toolchain container's root user.
    atomic_write(args.output, json.dumps(bundle, indent=2, sort_keys=True) + "\n", mode=0o644)
    load_bundle(args.output, args.lock)
    print(f"Release bundle created: {args.output}")


def render(args):
    bundle = load_bundle(args.bundle, args.lock)
    overlay = Path(args.overlay)
    base = ROOT / "deployment/k8s/gke"
    relative_base = os.path.relpath(base, overlay.parent)
    images = bundle["images"]
    entries = []
    for service in SERVICES:
        name, digest = images[service].split("@", 1)
        entries.append({"name": f"landmarkers/{service}", "newName": name, "digest": digest})
    manifest = {
        "apiVersion": "kustomize.config.k8s.io/v1beta1",
        "kind": "Kustomization",
        "resources": [relative_base],
        "images": entries,
    }
    digest_lines = "".join(f"{service} {images[service]}\n" for service in SERVICES)
    atomic_write(overlay, yaml.safe_dump(manifest, sort_keys=False))
    atomic_write(args.digest_list, digest_lines)
    print(f"Release overlay and digest list rendered from {args.bundle}")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    make = sub.add_parser("create")
    make.add_argument("--lock", default=LOCK_PATH)
    make.add_argument("--output", default=BUNDLE_PATH)
    make.add_argument("--image", action="append", default=[])
    make.add_argument("--digest-list")
    check = sub.add_parser("verify")
    check.add_argument("--lock", default=LOCK_PATH)
    check.add_argument("--bundle", default=BUNDLE_PATH)
    output = sub.add_parser("render")
    output.add_argument("--lock", default=LOCK_PATH)
    output.add_argument("--bundle", default=BUNDLE_PATH)
    output.add_argument("--overlay", default=ROOT / "deployment/k8s/gke-generated/kustomization.yaml")
    output.add_argument("--digest-list", default=ROOT / "var/kubernetes/gke-image-digests.txt")
    args = parser.parse_args()
    if args.command == "create":
        create(args)
    elif args.command == "verify":
        load_bundle(args.bundle, args.lock)
        print(f"Release bundle verified: {args.bundle}")
    else:
        render(args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, json.JSONDecodeError, yaml.YAMLError) as exc:
        sys.exit(f"Release bundle failed: {exc}")
