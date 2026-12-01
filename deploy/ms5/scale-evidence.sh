#!/usr/bin/env bash
# Demonstrate a real scale-up/down on the stateless resolver and save time-stamped output.
set -euo pipefail
cd "$(dirname "$0")/../.."
k=(kubectl -n landmarkers-ms5)
target=deployment/property-resolver
before=$("${k[@]}" get "$target" -o 'jsonpath={.spec.replicas}')
[[ "$before" =~ ^[1-9][0-9]*$ ]] || { echo "Start with a healthy running resolver." >&2; exit 1; }
after=$((before+1))
mkdir -p var/ms5/evidence
log="var/ms5/evidence/scaling-$(date -u +%Y%m%dT%H%M%SZ).log"
exec > >(tee "$log") 2>&1
restore() {
    "${k[@]}" scale "$target" --replicas="$before"
    "${k[@]}" rollout status "$target" --timeout=10m
}
trap restore EXIT
snapshot() {
    date -u '+%Y-%m-%dT%H:%M:%SZ'
    "${k[@]}" get "$target" -o wide
    "${k[@]}" get pods -l app=property-resolver -o wide
}
echo "Context: $(kubectl config current-context), namespace: landmarkers-ms5"
"${k[@]}" rollout status "$target" --timeout=5m
snapshot
echo "kubectl -n landmarkers-ms5 scale $target --replicas=$after"
"${k[@]}" scale "$target" --current-replicas="$before" --replicas="$after"
"${k[@]}" rollout status "$target" --timeout=10m
snapshot
echo "kubectl -n landmarkers-ms5 scale $target --replicas=$before"
restore
trap - EXIT
snapshot
echo "Evidence: $log"
