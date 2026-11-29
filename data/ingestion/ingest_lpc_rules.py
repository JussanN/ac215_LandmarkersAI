"""Download the official LPC Rules PDF into the GCS-backed RAG prefix."""

from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile

from .config import LPC_RULES_FILENAME, LPC_RULES_URL

GCS_MOUNT = Path(os.getenv("GCS_BUCKET_MOUNT", "/mnt/gcs_data"))
GCS_DATA_PREFIX = os.getenv("GCS_DATA_PREFIX", "datasets")
RULES_DIRECTORY = GCS_MOUNT / GCS_DATA_PREFIX / "rag" / "lpc_rules"
RULES_OUTPUT = RULES_DIRECTORY / LPC_RULES_FILENAME
RETRIES = 3
CHUNK_SIZE = 1024 * 1024
USER_AGENT = "Mozilla/5.0 (compatible; LandmarkersAI/1.0)"
ACCEPT_HEADER = "Accept: application/pdf,application/octet-stream;q=0.9,*/*;q=0.8"


def download_rules(output: Path = RULES_OUTPUT) -> tuple[int, str]:
    """Download, validate, and atomically publish the LPC rules PDF.

    A failed fetch or invalid response never replaces the prior GCS object.
    """
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(dir=output.parent, suffix=".tmp", delete=False) as file:
            temporary = Path(file.name)

        # NYC.gov rejects Python requests from some container networks. The
        # runner already installs curl, whose browser-compatible TLS client is
        # accepted by the public LPC download endpoint.
        subprocess.run(
            [
                "curl",
                "--fail",
                "--location",
                "--silent",
                "--show-error",
                "--retry",
                str(RETRIES - 1),
                "--retry-all-errors",
                "--connect-timeout",
                "20",
                "--max-time",
                "180",
                "--user-agent",
                USER_AGENT,
                "--header",
                ACCEPT_HEADER,
                "--output",
                str(temporary),
                LPC_RULES_URL,
            ],
            check=True,
        )
        first_chunk = temporary.read_bytes()[:5]
        size = temporary.stat().st_size
        if not first_chunk.startswith(b"%PDF-"):
            raise ValueError("LPC Rules source did not return a PDF")
        if size == 0:
            raise ValueError("LPC Rules PDF is empty")
        digest = hashlib.sha256()
        with temporary.open("rb") as source:
            for chunk in iter(lambda: source.read(CHUNK_SIZE), b""):
                digest.update(chunk)
        temporary.replace(output)
        return size, digest.hexdigest()
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    raise AssertionError("unreachable")


def main() -> None:
    """Publish the latest official LPC Rules PDF to the mounted GCS bucket."""
    size, sha256 = download_rules()
    bucket = os.getenv("GCS_BUCKET_NAME", "<mounted bucket>")
    print(
        f"LPC Rules: bytes={size:,}, sha256={sha256}, " f"output=gs://{bucket}/rag/lpc_rules/{LPC_RULES_FILENAME}",
        flush=True,
    )


if __name__ == "__main__":
    main()
