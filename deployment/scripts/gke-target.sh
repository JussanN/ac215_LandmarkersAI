#!/usr/bin/env bash
set -euo pipefail
gke_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
eval "$(cd "$gke_root" && uv run --project deployment --locked python deployment/scripts/production-target.py)"
gke_context="gke_${gke_project}_${gke_zone}_${gke_cluster}"
