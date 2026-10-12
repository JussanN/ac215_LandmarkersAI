"""Deterministic local PDF/CSV extraction with auditable source provenance.

PDF pages use 1-based physical page numbers. This is a text extractor, not OCR
or a determination that a rule is current/applicable. Review the coverage report
and the original PDF, especially tables and any skipped pages, before indexing.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .schemas import Chunk

EXTRACTOR_VERSION = "title63-sections-v3"
SECTION_RE = re.compile(r"^\s*(?:§\s*|Section\s+)(\d{1,2})\s*[-‐‑–]\s*(\d{1,3}[a-z]?)\b\s*(.*)$", re.IGNORECASE)
CHAPTER_RE = re.compile(r"^\s*(?:CHAPTER\s+\d+|SUBCHAPTER\s+[A-Z])(?:\s*:|\s*$)", re.IGNORECASE)
_MISSING = {"", "nan", "n/a", "null", "none"}


def _running_header(line: str) -> bool:
    if re.fullmatch(r"\d+|Landmarks Preservation|Commission(?:\s+Chapter\s+\d+\s+\d+)?|(?:Chapter|Subchapter)\s+[A-Z0-9]+\s+\d+", line):
        return True
    match = SECTION_RE.match(line)
    return bool(match and match.group(3).strip().isdigit())


def _prepared_lines(text: str) -> list[str]:
    """Rejoin observed line-wrap artifacts without inventing missing words.

    The official PDF wraps some section numbers as ``§13`` / ``-01 ...``
    and uppercase titles over several lines. Rejoining titles also prevents
    chapter indexes from looking like sections with substantive body text.
    """
    raw = [line.strip() for line in text.splitlines()]
    number_joined: list[str] = []
    index = 0
    while index < len(raw):
        line = raw[index]
        if re.fullmatch(r"§\s*\d{1,2}", line) and index + 1 < len(raw) and re.match(r"^[-‐‑–]\s*\d{1,3}\b", raw[index + 1]):
            line += raw[index + 1]
            index += 1
        number_joined.append(line)
        index += 1
    joined: list[str] = []
    index = 0
    while index < len(number_joined):
        line = number_joined[index]
        match = SECTION_RE.match(line)
        if match and match.group(3).isupper() and not _running_header(line):
            continuations = 0
            while index + 1 < len(number_joined) and not line.endswith(".") and continuations < 4:
                following = number_joined[index + 1]
                if (not following or not following.isupper() or SECTION_RE.match(following)
                        or re.match(r"^(?:CHAPTER|SUBCHAPTER|APPENDIX)\b|^\(", following)
                        or len(line) + len(following) > 400):
                    break
                line += " " + following
                index += 1
                continuations += 1
        if line and not _running_header(line):
            joined.append(line)
        index += 1
    return joined


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _identity(prefix: str, *values: Any) -> str:
    payload = json.dumps(values, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return prefix + "_" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def _is_toc(text: str) -> bool:
    """Conservative page heuristic; all excluded page numbers are reported."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if any(re.fullmatch(r"(?:table\s+of\s+)?contents", line, re.IGNORECASE) for line in lines):
        return True
    headings = [line for line in lines if SECTION_RE.match(line)]
    if len(headings) >= 2 and sum(bool(re.search(r"\.{4,}\s*\d+\s*$", line)) for line in lines) >= 2:
        return True
    # Chapter front matter sometimes lists uppercase section titles without dots.
    # Mixed-case substantive prose makes this test fail rather than being dropped.
    other = " ".join(line for line in lines if not SECTION_RE.match(line) and not line.isdigit())
    letters = "".join(char for char in text if char.isalpha())
    uppercase_fraction = sum(char.isupper() for char in letters) / max(1, len(letters))
    return len(headings) >= 3 and (not other or other.isupper()) and uppercase_fraction > 0.9


