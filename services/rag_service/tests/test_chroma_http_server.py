"""Exercise artifact-selection failures and the actual HTTP verification contract."""

import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from src import chroma_http_check as check
from src import chroma_server as server


def prepared_tree(tmp_path):
    root = tmp_path / "server"
    database = root / "index" / "chroma" / "chroma.sqlite3"
    database.parent.mkdir(parents=True)
    database.write_bytes(b"synthetic sqlite placeholder for metadata-only unit test")
    index = {"format_version": 1, "status": "complete", "data_version": server.DATA_VERSION, "index_build_id": server.BUILD_ID, "collection": server.COLLECTION, "chroma_version": server.CHROMA_VERSION, "counts": server.EXPECTED_COUNTS, "embedding": {"model": server.EMBEDDING_MODEL, "dimension": server.EMBEDDING_DIMENSION}}
    receipt = {"status": "RESTORED", "data_version": server.DATA_VERSION, "index_build_id": server.BUILD_ID, "manifest": {"uri": server.MANIFEST_URI, "generation": server.MANIFEST_GENERATION}, "expected_counts": server.EXPECTED_COUNTS, "snapshot": {"sha256": server.SNAPSHOT_SHA256, "generation": server.SNAPSHOT_GENERATION, "bytes": server.SNAPSHOT_BYTES, "uri": server.MANIFEST_URI.rsplit("/", 1)[0] + "/chroma.tar.gz"}}
    (root / "index" / "manifest.json").write_text(json.dumps(index))
    (root / "restore-receipt.json").write_text(json.dumps(receipt))
    return root


def test_reuses_matching_preparation_without_any_database_or_cloud_client(tmp_path, monkeypatch):
    root = prepared_tree(tmp_path)
    def unexpected_restore(*args, **kwargs):
        pytest.fail("Existing matching preparation must not download again")
    monkeypatch.setitem(sys.modules, "src.rag_restore", SimpleNamespace(restore_snapshot=unexpected_restore))
    result = server.prepare(root, require_prepared=True)
    assert result["status"] == "CHROMA_INPUT_PREPARED"
    assert result["chroma_dir"] == str(root / "index" / "chroma")


@pytest.mark.parametrize("field,value", [("status", "partial"), ("data_version", "another-release"), ("manifest", {"uri": server.MANIFEST_URI, "generation": 1}), ("snapshot", {"sha256": "0" * 64})])
def test_rejects_wrong_or_partial_existing_receipt_without_overwrite(tmp_path, field, value):
    root = prepared_tree(tmp_path)
    path = root / "restore-receipt.json"
    receipt = json.loads(path.read_text())
    receipt[field] = value
    path.write_text(json.dumps(receipt))
    original = path.read_bytes()
    with pytest.raises(ValueError):
        server.prepare(root)
    assert path.read_bytes() == original


@pytest.mark.parametrize("field,value", [("chroma_version", "0.6.0"), ("collection", "empty"), ("counts", {"rule": 0, "permit": 0, "total": 0}), ("embedding", {"model": "gemini-embedding-001", "dimension": 768})])
def test_rejects_incompatible_producer_metadata(tmp_path, field, value):
    root = prepared_tree(tmp_path)
    path = root / "index" / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest[field] = value
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        server.validate_prepared(root)


def test_require_prepared_does_not_create_missing_directory(tmp_path):
    target = tmp_path / "missing"
    with pytest.raises(ValueError, match="Prepare"):
        server.prepare(target, require_prepared=True)
    assert not target.exists()


def test_restore_new_directory_once_with_exact_pins(tmp_path, monkeypatch):
    root = tmp_path / "server"
    calls = []
    def fake_restore(uri, output, generation, project):
        calls.append((uri, output, generation, project))
        prepared_tree(tmp_path)
    monkeypatch.setitem(sys.modules, "src.rag_restore", SimpleNamespace(restore_snapshot=fake_restore))
    assert server.prepare(root)["status"] == "CHROMA_INPUT_PREPARED"
    assert calls == [(server.MANIFEST_URI, root, server.MANIFEST_GENERATION, "apcomp-215-508000")]
    server.prepare(root)
    assert len(calls) == 1


def test_rejects_linked_database_and_linked_restore_root(tmp_path):
    root = prepared_tree(tmp_path)
    link = tmp_path / "linked"
    link.symlink_to(root, target_is_directory=True)
    with pytest.raises(ValueError, match="symlink"):
        server.prepare(link)
    database = root / "index" / "chroma" / "chroma.sqlite3"
    database.unlink()
    database.symlink_to(root / "index" / "manifest.json")
    with pytest.raises(ValueError, match="database"):
        server.validate_prepared(root)


