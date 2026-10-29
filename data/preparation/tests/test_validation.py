"""Focused tests for the shared-data release contract."""

import csv
import tempfile
import unittest
from pathlib import Path

from data.preparation.validation import DataValidationError, SharedDataPaths, validate_shared_data


RAW_PERMIT_COLUMNS = ["received_date", "address", "block", "lot", "borough"]
RAW_BUILDING_COLUMNS = ["block", "lot", "borough"]
PREPARED_PERMIT_COLUMNS = RAW_PERMIT_COLUMNS + [
    "docket", "received_date_parsed", "received_date_parse_status",
    "issue_date_parsed", "issue_date_parse_status", "borough_status", "block_status",
    "review_type", "review_type_mapping_status", "assigned_labels", "normalization_cohort",
]
PREPARED_BUILDING_COLUMNS = RAW_BUILDING_COLUMNS + [
    "borough_normalized", "block_normalized", "lot_normalized", "borough_status",
    "block_status", "lot_status", "designation_parse_status",
]


def write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


class SharedDataValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        self.paths = SharedDataPaths(
            raw_permits=root / "raw_permits.csv",
            raw_buildings=root / "raw_buildings.csv",
            prepared_permits=root / "prepared_permits.csv",
            prepared_buildings=root / "prepared_buildings.csv",
            rules_pdf=root / "rules.pdf",
        )
        write_csv(self.paths.raw_permits, RAW_PERMIT_COLUMNS, [{
            "received_date": "2024-01-02", "address": "1 Main St", "block": "1",
            "lot": "2", "borough": "MN",
        }])
        write_csv(self.paths.raw_buildings, RAW_BUILDING_COLUMNS, [{
            "block": "1", "lot": "2", "borough": "MN",
        }])
        write_csv(self.paths.prepared_permits, PREPARED_PERMIT_COLUMNS, [{
            "received_date": "2024-01-02", "address": "1 Main St", "block": "1",
            "lot": "2", "borough": "MN", "docket": "LP-1",
            "received_date_parsed": "2024-01-02", "received_date_parse_status": "VALID",
            "issue_date_parsed": "2024-01-04", "issue_date_parse_status": "VALID",
            "borough_status": "VALID", "block_status": "VALID", "review_type": "STAFF",
            "review_type_mapping_status": "APPROVED", "assigned_labels": "WINDOWS",
            "normalization_cohort": "DEVELOPMENT",
        }])
        write_csv(self.paths.prepared_buildings, PREPARED_BUILDING_COLUMNS, [{
            "block": "1", "lot": "2", "borough": "MN", "borough_normalized": "MANHATTAN",
            "block_normalized": "1", "lot_normalized": "2", "borough_status": "VALID",
            "block_status": "VALID", "lot_status": "VALID", "designation_parse_status": "PARSED",
        }])
        self.paths.rules_pdf.write_bytes(b"%PDF-1.4\nsmall test file")

    def tearDown(self) -> None:
        self.directory.cleanup()

    def test_accepts_complete_candidate_and_reports_duplicate_identifiers(self) -> None:
        report = validate_shared_data(self.paths)

        self.assertEqual(report["prepared_permits"]["rows"], 1)
        self.assertEqual(report["prepared_permits"]["duplicate_identifiers"], 0)
        self.assertGreater(report["rules_pdf"]["bytes"], 0)

    def test_rejects_missing_contract_column(self) -> None:
        write_csv(self.paths.raw_permits, RAW_PERMIT_COLUMNS[:-1], [{
            "received_date": "2024-01-02", "address": "1 Main St", "block": "1", "lot": "2",
        }])

        with self.assertRaisesRegex(DataValidationError, "borough"):
            validate_shared_data(self.paths)

    def test_rejects_invalid_normalized_date(self) -> None:
        rows = [{
            "received_date": "2024-01-02", "address": "1 Main St", "block": "1",
            "lot": "2", "borough": "MN", "docket": "LP-1",
            "received_date_parsed": "not-a-date", "received_date_parse_status": "VALID",
            "issue_date_parsed": "2024-01-04", "issue_date_parse_status": "VALID",
            "borough_status": "VALID", "block_status": "VALID", "review_type": "STAFF",
            "review_type_mapping_status": "APPROVED", "assigned_labels": "WINDOWS",
            "normalization_cohort": "DEVELOPMENT",
        }]
        write_csv(self.paths.prepared_permits, PREPARED_PERMIT_COLUMNS, rows)

        with self.assertRaisesRegex(DataValidationError, "received_date_parsed"):
            validate_shared_data(self.paths)

    def test_rejects_row_count_mismatch_and_non_pdf_rules_source(self) -> None:
        write_csv(self.paths.prepared_buildings, PREPARED_BUILDING_COLUMNS, [
            {"block": "1", "lot": "2", "borough": "MN", "borough_normalized": "MANHATTAN",
             "block_normalized": "1", "lot_normalized": "2", "borough_status": "VALID",
             "block_status": "VALID", "lot_status": "VALID", "designation_parse_status": "PARSED"},
            {"block": "3", "lot": "4", "borough": "MN", "borough_normalized": "MANHATTAN",
             "block_normalized": "3", "lot_normalized": "4", "borough_status": "VALID",
             "block_status": "VALID", "lot_status": "VALID", "designation_parse_status": "PARSED"},
        ])

        with self.assertRaisesRegex(DataValidationError, "row count"):
            validate_shared_data(self.paths)

        write_csv(self.paths.prepared_buildings, PREPARED_BUILDING_COLUMNS, [{
            "block": "1", "lot": "2", "borough": "MN", "borough_normalized": "MANHATTAN",
            "block_normalized": "1", "lot_normalized": "2", "borough_status": "VALID",
            "block_status": "VALID", "lot_status": "VALID", "designation_parse_status": "PARSED",
        }])
        self.paths.rules_pdf.write_text("not a PDF")
        with self.assertRaisesRegex(DataValidationError, "not a non-empty PDF"):
            validate_shared_data(self.paths)


if __name__ == "__main__":
    unittest.main()