def _slices(text: str, size: int, overlap: int) -> list[tuple[int, int]]:
    """Return bounded offsets, keeping normal whitespace-delimited words whole.

    ``overlap`` is a target: move its start back to a word boundary when this
    still advances, or forward when repeating the first word would stall. The
    exact source offsets preserve page attribution and all non-whitespace text.
    A token longer than ``size`` necessarily uses a hard character split; this
    also applies to languages/source artifacts without whitespace separators.
    """
    pieces: list[tuple[int, int]] = []
    start = 0
    while start < len(text):
        while start < len(text) and text[start].isspace():
            start += 1
        if start == len(text):
            break
        end = min(start + size, len(text))
        if end < len(text):
            # Prefer the last available whitespace, including Unicode spaces.
            # Searching the whole window avoids splitting an ordinary word
            # just because its preceding space falls in the first half.
            boundary = next((pos for pos in range(end - 1, start, -1) if text[pos].isspace()), -1)
            if boundary > start:
                end = boundary
        left, right = start, end
        while left < right and text[left].isspace():
            left += 1
        while right > left and text[right - 1].isspace():
            right -= 1
        if left < right:
            pieces.append((left, right))
        if end == len(text):
            break
        next_start = max(start + 1, end - overlap)
        if not text[next_start].isspace() and not text[next_start - 1].isspace():
            word_start = next_start
            while word_start > start and not text[word_start - 1].isspace():
                word_start -= 1
            if word_start > start:
                next_start = word_start
            else:
                # Keeping the same first word would prevent progress. Reduce
                # overlap to the next boundary, unless this is a hard-split
                # overlong token with no safe boundary inside the chunk.
                word_end = next_start
                while word_end < end and not text[word_end].isspace():
                    word_end += 1
                if text[word_end].isspace():
                    next_start = word_end
        start = next_start
    return pieces


def chunk_pages(
    pages: list[str], *, source_id: str, source_url: str,
    source_sha256: str, retrieved_at: str, effective_date: str | None = None,
    is_fixture: bool = False, chunk_size: int = 1600, chunk_overlap: int = 160,
) -> tuple[list[Chunk], dict[str, Any]]:
    """Extract sections across pages, then split *within* each section.

    ``source_sha256`` must identify the original PDF bytes (synthetic tests may
    supply a digest of fixture text). A page with no text is reported; an entirely
    image-only/empty document fails. Heading-free preamble is never given a
    guessed section. Repeated numeric running headers do not open new sections.
    """
    if not source_id.strip() or not source_url.strip():
        raise ValueError("source_id and source_url are required provenance")
    if not re.fullmatch(r"[0-9a-f]{64}", source_sha256):
        raise ValueError("source_sha256 must be a lowercase SHA-256 digest")
    if not isinstance(chunk_size, int) or isinstance(chunk_size, bool) or chunk_size < 64:
        raise ValueError("chunk_size must be an integer of at least 64")
    if not isinstance(chunk_overlap, int) or isinstance(chunk_overlap, bool) or not 0 <= chunk_overlap < chunk_size // 2:
        raise ValueError("chunk_overlap must be nonnegative and less than half chunk_size")
    if not pages or not any(page.strip() for page in pages):
        raise ValueError("PDF has no extractable text; use a reviewed OCR source before ingestion")

    report: dict[str, Any] = {
        "extractor_version": EXTRACTOR_VERSION, "source_id": source_id,
        "source_sha256": source_sha256, "pages_total": len(pages),
        "toc_pages": [], "blank_pages": [], "ignored_preamble_pages": [],
        "ignored_preamble_characters": 0, "heading_only_sections": [],
        "manual_review_required": True, "warnings": [],
    }
    # A section occurrence is a sequence of (page number, text, is_heading).
    sections: list[tuple[str, str | None, list[tuple[int, str, bool]]]] = []
    current_section: str | None = None
    current_title: str | None = None
    current_lines: list[tuple[int, str, bool]] = []

    def flush() -> None:
        nonlocal current_lines
        if current_section and current_lines:
            sections.append((current_section, current_title, current_lines))
        current_lines = []

    def ignore(page_number: int, line: str) -> None:
        if line.strip():
            if page_number not in report["ignored_preamble_pages"]:
                report["ignored_preamble_pages"].append(page_number)
            report["ignored_preamble_characters"] += len(line.strip())

    for page_number, raw in enumerate(pages, 1):
        lines = _prepared_lines(raw.replace("\x00", "").strip())
        text = "\n".join(lines)
        if not text or re.fullmatch(r"(?:this\s+)?page intentionally left blank\.?", text, re.IGNORECASE):
            report["blank_pages"].append(page_number)
            continue
        if _is_toc(text):
            report["toc_pages"].append(page_number)
            # Do not carry a prior section through unrelated chapter front matter.
            flush()
            current_section, current_title = None, None
            continue
        for line in lines:
            line = line.strip()
            if not line:
                continue
            if CHAPTER_RE.match(line):
                flush()
                current_section, current_title = None, None
                ignore(page_number, line)
                continue
            match = SECTION_RE.match(line)
            # A wrapped cross-reference such as '§ 2-11(b)' is body prose,
            # not a new major-section heading. Preserve it under the active
            # section instead of assigning a misleading citation.
            if match and re.match(r"^(?:\(|\.\d|of\b|and\b|or\b|through\b|shall\b|must\b|is\b|are\b|applies\b)", match.group(3).strip(), re.IGNORECASE):
                match = None
            if match:
                section = f"{match.group(1)}-{match.group(2)}"
                title = match.group(3).strip()
                # The official PDF uses running headers such as '§2-14 57'.
                if title.isdigit():
                    continue
                if current_section == section and current_title == (title or None):
                    continue
                flush()
                current_section, current_title = section, title or None
                current_lines.append((page_number, line, True))
                continue
            if re.fullmatch(r"\d+|Landmarks Preservation|Commission", line):
                continue
            if current_section is None:
                ignore(page_number, line)
            else:
                current_lines.append((page_number, line, False))
    flush()

    chunks: list[Chunk] = []
    for occurrence, (section, title, lines) in enumerate(sections):
        if not any(not is_heading and any(c.isalpha() for c in line) for _, line, is_heading in lines):
            report["heading_only_sections"].append({"section": section, "page": lines[0][0]})
            continue
        text_parts: list[str] = []
        spans: list[tuple[int, int, int]] = []
        offset = 0
        for page_number, line, _ in lines:
            if text_parts:
                offset += 1
            spans.append((offset, offset + len(line), page_number))
            text_parts.append(line)
            offset += len(line)
        section_text = "\n".join(text_parts)
        for start, end in _slices(section_text, chunk_size, chunk_overlap):
            chunk_text = section_text[start:end]
            covered_pages = [page for left, right, page in spans if left < end and right > start]
            chunks.append(Chunk(
                chunk_id=_identity("rule", EXTRACTOR_VERSION, source_id, source_sha256, section, occurrence, start, end, chunk_text),
                kind="rule", text=chunk_text, source_id=source_id, source_url=source_url,
                source_sha256=source_sha256, retrieved_at=retrieved_at,
                section=section, section_title=title,
                page_start=min(covered_pages), page_end=max(covered_pages),
                effective_date=effective_date, is_fixture=is_fixture,
            ))
    if not chunks:
        raise ValueError("No substantive section-anchored text extracted; inspect PDF text, heading format, and TOC coverage")
    report.update({"chunks": len(chunks), "sections": sorted({chunk.section for chunk in chunks}), "chunk_size": chunk_size, "chunk_overlap": chunk_overlap})
    if report["blank_pages"]:
        report["warnings"].append("Blank/textless pages were skipped; inspect them for scanned text or figures. OCR is not performed.")
    report["warnings"].append("Spot-check section headings, tables, footnotes, TOC exclusions, and physical PDF page citations against the source.")
    if effective_date is None:
        report["warnings"].append("No effective date was supplied; the extractor does not infer current legal status from PDF text.")
    return chunks, report


