"""Exercise the RAG process against a disposable, persisted Chroma index."""

from contextlib import closing
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest


from src import app as rag_app

SERVICE = Path(rag_app.__file__).resolve().parent.parent


def request(port, path, payload=None):
    """Issue a bounded loopback request and decode the service's JSON response."""
    with closing(HTTPConnection("127.0.0.1", port, timeout=3)) as connection:
        if payload is None:
            connection.request("GET", path)
        else:
            connection.request("POST", path, json.dumps(payload), {"Content-Type": "application/json"})
        response = connection.getresponse()
        return response.status, json.loads(response.read())


def wait_until_listening(process, port, log_path):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and process.poll() is None:
        try:
            return request(port, "/health")
        except ConnectionRefusedError:
            time.sleep(0.1)
    raise AssertionError(
        f"RAG did not accept HTTP requests (exit={process.poll()}).\n" + log_path.read_text(errors="replace")
    )


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


class LocalRagProcessTests(unittest.TestCase):
    def test_live_index_count_controls_readiness_and_retrieval(self):
        import chromadb
        from chromadb.config import Settings

        # Windows may retain ChromaDB file handles after the client is closed.
        directory = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=sys.platform == "win32")))
        database = directory / "chroma"
        client = chromadb.PersistentClient(path=str(database), settings=Settings(anonymized_telemetry=False))
        try:
            collection = client.create_collection("nyc_landmarks")
            collection.add(
                ids=["fixture-rule", "fixture-permit"],
                documents=["Rule on sash repair.", "Permit for sash repair."],
                metadatas=[{"type": "rule"}, {"type": "permit"}],
                embeddings=[[1.0, 0.0], [0.0, 1.0]],
            )
        finally:
            client.close()

        manifest = {
            "status": "complete",
            "collection": "nyc_landmarks",
            "counts": {"total": 2},
            "data_version": "ci-fixture",
            "index_build_id": directory.name,
        }
        manifest_path = directory / "manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]

        env = {key: value for key, value in os.environ.items() if not key.startswith("CHROMA_")}
        env.update(
            CHROMA_PERSIST_DIR=str(database),
            PORT=str(port),
            RAG_REQUIRE_INDEX="1",
            ANONYMIZED_TELEMETRY="False",
            PYTHONNOUSERSITE="1",
        )
        log_path = directory / "server.log"
        log = self.enterContext(log_path.open("wb"))
        process = subprocess.Popen(
            [sys.executable, "-m", "src.app"],
            cwd=SERVICE,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        self.addCleanup(stop, process)
        status, health = wait_until_listening(process, port, log_path)
        self.assertEqual(status, 200, health)
        self.assertEqual(health["count"], 2)
        self.assertEqual(health["collection"], "nyc_landmarks")
        self.assertEqual(health["data_version"], "ci-fixture")
        self.assertEqual(health["index_build_id"], directory.name)

        # The persisted rows stay fixed while the producer's claimed count changes.
        manifest["counts"]["total"] = 3
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        self.assertEqual(request(port, "/health"), (503, {"error": "RAG_INDEX_UNAVAILABLE"}))
        status, failure = request(port, "/retrieve", {"query": "Repair the sash"})
        self.assertEqual(status, 503, failure)
        self.assertEqual(failure["error"], "RAG_RETRIEVAL_FAILED")
        self.assertNotIn("report", failure)
        if "generation_performed" in failure:
            self.assertIs(failure["generation_performed"], False)

        manifest["counts"]["total"] = 2
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        self.assertEqual(request(port, "/health"), (200, health))


if __name__ == "__main__":
    unittest.main()
