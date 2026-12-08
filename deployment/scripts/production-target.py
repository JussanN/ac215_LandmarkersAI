#!/usr/bin/env python3
"""Emit reviewed production target fields as shell assignments or a single value."""
import argparse
import shlex
import sys
from release_inputs import load_reviewed

FIELDS = {
    "project": lambda lock: lock["project"],
    "region": lambda lock: lock["region"],
    "zone": lambda lock: lock["target"]["zone"],
    "cluster": lambda lock: lock["target"]["cluster"],
    "namespace": lambda lock: lock["target"]["namespace"],
    "address": lambda lock: lock["target"]["address"],
    "registry": lambda lock: lock["target"]["registry"],
    "bucket": lambda lock: lock["target"]["bucket"],
    "certificate": lambda lock: lock["target"]["certificate"],
    "certificate_map": lambda lock: lock["target"]["certificate_map"],
    "hostname": lambda lock: lock["target"]["hostname"],
}

if __name__ == "__main__":
    try:
        parser = argparse.ArgumentParser()
        parser.add_argument("field", nargs="?", choices=FIELDS)
        args = parser.parse_args()
        lock, _, _ = load_reviewed()
        if args.field:
            print(FIELDS[args.field](lock))
        else:
            for name, getter in FIELDS.items():
                print(f"gke_{name}={shlex.quote(getter(lock))}")
    except (OSError, ValueError, KeyError) as exc:
        sys.exit(f"Production target invalid: {exc}")