def extract_pdf(
    pdf_path: Path, source_id: str, source_url: str, retrieved_at: str,
    effective_date: str | None = None,
) -> tuple[list[Chunk], dict[str, Any]]:
    """Read a local, text-based PDF without downloading or modifying it."""
    import pypdf

    pdf_path = Path(pdf_path)
    source_bytes = pdf_path.read_bytes()
    reader = pypdf.PdfReader(io.BytesIO(source_bytes))
    if reader.is_encrypted:
        raise ValueError("Encrypted PDFs are unsupported; provide an authorized readable copy")
    pages = [page.extract_text() or "" for page in reader.pages]
    chunks, report = chunk_pages(
        pages, source_id=source_id, source_url=source_url,
        source_sha256=hashlib.sha256(source_bytes).hexdigest(), retrieved_at=retrieved_at,
        effective_date=effective_date,
    )
    report["pypdf_version"] = pypdf.__version__
    report["source_file"] = pdf_path.name
    return chunks, report


# Explicit aliases observed in the team's raw and PascalCase CSV consumers.
# LMNameType is deliberately not turned into an unqualified district filter;
# issue_date is deliberately not relabelled as a decision date.
PERMIT_ALIASES: dict[str, tuple[str, ...]] = {
    "docket": ("docket", "DocketNumber", "Docket"),
    "worktypes": ("worktypes", "WorkTypes", "work_types"),
    "description": ("description", "Description"),
    "address": ("address", "Address"),
    "borough": ("borough", "Borough"),
    "lmnametype": ("lmnametype", "LMNameType"),
    "district": ("district", "District", "historic_district", "HistoricDistrict"),
    "regulation_type": ("regulation_type", "RegulationType"),
    "received_date": ("received_date", "ReceivedDate"),
    "issue_date": ("issue_date", "IssueDate"),
    "decision_date": ("decision_date", "DecisionDate"),
}
_PERMIT_LABELS = {
    "docket": "Docket", "worktypes": "Work types (raw)", "description": "Description",
    "address": "Address", "borough": "Borough", "lmnametype": "Landmark / district (source field)",
    "district": "District", "regulation_type": "Regulation type (raw)",
    "received_date": "Received date", "issue_date": "Issue date", "decision_date": "Decision date",
}


