#!/usr/bin/env python3
"""Reject unsafe or unpinned GKE manifests before applying them."""
import re
import sys

import yaml

docs = list(yaml.safe_load_all(open(sys.argv[1])))
by_kind = {}
for doc in docs:
    if doc:
        by_kind.setdefault(doc['kind'], []).append(doc)
deployments = {doc['metadata']['name']: doc for doc in by_kind['Deployment']}
services = {doc['metadata']['name']: doc for doc in by_kind['Service']}
expected = {'research-desk', 'orchestrator', 'property-resolver', 'rag-service'}
assert set(deployments) == set(services) == expected
assert all(doc['spec']['type'] == 'ClusterIP' for doc in services.values())
assert len(by_kind['Gateway']) == len(by_kind['HTTPRoute']) == 1
assert len(by_kind['HTTPRoute'][0]['spec']['rules']) == 1
assert by_kind['HTTPRoute'][0]['spec']['rules'][0]['backendRefs'] == [{'name': 'research-desk', 'port': 18100}]
for name, deployment in deployments.items():
    pod = deployment['spec']['template']['spec']
    assert pod['serviceAccountName'] == name
    assert 'google-adc' not in str(pod)
    image = pod['containers'][0]['image']
    assert re.fullmatch(r'us-central1-docker\.pkg\.dev/apcomp-215-508000/landmarkersai/' + name + r'@sha256:[0-9a-f]{64}', image), image
print('GKE manifest checked: four immutable images, Workload Identity service accounts, one Desk-only Gateway')
