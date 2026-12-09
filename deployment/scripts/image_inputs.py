#!/usr/bin/env python3
"""Content tags for the files each production Dockerfile copies into its image."""

import hashlib
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
INPUTS = {
    "research-desk": ("services/research_desk",),
    "orchestrator": (
        ".dockerignore",
        "data",
        "modeling",
        "artifacts/models",
        "services/property_resolver",
        "services/orchestrator",
        "tests/orchestrator",
    ),
    "property-resolver": (
        ".dockerignore",
        "data",
        "services/__init__.py",
        "services/property_resolver",
        "tests/__init__.py",
        "tests/property_resolver",
        "pytest.ini",
    ),
    "rag-service": (
        ".dockerignore",
        "data",
        "services/rag_service",
        "tests/rag_service",
    ),
}


def tracked_inputs(root, service):
    """Use checked-in build inputs; reject local changes that the source SHA omits."""
    paths = INPUTS[service]
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=all", "--", *paths], cwd=root)
    if dirty:
        raise ValueError(f"Commit {service} build inputs before publishing images")
    raw = subprocess.check_output(["git", "ls-files", "--cached", "-z", "--", *paths], cwd=root)
    files = [Path(name.decode()) for name in raw.split(b"\0") if name]
    if not files:
        raise ValueError(f"No checked-in build inputs for {service}")
    return files


def content_tag(root, service, files):
    digest = hashlib.sha256()
    for relative in sorted(files):
        path = root / relative
        if not path.is_file():
            raise ValueError(f"Missing build input: {relative}")
        digest.update(relative.as_posix().encode() + b"\0")
        if path.is_symlink():
            digest.update(b"symlink\0" + str(path.readlink()).encode())
        else:
            digest.update(path.read_bytes())
        digest.update(b"\0")
    return f"content-{digest.hexdigest()[:20]}"


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in INPUTS:
        raise SystemExit(f"Usage: {sys.argv[0]} <{'|'.join(INPUTS)}>")
    service = sys.argv[1]
    print(content_tag(ROOT, service, tracked_inputs(ROOT, service)))


if __name__ == "__main__":
    main()
