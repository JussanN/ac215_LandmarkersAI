"""Run the retrieval acceptance CLI against HTTP with the MS4 evidence as fixtures."""

import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "docs/evidence/milestone4/liam-rag-20261117-212631"


@pytest.mark.parametrize("mismatch", [False, True], ids=["verified-index", "wrong-build"])
def test_cli_ties_both_http_observations_to_the_restore_receipt(tmp_path, mismatch):
    health = json.loads((FIXTURE / "health.json").read_text())
    retrieval = json.loads((FIXTURE / "response.json").read_text())
    retrieval.pop("report", None)
    retrieval.update(generation_performed=False, report_status="skipped")
    if mismatch:
        retrieval["index"]["index_build_id"] = "unexpected"

    class Handler(BaseHTTPRequestHandler):
        def reply(self, payload):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

        def do_GET(self):
            assert self.path == "/health"
            self.reply(health)

        def do_POST(self):
            assert self.path == "/retrieve"
            self.reply(retrieval)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        out = tmp_path / "receipt.json"
        try:
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/ms5_rag_check.py"),
                 "--base-url", f"http://127.0.0.1:{server.server_port}", "--output", str(out)],
                capture_output=True, text=True, timeout=15,
            )
        finally:
            server.shutdown()
            thread.join()
    if mismatch:
        assert result.returncode != 0 and not out.exists()
        assert "different index" in result.stderr
    else:
        assert result.returncode == 0, result.stderr
        evidence = json.loads(out.read_text())
        assert evidence["generation_performed"] is False
        assert evidence["sources"]["permit"][0]["docket"]
