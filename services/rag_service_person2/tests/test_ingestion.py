"""Synthetic extractor tests. None of this fixture prose is an LPC rule."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest

from landmarkers_rag.ingestion import _slices, chunk_pages, extract_pdf, parse_permits

META = {
    "source_id": "synthetic-test",
    "source_url": "https://example.org/synthetic-test.pdf",
    "source_sha256": "a" * 64,
    "retrieved_at": "2026-10-10T12:00:00Z",
    "is_fixture": True,
}


def csv_args(path: Path) -> dict:
    return dict(csv_path=path, source_id="synthetic-csv", source_url="https://example.org/synthetic.csv", retrieved_at="2026-10-10T12:00:00Z")


def test_sections_continue_across_physical_pages_and_do_not_cross_boundaries():
    pages = [
        "Synthetic introductory text, not a rule.\n§ 2-11 SYNTHETIC ALPHA\nFirst synthetic paragraph.",
        "§2-11 57\nSecond synthetic paragraph.\n§ 2-12 SYNTHETIC BETA\nA different synthetic paragraph.",
    ]
    chunks, report = chunk_pages(pages, **META)
    assert len(chunks) == 2
    alpha, beta = chunks
    assert (alpha.section, alpha.page_start, alpha.page_end) == ("2-11", 1, 2)
    assert "Second synthetic" in alpha.text
    assert "BETA" not in alpha.text
    assert "§2-11 57" not in alpha.text
    assert (beta.section, beta.page_start, beta.page_end) == ("2-12", 2, 2)
    assert report["ignored_preamble_pages"] == [1]
    assert report["ignored_preamble_characters"] > 0
    assert all(chunk.is_fixture for chunk in chunks)


def test_toc_continuation_blank_pages_and_preamble_are_reported():
    pages = [
        "TABLE OF CONTENTS\n§ 2-11 SYNTHETIC ALPHA ..... 3",
        "§ 2-12 SYNTHETIC BETA ..... 4\n§ 2-13 SYNTHETIC GAMMA ..... 5",
        "",
        "Synthetic preamble.\n§ 2-11 SYNTHETIC ALPHA\nSynthetic body for testing only.",
    ]
    chunks, report = chunk_pages(pages, **META)
    assert report["toc_pages"] == [1, 2]
    assert report["blank_pages"] == [3]
    assert chunks[0].page_start == chunks[0].page_end == 4
    assert "....." not in chunks[0].text
    assert report["manual_review_required"] is True


def test_inline_citations_do_not_become_headings():
    chunks, _ = chunk_pages([
        "§ 2-11 SYNTHETIC ALPHA\nSynthetic prose mentions § 2-12 without starting a section.\n§ 2-13(b) in this synthetic wrapped reference is body text."
    ], **META)
    assert len(chunks) == 1
    assert chunks[0].section == "2-11"
    assert "§ 2-12" in chunks[0].text
    assert "§ 2-13(b)" in chunks[0].text


def test_new_chapter_preamble_is_not_attached_to_previous_section():
    chunks, report = chunk_pages([
        "§ 2-11 SYNTHETIC ALPHA\nSynthetic alpha body.\nCHAPTER 3\nSynthetic new chapter preamble.\n§ 3-01 SYNTHETIC BETA\nSynthetic beta body."
    ], **META)
    assert len(chunks) == 2
    assert "new chapter preamble" not in chunks[0].text
    assert "new chapter preamble" not in chunks[1].text
    assert report["ignored_preamble_pages"] == [1]


def test_wrapped_uppercase_index_titles_are_not_rules():
    # Mirrors PDF line layout, using invented labels rather than legal text.
    pages = [
        "Landmarks Preservation\nCommission\nSubchapter B 7\nSUBCHAPTER B: SYNTHETIC\n\n"
        "§2-11 LONG SYNTHETIC INDEX TITLE\nCONTINUED ON NEXT LINE\n"
        "§2-12 SECOND SYNTHETIC TITLE\n§2-13 THIRD SYNTHETIC TITLE\n"
        "APPENDIX A: SYNTHETIC INDEX ENTRY\nCONTINUED ENTRY",
        "Landmarks Preservation\nCommission\n§2-11 9\n"
        "§2-11 LONG SYNTHETIC INDEX TITLE\nCONTINUED ON NEXT LINE.\n\n"
        "Actual synthetic body belongs to the section on page two.",
    ]
    chunks, report = chunk_pages(pages, **META)
    assert report["toc_pages"] == [1]
    assert len(chunks) == 1
    assert chunks[0].section_title == "LONG SYNTHETIC INDEX TITLE CONTINUED ON NEXT LINE."
    assert chunks[0].page_start == chunks[0].page_end == 2


def test_index_on_same_page_as_rule_does_not_create_title_only_chunks():
    pages = [
        "CHAPTER 2: SYNTHETIC CHAPTER\n\n"
        "§2-11 FIRST SYNTHETIC TITLE\nWRAPPED TITLE\n§2-12 SECOND SYNTHETIC TITLE\n\n"
        "§2-11 FIRST SYNTHETIC TITLE\nWRAPPED TITLE.\n\nSynthetic substantive text."
    ]
    chunks, report = chunk_pages(pages, **META)
    assert len(chunks) == 1
    assert report["toc_pages"] == []
    assert len(report["heading_only_sections"]) == 2


def test_intentionally_blank_page_with_running_headers_is_excluded():
    chunks, report = chunk_pages([
        "§2-11 SYNTHETIC TITLE.\nSynthetic body on the first page.",
        "Landmarks Preservation\nCommission\n§2-11 22\nThis page intentionally left blank",
        "§2-12 ANOTHER SYNTHETIC TITLE.\nSynthetic body on third page.",
    ], **META)
    assert report["blank_pages"] == [2]
    assert chunks[0].page_end == 1
    assert all("intentionally left blank" not in c.text for c in chunks)


def test_split_section_numbers_are_joined_and_decimal_citations_are_not_sections():
    chunks, _ = chunk_pages([
        "Commission Chapter 13 1\n§13\n-01 SYNTHETIC TITLE.\nSynthetic body references\n"
        "§28-112.2 of another synthetic example.\n§13\n-02 SECOND SYNTHETIC TITLE.\nAnother synthetic body."
    ], **META)
    assert [c.section for c in chunks] == ["13-01", "13-02"]
    assert "§28-112.2" in chunks[0].text
    assert "Commission Chapter" not in chunks[0].text


def test_long_sections_have_bounded_chunks_overlap_and_precise_pages():
    # A long first page ensures later pieces can be proved to belong to page 2.
    pages = ["§ 2-11 SYNTHETIC ALPHA\n" + "Alpha fixture text. " * 140,
             "Beta fixture text. " * 160]
    chunks, _ = chunk_pages(pages, **META)
    assert len(chunks) > 3
    assert all(len(chunk.text) <= 1600 for chunk in chunks)
    assert any(chunk.page_start == chunk.page_end == 1 for chunk in chunks)
    assert any(chunk.page_start == 1 and chunk.page_end == 2 for chunk in chunks)
    assert any(chunk.page_start == chunk.page_end == 2 for chunk in chunks)
    assert all(chunk.section == "2-11" for chunk in chunks)
    # Whitespace trimming can remove at most the boundary whitespace.
    assert chunks[0].text[-100:] in chunks[1].text[:180]


def _assert_slice_coverage(text, slices, size, *, whole_words):
    """Check observable bounds/coverage, independently of boundary selection."""
    covered = set()
    assert slices == sorted(set(slices))
    assert all(a[0] < b[0] for a, b in zip(slices, slices[1:]))
    for left, right in slices:
        assert 0 <= left < right <= len(text)
        assert right - left <= size
        assert not text[left].isspace() and not text[right - 1].isspace()
        covered.update(range(left, right))
        if whole_words:
            assert left == 0 or text[left - 1].isspace()
            assert right == len(text) or text[right].isspace()
    assert all(index in covered for index, char in enumerate(text) if not char.isspace())


@pytest.mark.parametrize("size,overlap", [(64, 0), (64, 1), (64, 31), (127, 62), (1600, 160)])
def test_overlap_never_starts_inside_normal_words_and_keeps_full_coverage(size, overlap):
    text = " ".join(
        f"{word}{index}" for index in range(50)
        for word in ("historic", "paragraph", "conjunction", "restoration", "façade")
    )
    slices = _slices(text, size, overlap)
    assert len(slices) > 1
    _assert_slice_coverage(text, slices, size, whole_words=True)
    assert _slices(text, size, overlap) == slices
    # Verify original complete words survive, including words near overlaps.
    observed_words = {word for left, right in slices for word in text[left:right].split()}
    assert observed_words == set(text.split())


@pytest.mark.parametrize("separator", ["\t", "\u00a0", "\u2003", "\n"])
def test_unicode_words_and_whitespace_keep_complete_tokens(separator):
    words = ["façade", "café", "Đại", "re\u0301sume\u0301", "建築", "ångström"] * 20
    text = separator.join(words)
    slices = _slices(text, 64, 31)
    _assert_slice_coverage(text, slices, 64, whole_words=True)
    assert {word for left, right in slices for word in text[left:right].split()} == set(words)


def test_word_fitting_the_chunk_is_not_split_when_earlier_boundary_is_needed():
    word = "restoration" * 5  # 55 characters: fits inside a 64-character chunk.
    text = "short " + word + " next " + word + " final"
    slices = _slices(text, 64, 31)
    _assert_slice_coverage(text, slices, 64, whole_words=True)
    assert sum(word in text[left:right] for left, right in slices) >= 2


@pytest.mark.parametrize("overlap", [0, 1, 31])
def test_unbroken_overlong_token_uses_bounded_hard_splits_without_losing_text(overlap):
    text = "prefix " + "長" * 257 + " suffix " + "z" * 131
    slices = _slices(text, 64, overlap)
    _assert_slice_coverage(text, slices, 64, whole_words=False)
    assert len(slices) < len(text)  # Large overlap must still make progress.
    assert _slices(text, 64, overlap) == slices
    # Only overlong tokens are permitted to have an interior chunk boundary.
    token_spans = [(m.start(), m.end()) for m in re.finditer(r"\S+", text)]
    for left, right in slices:
        for boundary in (left, right):
            for token_start, token_end in token_spans:
                if token_start < boundary < token_end:
                    assert token_end - token_start > 64


def test_word_aligned_overlap_preserves_page_spans_and_versioned_ids():
    pages = ["§ 2-11 SYNTHETIC BOUNDARIES.\n" + " ".join(f"firstpage{i}" for i in range(25)),
             " ".join(f"secondpage{i}" for i in range(25))]
    section_text = "\n".join(pages)
    page_two_offset = len(pages[0]) + 1
    chunks, report = chunk_pages(pages, **META, chunk_size=128, chunk_overlap=63)
    offsets = []
    for chunk in chunks:
        left = section_text.index(chunk.text)
        right = left + len(chunk.text)
        offsets.append((left, right))
        assert chunk.page_start == (1 if left < page_two_offset else 2)
        assert chunk.page_end == (2 if right > page_two_offset else 1)
    _assert_slice_coverage(section_text, offsets, 128, whole_words=True)
    assert any(chunk.page_start == 1 and chunk.page_end == 2 for chunk in chunks)
    assert report["extractor_version"] == "title63-sections-v3"
    repeated, _ = chunk_pages(pages, **META, chunk_size=128, chunk_overlap=63)
    assert [c.chunk_id for c in chunks] == [c.chunk_id for c in repeated]


def test_ids_are_stable_and_bound_to_source_bytes_not_retrieval_time():
    pages = ["§ 2-11 SYNTHETIC ALPHA\nSynthetic body for identity testing."]
    first, _ = chunk_pages(pages, **META)
    second, _ = chunk_pages(pages, **{**META, "retrieved_at": "2026-10-11T12:00:00Z"})
    changed, _ = chunk_pages(pages, **{**META, "source_sha256": "b" * 64})
    assert first[0].chunk_id == second[0].chunk_id
    assert first[0].chunk_id != changed[0].chunk_id


@pytest.mark.parametrize("pages,match", [([], "no extractable text"), (["", " "], "no extractable text"), (["Synthetic preamble without a section."], "No substantive"), (["§ 2-11 SYNTHETIC HEADING ONLY"], "No substantive")])
def test_unsupported_or_empty_document_fails_clearly(pages, match):
    with pytest.raises(ValueError, match=match):
        chunk_pages(pages, **META)


def test_real_pdf_extraction_hashes_original_bytes_and_tracks_pages(tmp_path):
    from reportlab.pdfgen import canvas

    path = tmp_path / "synthetic.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.drawString(40, 750, "§ 2-11 SYNTHETIC EXTRACTOR FIXTURE")
    pdf.drawString(40, 730, "First synthetic paragraph; not a real legal rule.")
    pdf.showPage()
    pdf.drawString(40, 750, "Continuation of the synthetic fixture.")
    pdf.save()
    chunks, report = extract_pdf(path, "synthetic-pdf", "https://example.org/test.pdf", META["retrieved_at"])
    assert chunks[0].page_start == 1 and chunks[0].page_end == 2
    assert chunks[0].source_sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    assert report["pypdf_version"]


def test_image_only_pdf_is_not_silently_indexed(tmp_path):
    from pypdf import PdfWriter

    path = tmp_path / "blank.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(path)
    with pytest.raises(ValueError, match="no extractable text"):
        extract_pdf(path, "blank", "https://example.org/blank.pdf", META["retrieved_at"])


@pytest.mark.parametrize("headers", ["docket,worktypes,borough,lmnametype,issue_date", "DocketNumber,WorkTypes,Borough,LMNameType,IssueDate"])
def test_both_team_csv_header_conventions_without_fabricated_metadata(tmp_path, headers):
    path = tmp_path / "synthetic.csv"
    path.write_text(headers + "\n00017,Synthetic facade work,Queens,Synthetic landmark,2026-10-01\n", encoding="utf-8")
    chunks, report = parse_permits(**csv_args(path))
    assert len(chunks) == 1 and report["rows_examined"] == 1
    chunk = chunks[0]
    assert chunk.docket == "00017"  # Leading zeroes survive CSV ingestion.
    assert chunk.borough == "Queens"
    assert chunk.district is None  # LMNameType can name an individual landmark.
    assert chunk.decision_date is None  # Issue date is not a decision date.
    assert "Issue date: 2026-10-01" in chunk.text
    assert "Synthetic landmark" in chunk.text


def test_missing_values_are_not_made_up_and_metadata_only_rows_are_skipped(tmp_path):
    path = tmp_path / "synthetic.csv"
    path.write_text("docket,worktypes,borough\n,Synthetic work,\n42,,Queens\n", encoding="utf-8")
    chunks, report = parse_permits(**csv_args(path))
    assert len(chunks) == 1
    assert chunks[0].docket is None and chunks[0].borough is None
    assert "Docket:" not in chunks[0].text
    assert "nan" not in chunks[0].text
    assert report["rows_missing_docket"] == [1]
    assert report["rows_skipped_no_useful_text"] == [2]


def test_no_hidden_csv_limit_and_explicit_limit_is_reported(tmp_path):
    path = tmp_path / "synthetic.csv"
    path.write_text("docket,worktypes\n" + "1,Synthetic work\n" * 1002, encoding="utf-8")
    full, full_report = parse_permits(**csv_args(path))
    limited, limited_report = parse_permits(**csv_args(path), max_rows=2)
    assert len(full) == 1002 and not full_report["truncated"]
    assert len(limited) == 2 and limited_report["truncated"]
    assert len({chunk.chunk_id for chunk in full}) == 1002  # Duplicate rows retain identity.
    rerun, _ = parse_permits(**csv_args(path), max_rows=2)
    assert [c.chunk_id for c in limited] == [c.chunk_id for c in rerun]


def test_conflicting_csv_aliases_fail_instead_of_choosing_silently(tmp_path):
    path = tmp_path / "synthetic.csv"
    path.write_text("docket,DocketNumber,worktypes\n1,2,Synthetic work\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Conflicting"):
        parse_permits(**csv_args(path))


def test_ambiguous_dates_remain_raw_text_and_do_not_get_guessed(tmp_path):
    path = tmp_path / "synthetic.csv"
    path.write_text("docket,worktypes,DecisionDate\n1,Synthetic work,10/11/2026\n2,Synthetic work,2026-10-10T00:00:00\n", encoding="utf-8")
    chunks, report = parse_permits(**csv_args(path))
    assert chunks[0].decision_date is None
    assert "10/11/2026" in chunks[0].text
    assert chunks[1].decision_date == "2026-10-10"
    assert report["rows_unparsed_decision_date"] == [1]


@pytest.mark.parametrize("limit", [0, -1, True, 1.5])
def test_invalid_row_limit_fails(tmp_path, limit):
    with pytest.raises(ValueError, match="max_rows"):
        parse_permits(**csv_args(tmp_path / "unused.csv"), max_rows=limit)
