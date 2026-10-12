"""Write one atomic, owner-readable JSON trace per request.

Full traces can contain user/property data and source excerpts. The API decides
whether to supply full bodies or metadata only. Credentials and raw exception
objects do not belong in either mode; a small defensive redactor is included.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any
from uuid import uuid4


_SECRET_KEYS = {
    "api_key", "apikey", "google_api_key", "gemini_api_key", "authorization",
    "password", "client_secret", "access_token", "refresh_token", "id_token",
    "cookie", "set_cookie", "credentials", "private_key", "environ", "environment",
}
_EXCEPTION_KEYS = {"exception", "exception_message", "traceback", "stack_trace", "raw_error"}
_GOOGLE_KEY = re.compile(r"AIza[A-Za-z0-9_-]{35}")
_BEARER = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]+=*", re.IGNORECASE)


def _safe(value: Any, *, in_error: bool = False) -> Any:
    if isinstance(value, BaseException):
        return "<exception omitted>"
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            label = str(key)
            normal = label.lower().replace("-", "_")
            if normal in _SECRET_KEYS or normal in _EXCEPTION_KEYS:
                cleaned[label] = "<redacted>"
            elif in_error and normal in {"message", "detail", "details"}:
                cleaned[label] = "<error detail omitted>"
            else:
                cleaned[label] = _safe(item, in_error=normal in {"error", "errors"})
        return cleaned
    if isinstance(value, (list, tuple)):
        return [_safe(item, in_error=in_error) for item in value]
    if isinstance(value, str):
        if in_error:
            return "<error detail omitted>"
        return _BEARER.sub("Bearer <redacted>", _GOOGLE_KEY.sub("<redacted>", value))
    if value is None or isinstance(value, (int, float, bool)):
        return value
    # Unknown objects can contain provider requests, credentials or exception text.
    # Require callers to convert their approved payload to ordinary JSON objects.
    raise TypeError("Trace values must be JSON-compatible primitives.")


def write_trace(directory: Path, trace: dict) -> Path:
    """Write without truncating an existing trace, then atomically expose the file.

    trace_id is preserved in the body (or generated if missing). The independent
    UUID filename suffix prevents overwrites and path traversal even if a caller
    passes a malformed trace_id. Files are mode 0600 on POSIX.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    payload = dict(trace)
    payload.setdefault("trace_id", uuid4().hex)
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(payload["trace_id"]))[:80] or "request"
    target = directory / f"{safe_id}_{uuid4().hex}.json"
    encoded = json.dumps(_safe(payload), ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    fd, temporary = tempfile.mkstemp(dir=directory, prefix=".trace_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return target
