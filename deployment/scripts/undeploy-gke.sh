#!/usr/bin/env bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/gke-target.sh"
project=$gke_project
zone=$gke_zone
cluster=$gke_cluster
namespace=$gke_namespace
address=$gke_address
context=$gke_context

delete_cluster=false
case "${1:-}" in
  "") ;;
  --delete-cluster) delete_cluster=true ;;
  *) echo "Usage: $0 [--delete-cluster]" >&2; exit 2 ;;
esac
[[ $# -le 1 ]] || { echo "Usage: $0 [--delete-cluster]" >&2; exit 2; }

# List calls fail on missing access; an empty list means the resource is already gone.
cluster_rows=$(gcloud container clusters list --project "$project" --format='value(name,location)')
address_rows=$(gcloud compute addresses list --global --project "$project" --format='value(name,address)')
cluster_exists=false
address_ip=
while IFS=$'\t' read -r name location; do
  if [[ "$name" == "$cluster" && "$location" == "$zone" ]]; then
    cluster_exists=true
  fi
done <<< "$cluster_rows"
while IFS=$'\t' read -r name ip; do
  if [[ "$name" == "$address" ]]; then
    address_ip=$ip
  fi
done <<< "$address_rows"

if [[ "$cluster_exists" == true ]]; then
  gcloud container clusters get-credentials "$cluster" --zone "$zone" --project "$project"
  [[ $(kubectl config current-context) == "$context" ]] || {
    echo "Refusing to undeploy: unexpected kubectl context." >&2
    exit 1
  }

  # Remove the public entry first, then wait for its GCP forwarding rule to disappear.
  kubectl --context "$context" -n "$namespace" delete httproute/landmarkers gateway/landmarkers \
    --ignore-not-found=true --wait=true
  if [[ -n "$address_ip" ]]; then
    for attempt in {1..60}; do
      rule_ips=$(gcloud compute forwarding-rules list --global --project "$project" --format='value(IPAddress)')
      if ! grep -Fxq "$address_ip" <<< "$rule_ips"; then
        break
      fi
      if [[ "$attempt" == 60 ]]; then
        echo "Public forwarding rule still uses $address_ip; inspect GKE Gateway cleanup before continuing." >&2
        exit 1
      fi
      sleep 10
    done
  fi

  if [[ "$delete_cluster" == true ]]; then
    kubectl --context "$context" delete namespace "$namespace" --ignore-not-found=true --wait=true
    gcloud container clusters delete "$cluster" --zone "$zone" --project "$project" --quiet
    echo "Application namespace and GKE cluster $cluster deleted."
  else
    echo "Public Gateway removed; GKE cluster, namespace, and workloads were left unchanged in $context."
  fi
else
  echo "GKE cluster $cluster is already absent in $zone."
fi

if [[ -n "$address_ip" ]]; then
  echo "Reserved public IP $address ($address_ip) retained for the next cluster."
else
  echo "Reserved public IP $address is missing; restore the base resource before reopening."
fi