def test_real_server_command_uses_selected_directory_and_port(monkeypatch):
    monkeypatch.setattr(server, "version", lambda _: server.CHROMA_VERSION)
    command = server.server_command("/work/server/index/chroma", 8000)
    assert command[1:] == ["run", "--path", "/work/server/index/chroma", "--host", "0.0.0.0", "--port", "8000"]
    monkeypatch.setattr(server, "version", lambda _: "0.6.0")
    with pytest.raises(RuntimeError, match="locked"):
        server.server_command("/work/server/index/chroma", 8000)


@pytest.mark.parametrize("port", [0, 65536, True, "8000"])
def test_invalid_port_never_launches_server(port):
    with pytest.raises(ValueError):
        server.server_command("/unused", port)


class CollectionDouble:
    def __init__(self):
        self.counts = dict(server.EXPECTED_COUNTS)
        self.dimension = 384
        self.wrong_id = False
        self.missing_text = False
        self.query_calls = []

    def get(self, where=None, limit=1, offset=0, include=None):
        if include == ["embeddings"]:
            return {"embeddings": [[0.0] * self.dimension]}
        label = where["type"]
        return {"ids": [f"{label}_{i}" for i in range(offset, min(offset + limit, self.counts[label]))]}

    def count(self):
        return self.counts["total"]

    def query(self, query_embeddings, n_results, where, include):
        self.query_calls.append((query_embeddings, n_results, where))
        label = where["type"]
        identifier = "wrong" if self.wrong_id else check.EXPECTED_QUERY_IDS[label]
        return {"ids": [[identifier]], "documents": [["" if self.missing_text else "usable context"]], "metadatas": [[{"type": label}]], "distances": [[0.25]]}


class ClientDouble:
    def __init__(self):
        self.collection = CollectionDouble()
        self.server_version = server.CHROMA_VERSION

    def heartbeat(self):
        return 123456789

    def get_version(self):
        return self.server_version

    def get_collection(self, name, embedding_function):
        assert name == server.COLLECTION
        assert embedding_function is None
        return self.collection


def embedded_probe(texts):
    assert texts == [check.QUERY]
    return [[0.1] * 384]


def test_http_check_requires_counts_dimension_and_both_known_retrievals():
    client = ClientDouble()
    result = check.verify_http(client, embedding_function=embedded_probe)
    assert result["status"] == "CHROMA_HTTP_VERIFIED"
    assert result["counts"] == server.EXPECTED_COUNTS
    assert result["retrieved_ids"] == {"rule": ["rule_368"], "permit": ["permit_3735"]}
    assert len(client.collection.query_calls) == 2
    assert "usable context" not in json.dumps(result)


def test_accepts_native_rust_api_version_without_mislabeling_package_version():
    client = ClientDouble()
    client.server_version = "1.0.0"
    result = check.verify_http(client, embedding_function=embedded_probe)
    assert result["server_version"] == "1.0.0"
    assert result["client_package_version"] == "1.5.9"
    assert "locked image" in result["version_identity_note"]


@pytest.mark.parametrize("failure", ["version", "count", "dimension", "wrong_id", "missing_text"])
def test_http_check_rejects_incomplete_or_incompatible_server(failure):
    client = ClientDouble()
    if failure == "version":
        client.server_version = "0.6.0"
    elif failure == "count":
        client.collection.counts["permit"] = 0
    elif failure == "dimension":
        client.collection.dimension = 768
    else:
        setattr(client.collection, failure, True)
    with pytest.raises(RuntimeError):
        check.verify_http(client, embedding_function=embedded_probe)


def test_count_detects_duplicate_paged_identifiers():
    collection = SimpleNamespace(get=lambda **kwargs: {"ids": ["same", "same"]})
    with pytest.raises(RuntimeError, match="duplicate"):
        check.type_count(collection, "rule")


def test_output_is_a_small_complete_json_record(tmp_path):
    target = tmp_path / "evidence" / "check.json"
    check.write_evidence(target, {"status": "CHROMA_HTTP_VERIFIED", "counts": server.EXPECTED_COUNTS})
    assert json.loads(target.read_text())["counts"] == server.EXPECTED_COUNTS
    assert not target.with_name(target.name + ".tmp").exists()
