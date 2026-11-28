
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class MockRAGHandler(BaseHTTPRequestHandler):

    def respond(self, status, body):
        payload = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.path == "/health":
            self.respond(200, {
                "status": "healthy",
                "service": "mock-rag"
            })
        else:
            self.respond(404, {"error": "Not found"})

    def do_POST(self):
        if self.path != "/query":
            self.respond(404, {"error": "Not found"})
            return

        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length))

        self.respond(200, {
            "retrieved_rules": [
                {
                    "id": "mock-rule-001",
                    "text": "Historic window replacements must preserve original appearance."
                }
            ],
            "retrieved_permits": [
                {
                    "id": "mock-permit-001",
                    "text": "Previously approved window replacement."
                }
            ],
            "report": (
                "Mock RAG report for proposed work: "
                + payload.get("query", "")
            )
        })


if __name__ == "__main__":
    ThreadingHTTPServer(
        ("0.0.0.0", 8001),
        MockRAGHandler
    ).serve_forever()
