#!/usr/bin/env bash
# Confirm public DNS still points at the reviewed production address and ACME target.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/gke-target.sh"

address_ip=$(gcloud compute addresses describe "$gke_address" --global \
  --project "$gke_project" --format='value(address)')
[[ -n "$address_ip" ]] || { echo "Reserved address $gke_address has no IP" >&2; exit 1; }

dns_ips=$(dig +short A "$gke_hostname" | sort -u)
if [[ "$dns_ips" != "$address_ip" ]]; then
  echo "Public A record for $gke_hostname does not match reserved address $gke_address ($address_ip)" >&2
  exit 1
fi

expected_acme='5e16a64f-983f-47b6-bfea-1aa28aeaf03b.10.authorize.certificatemanager.goog.'
acme_target=$(dig +short CNAME "_acme-challenge.$gke_hostname" | tr '[:upper:]' '[:lower:]')
if [[ "$acme_target" != "$expected_acme" ]]; then
  echo "Public ACME CNAME for $gke_hostname does not match the reviewed certificate target" >&2
  exit 1
fi
echo "Public A and ACME CNAME match the reviewed production target."
