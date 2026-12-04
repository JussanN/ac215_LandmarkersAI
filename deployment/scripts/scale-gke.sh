#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$root"
project=apcomp-215-508000
context="gke_${project}_us-central1-a_landmarkers"
namespace=landmarkers
ip=$(gcloud compute addresses describe landmarkers-gke-ip --global --project "$project" --format='value(address)')
url="http://$ip"
mkdir -p var/kubernetes
evidence="var/kubernetes/gke-scale-$(date -u +%Y%m%dT%H%M%SZ).txt"
k() { kubectl --context "$context" -n "$namespace" "$@"; }
record() {
  date -u '+%Y-%m-%dT%H:%M:%SZ'
  k get deployment/property-resolver
  k get pods -l app=property-resolver -o wide
}
{
  echo 'Initial one Ready resolver pod'
  record
  echo 'kubectl --context '$context' -n '$namespace' scale deployment/property-resolver --replicas=2'
  k scale deployment/property-resolver --replicas=2
  k rollout status deployment/property-resolver --timeout=300s
  k wait --for=condition=Ready pod -l app=property-resolver --timeout=300s
  [[ $(k get deployment/property-resolver -o jsonpath='{.status.readyReplicas}') == 2 ]]
  record
  python3 deployment/scripts/verify-gke.py "$url" --private-only
  curl --fail --silent --show-error "$url/api/config" >/dev/null
  echo 'Resolver request and public Desk route passed at two replicas'
  echo 'kubectl --context '$context' -n '$namespace' scale deployment/property-resolver --replicas=1'
  k scale deployment/property-resolver --replicas=1
  k rollout status deployment/property-resolver --timeout=300s
  [[ $(k get deployment/property-resolver -o jsonpath='{.status.readyReplicas}') == 1 ]]
  for attempt in {1..30}; do
    [[ $(k get pods -l app=property-resolver --no-headers | wc -l | tr -d ' ') == 1 ]] && break
    sleep 2
  done
  [[ $(k get pods -l app=property-resolver --no-headers | wc -l | tr -d ' ') == 1 ]]
  record
  python3 deployment/scripts/verify-gke.py "$url" --private-only
  curl --fail --silent --show-error "$url/api/config" >/dev/null
  echo 'Resolver request and public Desk route passed at one replica'
} | tee "$evidence"
echo "Scaling evidence: $evidence"
