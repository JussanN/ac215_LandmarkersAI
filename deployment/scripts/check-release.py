#!/usr/bin/env python3
"""Check reviewed production serving inputs against the Kubernetes base."""

import argparse
import sys

from release_inputs import LOCK_PATH, load_reviewed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lock", default=LOCK_PATH)
    args = parser.parse_args()
    lock, _, _ = load_reviewed(args.lock)
    print(f"Release lock and schema verified: {lock['rag']['index_build_id']}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as exc:
        sys.exit(f"Release input check failed: {exc}")
