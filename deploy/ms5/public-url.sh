#!/usr/bin/env bash
# Wait for the GKE public service address. stdout contains only the URL.
set -euo pipefail
for ((attempt=0; attempt<120; attempt++)); do
    address=$(kubectl -n landmarkers-ms5 get service research-desk \
        -o 'jsonpath={range .status.loadBalancer.ingress[*]}{.ip}{.hostname}{end}')
    if [[ -n "$address" ]]; then
        printf 'http://%s\n' "$address"
        exit 0
    fi
    sleep 5
done
echo "No external address allocated within 10 minutes. Inspect the research-desk Service and GKE quota." >&2
exit 1