def _value(row: dict[str, Any], aliases: tuple[str, ...]) -> str | None:
    values = [str(row[key]).strip() for key in aliases if row.get(key) is not None]
    values = [value for value in values if value.casefold() not in _MISSING]
    if len(set(values)) > 1:
        raise ValueError(f"Conflicting nonempty CSV aliases: {', '.join(aliases)}")
    return values[0] if values else None


def _iso_date(value: str | None) -> str | None:
    """Normalize unambiguous ISO source dates only; preserve raw text elsewhere."""
    if value is None:
        return None
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return date.fromisoformat(value).isoformat()
        if re.match(r"^\d{4}-\d{2}-\d{2}T", value):
            return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        pass
    return None


def parse_permits(
    csv_path: Path, source_id: str, source_url: str, retrieved_at: str,
    max_rows: int | None = None,
) -> tuple[list[Chunk], dict[str, Any]]:
    """Read historical permit records, retaining raw values and missingness.

    There is no default row cap. ``max_rows`` limits source records examined,
    not records accepted, and the report explicitly marks truncation. Only
    whitelisted non-contact fields enter documents; empty fields are omitted.
    Historical records are context, not authoritative rules or approval labels.
    """
    if max_rows is not None and (isinstance(max_rows, bool) or not isinstance(max_rows, int) or max_rows <= 0):
        raise ValueError("max_rows must be a positive integer or None")
    if not source_id.strip() or not source_url.strip():
        raise ValueError("source_id and source_url are required provenance")
    csv_path = Path(csv_path)
    digest = _hash_file(csv_path)
    report: dict[str, Any] = {
        "extractor_version": "permits-csv-v1", "source_id": source_id,
        "source_sha256": digest, "source_file": csv_path.name,
        "rows_examined": 0, "rows_skipped_no_useful_text": [],
        "rows_missing_docket": [], "max_rows": max_rows, "truncated": False,
        "rows_unparsed_decision_date": [],
        "warnings": ["Historical permit records are contextual examples, not binding rules or validated approval/denial labels."],
    }
    chunks: list[Chunk] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = reader.fieldnames
        if not headers:
            raise ValueError("Permit CSV is empty or has no header")
        if len(headers) != len(set(headers)):
            raise ValueError("Permit CSV contains duplicate column names")
        useful_fields = ("worktypes", "description", "address", "lmnametype")
        if not any(set(PERMIT_ALIASES[field]) & set(headers) for field in useful_fields):
            raise ValueError("Permit CSV lacks recognized worktypes, description, address, or lmnametype columns")
        report["recognized_columns"] = {field: [alias for alias in aliases if alias in headers] for field, aliases in PERMIT_ALIASES.items() if any(alias in headers for alias in aliases)}
        for row_number, row in enumerate(reader, 1):
            if max_rows is not None and row_number > max_rows:
                report["truncated"] = True
                break
            report["rows_examined"] += 1
            if None in row:
                raise ValueError(f"Malformed permit CSV record {row_number}: extra fields beyond header")
            values = {field: _value(row, aliases) for field, aliases in PERMIT_ALIASES.items()}
            if not any(values[field] for field in useful_fields):
                report["rows_skipped_no_useful_text"].append(row_number)
                continue
            if values["docket"] is None:
                report["rows_missing_docket"].append(row_number)
            decision_date = _iso_date(values["decision_date"])
            if values["decision_date"] is not None and decision_date is None:
                report["rows_unparsed_decision_date"].append(row_number)
            text = "Historical LPC permit record (source values; outcome not inferred).\n" + "\n".join(
                f"{_PERMIT_LABELS[field]}: {value}" for field, value in values.items() if value is not None
            )
            chunks.append(Chunk(
                chunk_id=_identity("permit", "permits-csv-v1", source_id, digest, row_number, values),
                kind="permit", text=text, source_id=source_id, source_url=source_url,
                source_sha256=digest, retrieved_at=retrieved_at,
                docket=values["docket"], borough=values["borough"], district=values["district"],
                decision_date=decision_date,
            ))
    if _hash_file(csv_path) != digest:
        raise ValueError("Permit CSV changed during extraction; retry from an immutable source snapshot")
    report["chunks"] = len(chunks)
    if report["truncated"]:
        report["warnings"].append("An explicit max_rows limit produced a first-N subset, not a representative sample.")
    if report["rows_unparsed_decision_date"]:
        report["warnings"].append("Some decision dates were not valid unambiguous ISO dates; raw values remain in text and date metadata is unset.")
    if not chunks:
        raise ValueError("No permit records with useful text were found in the examined CSV rows")
    return chunks, report
