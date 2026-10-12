"""Prepare an explicit local source manifest; no automatic network downloads."""
from __future__ import annotations
import hashlib
import json
import os
import tempfile
from pathlib import Path
from .schemas import Chunk


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write("\n")
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def load_corpus(path: Path) -> list[Chunk]:
    rows = [Chunk.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise ValueError("Corpus is empty")
    if len({c.chunk_id for c in rows}) != len(rows):
        raise ValueError("Duplicate chunk IDs in corpus")
    if not any(c.kind == "rule" for c in rows):
        raise ValueError("At least one extracted rule is required")
    return rows


def write_corpus(path: Path, chunks: list[Chunk]):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".corpus-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            for c in sorted(chunks, key=lambda c: c.chunk_id):
                f.write(c.model_dump_json() + "\n")
        load_corpus(Path(tmp))
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def prepare(config_path: Path, data_dir: Path):
    from .ingestion import extract_pdf, parse_permits
    spec = json.loads(config_path.read_text(encoding="utf-8"))
    if set(spec) != {"sources"} or not isinstance(spec["sources"], list) or not spec["sources"]:
        raise ValueError("Source config must contain a nonempty sources list")
    chunks, reports, seen = [], [], set()
    for item in spec["sources"]:
        allowed = {"kind", "path", "source_id", "source_url", "retrieved_at", "effective_date", "max_rows"}
        if set(item) - allowed:
            raise ValueError("Unknown source configuration fields")
        source_id = item["source_id"]
        if source_id in seen:
            raise ValueError("source_id values must be unique")
        seen.add(source_id)
        path = (config_path.parent / item["path"]).resolve()
        if not path.is_file():
            raise ValueError(f"Source file is unavailable: {item['path']}")
        kwargs = {key: item[key] for key in ("source_id", "source_url", "retrieved_at")}
        if item["kind"] == "rule":
            rows, report = extract_pdf(path, effective_date=item.get("effective_date"), **kwargs)
        elif item["kind"] == "permit":
            rows, report = parse_permits(path, max_rows=item.get("max_rows"), **kwargs)
        else:
            raise ValueError("Source kind must be rule or permit")
        chunks.extend(rows)
        reports.append(report)
    write_corpus(data_dir / "corpus.jsonl", chunks)
    coverage = {"schema_version": "1.0", "sources": reports, "total_chunks": len(chunks),
                "corpus_sha256": hashlib.sha256((data_dir / "corpus.jsonl").read_bytes()).hexdigest(),
                "review_status": "unreviewed", "effective_date_policy": "metadata only; historical applicability not implemented"}
    atomic_json(data_dir / "coverage.json", coverage)
    return coverage
