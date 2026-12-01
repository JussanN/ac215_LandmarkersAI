"""Capture immutable input generations and publish create-only release objects via gcloud."""

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

INPUTS = ("lpc_permits.csv", "lpc_buildings.csv")
STATE = Path("var/ms5/model-source.json")


def gcloud(*argv, capture=False):
    return subprocess.run(
        ["gcloud", "storage", *map(str, argv)], check=True, stdout=subprocess.PIPE if capture else None, text=True,
    ).stdout


def prefix(key):
    value = os.environ[key].rstrip("/")
    if not re.fullmatch(r"gs://[a-z0-9_.-]+(/[a-zA-Z0-9_./-]+)?", value):
        raise ValueError(f"{key} must be a plain Cloud Storage prefix")
    return value


def snapshot():
    root = prefix("PREPARED_DATA_URI")
    sources = {}
    for name in INPUTS:
        uri = f"{root}/{name}"
        version = gcloud("objects", "describe", uri, "--format=value(generation)", capture=True).strip()
        if not version.isdigit():
            raise ValueError(f"Missing generation on {uri}")
        sources[name] = {"uri": uri, "generation": version}
    content = json.dumps(sources, sort_keys=True, indent=2) + "\n"
    STATE.parent.mkdir(parents=True, exist_ok=True)
    pending = STATE.with_suffix(f".{os.getpid()}.tmp")
    pending.write_text(content)
    pending.replace(STATE)
    print(hashlib.sha256(content.encode()).hexdigest())


def download(directory):
    root = prefix("PREPARED_DATA_URI")
    captured = STATE.read_bytes()
    sources = json.loads(captured)
    if set(sources) != set(INPUTS):
        raise ValueError("Source snapshot must name both prepared files")
    for name in INPUTS:
        source = sources[name]
        if source["uri"] != f"{root}/{name}" or not re.fullmatch("[0-9]+", source["generation"]):
            raise ValueError(f"Invalid pinned source for {name}. Run source-version.sh again.")
    # Only permits feed the classifier. The building lookup is a live application dependency.
    permit = sources["lpc_permits.csv"]
    gcloud("cp", f"{permit['uri']}#{permit['generation']}", directory / "lpc_permits.csv")
    (directory / "model-source.json").write_bytes(captured)


def publish(directory):
    release = f"{prefix('MODEL_RELEASE_ROOT')}/{os.environ['RELEASE_ID']}"
    report_file = directory / "model-gate.json"
    report = json.loads(report_file.read_text())
    if report["passed"] is not True or report["release_id"] != os.environ["RELEASE_ID"]:
        raise ValueError("Release has no passing report for this run")
    # Reserve the prefix. A partial or repeated run can never mix old and new files.
    # Re-run after an interruption with a fresh RELEASE_ID.
    gcloud("cp", "--if-generation-match=0", directory / "model-source.json", f"{release}/source.json")
    for filename, expected in sorted(report["files"].items()):
        source = directory / "model" / filename
        if hashlib.sha256(source.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Candidate changed after evaluation: {filename}")
        gcloud("cp", "--if-generation-match=0", source, f"{release}/model/{filename}")
    gcloud("cp", "--if-generation-match=0", report_file, f"{release}/model/model-gate.json")
    return f"{release}/model"


if __name__ == "__main__":
    command = sys.argv[1]
    if command == "snapshot":
        snapshot()
    elif command == "download":
        download(Path(sys.argv[2]))
    elif command == "publish":
        (Path(sys.argv[2]) / "model-uri.txt").write_text(publish(Path(sys.argv[2])) + "\n")
    else:
        raise SystemExit("Expected snapshot, download or publish")
