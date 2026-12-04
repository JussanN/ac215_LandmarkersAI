#!/usr/bin/env python3
"""Check the public application and private routes without printing proposal text."""
import argparse
import http.cookiejar
import json
from pathlib import Path
import subprocess
import sys
from urllib.request import Request, HTTPCookieProcessor, ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[2]
LOCK = __import__('yaml').safe_load((ROOT / 'var/kubernetes/release-lock.yaml').read_text())
CONTEXT = 'gke_apcomp-215-508000_us-central1-a_landmarkers'
NAMESPACE = 'landmarkers'

def kubectl(*args):
    return subprocess.run(['kubectl', '--context', CONTEXT, '-n', NAMESPACE, *args], check=True, text=True, capture_output=True).stdout

def inside(url, payload=None):
    code = """import json,sys,urllib.request
data=None if sys.argv[2]=='-' else sys.argv[2].encode()
req=urllib.request.Request(sys.argv[1],data=data,headers={} if data is None else {'Content-Type':'application/json'})
with urllib.request.urlopen(req,timeout=120) as r: print(json.dumps(json.load(r)))"""
    output = kubectl('exec', 'deploy/orchestrator', '--', 'python', '-c', code, url, '-' if payload is None else json.dumps(payload))
    return json.loads(output)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('url', help='Gateway URL, e.g. http://1.2.3.4')
    parser.add_argument('--private-only', action='store_true')
    args = parser.parse_args()
    health = inside('http://rag-service:8001/health')
    assert health['index_build_id'] == LOCK['rag']['index_build_id']
    assert health['count'] == LOCK['rag']['expected_counts']['total']
    resolved = inside('http://property-resolver:8000/resolve', {'address': '17 King Street, New York, NY'})
    assert resolved['status'] == 'resolved'
    print(f"Private: RAG build {health['index_build_id']} count {health['count']}; resolver resolved")
    if args.private_only:
        return
    jar = http.cookiejar.CookieJar()
    opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(jar))
    base = args.url.rstrip('/')
    def request(path, payload=None):
        data = None if payload is None else json.dumps(payload).encode()
        req = Request(base + path, data=data, headers={} if data is None else {'Content-Type':'application/json'})
        with opener.open(req, timeout=360) as response:
            body = response.read()
            return response.status, json.loads(body) if response.headers.get_content_type() == 'application/json' else body
    status, page = request('/')
    assert status == 200 and b'Landmarkers' in page
    status, config = request('/api/config')
    assert status == 200 and config['mode'] == 'live'
    sample = json.loads((ROOT / 'services/research_desk/sample.json').read_text())['request']
    status, result = request('/api/analyze', {key: sample[key] for key in ('address', 'proposed_work')})
    assert status == 200 and result['analysis_id']
    assert result.get('component_status', {}).get('prediction') == 'available', result.get('component_status')
    assert result.get('component_status', {}).get('retrieval') == 'available', result.get('component_status')
    assert result.get('component_status', {}).get('report') == 'generated', result.get('component_status')
    assert result.get('sources'), 'No citations in the analysis'
    assert not result.get('warnings'), 'Analysis exposed warnings'
    analysis_id = result['analysis_id']
    status, saved = request('/api/results/' + analysis_id)
    assert status == 200 and saved['analysis_id'] == analysis_id
    status, chat = request('/api/chat', {'analysis_id': analysis_id, 'question': 'Which permits support this proposal?', 'mode': 'quick'})
    assert status == 200 and chat.get('answer')
    print(f'Public: page, live proposal, saved result, chat all HTTP 200; analysis {analysis_id}; prediction available; retrieval available; report generated; {len(result["sources"])} sources; no warnings')

if __name__ == '__main__':
    try:
        main()
    except (AssertionError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f'GKE verification failed: {exc}')
