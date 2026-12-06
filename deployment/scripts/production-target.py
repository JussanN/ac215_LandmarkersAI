#!/usr/bin/env python3
"""Emit reviewed production target fields as shell assignments or a single value."""
import argparse
import shlex
import sys
from release_inputs import load_reviewed

FIELDS = {
    "project": lambda l: l["project"],
    "region": lambda l: l["region"],
    "zone": lambda l: l["target"]["zone"],
    "cluster": lambda l: l["target"]["cluster"],
    "namespace": lambda l: l["target"]["namespace"],
    "address": lambda l: l["target"]["address"],
    "registry": lambda l: l["target"]["registry"],
    "bucket": lambda l: l["target"]["bucket"],
    "certificate": lambda l: l["target"]["certificate"],
    "certificate_map": lambda l: l["target"]["certificate_map"],
    "hostname": lambda l: l["target"]["hostname"],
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
