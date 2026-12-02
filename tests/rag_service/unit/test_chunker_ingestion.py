"""Exercise permit batching and rule chunking with an offline Chroma writer."""

from unittest.mock import Mock

from src import chunker


def test_permit_csv_keeps_rows_aligned_across_batches(tmp_path, monkeypatch):
    csv_path = tmp_path / "permits.csv"
    csv_path.write_text(
        "docket,address,worktypes,lmnametype,borough,regulation_type\n"
        'A1,10 Test St,"Door, sash",Test District,Manhattan,STAFF\n'
        "A2,20 Test St,Window,Test District,Queens,HEARING\n"
        "A3,30 Test St,Canopy,Test District,Bronx,STAFF\n"
        "A4,40 Test St,Roof,Test District,Brooklyn,STAFF\n",
        encoding="utf-8-sig",
    )
    collection = Mock(spec=["upsert"])
    monkeypatch.setattr(chunker, "get_chroma_collection", lambda: collection)

    chunker.ingest_permit_csv(csv_path, max_rows=3, batch_size=2)

    batches = [call.kwargs for call in collection.upsert.call_args_list]
    assert [batch["ids"] for batch in batches] == [
        ["permit_0", "permit_1"],
        ["permit_2"],
    ]
    expected = [
        ("A1", "10 Test St", "Door, sash", "Manhattan", "STAFF"),
        ("A2", "20 Test St", "Window", "Queens", "HEARING"),
        ("A3", "30 Test St", "Canopy", "Bronx", "STAFF"),
    ]
    for batch in batches:
        for record_id, document, meta in zip(batch["ids"], batch["documents"], batch["metadatas"], strict=True):
            row = int(record_id.removeprefix("permit_"))
            docket, address, work, borough, result = expected[row]
            assert meta == {
                "type": "permit",
                "docket": docket,
                "address": address,
                "work_types": work,
                "district": "Test District",
                "borough": borough,
                "regulation_type": result,
            }
            assert f"Docket Number: {docket}" in document.splitlines()
            assert f"Work Type: {work}" in document.splitlines()


def test_rule_chunks_keep_source_and_document_order(tmp_path, monkeypatch):
    pdf_path = tmp_path / "test-rules.pdf"
    paragraphs = ["Repair historic sash. " * 15, "Retain wood doors. " * 16]
    read_pdf = Mock(return_value="\n\n".join(paragraphs))
    collection = Mock(spec=["upsert"])
    monkeypatch.setattr(chunker, "extract_text_from_pdf", read_pdf)
    monkeypatch.setattr(chunker, "get_chroma_collection", lambda: collection)

    chunker.ingest_title63_rules(pdf_path)

    read_pdf.assert_called_once_with(pdf_path)
    collection.upsert.assert_called_once_with(
        ids=["rule_0", "rule_1"],
        documents=[paragraph.strip() for paragraph in paragraphs],
        metadatas=[{"type": "rule", "source": pdf_path.name}] * 2,
    )
