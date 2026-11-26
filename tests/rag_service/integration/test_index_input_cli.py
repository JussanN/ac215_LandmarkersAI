"""Run the index CLI's source validation against a real, tiny CSV and PDF."""

import hashlib
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from src import rag_index


def write_rules_pdf(path):
    writer = PdfWriter()
    page = writer.add_blank_page(width=240, height=100)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page["/Resources"][NameObject("/Font")] = DictionaryObject({NameObject("/F1"): font})
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 12 Tf 10 60 Td (Fixture rule.) Tj ET")
    page.replace_contents(content)
    writer.write(path)


class IndexInputCliTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.permits = self.root / rag_index.CSV_NAME
        self.permits.write_text(
            "docket,address,WorkTypes,LMNameType,Borough,regulation_type\n"
            "A-123,12 Test St,Window,Historic district,Manhattan,Permit\n",
            encoding="utf-8",
        )
        self.rules = self.root / rag_index.PDF_NAME
        write_rules_pdf(self.rules)
        self.permits_md5 = hashlib.md5(self.permits.read_bytes()).hexdigest()
        self.rules_md5 = hashlib.md5(self.rules.read_bytes()).hexdigest()

    def run_cli(self, command, *options):
        args = [
            "rag_index",
            command,
            "--input-dir",
            str(self.root),
            "--expected-permits-md5",
            self.permits_md5,
            "--expected-rules-md5",
            self.rules_md5,
            *options,
        ]
        with patch.object(sys, "argv", args):
            rag_index.main()

    def test_validates_both_sources_and_reports_measured_metadata(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.run_cli("validate-inputs")
        output = json.loads(stdout.getvalue())
        self.assertEqual(output["status"], "valid")
        permits, rules = output["inputs"]["permits"], output["inputs"]["rules"]
        self.assertEqual(permits["rows"], 1)
        self.assertEqual(permits["sha256"], hashlib.sha256(self.permits.read_bytes()).hexdigest())
        self.assertEqual(rules["pages"], 1)
        self.assertEqual(rules["text_characters"], len("Fixture rule."))

    def test_build_rejects_changed_source_before_creating_an_index(self):
        with self.permits.open("a", encoding="utf-8") as stream:
            stream.write("B-234,3 Sample St,Door,Landmark,Brooklyn,Permit\n")
        stderr, stdout = io.StringIO(), io.StringIO()
        with TemporaryDirectory() as temporary:
            target = Path(temporary) / "index"
            with (
                patch.dict(os.environ, {"CHROMA_SERVER_HOST": ""}),
                redirect_stderr(stderr),
                redirect_stdout(stdout),
                self.assertRaises(SystemExit) as error,
            ):
                self.run_cli(
                    "build",
                    "--output-dir",
                    str(target),
                    "--source-kind",
                    "dvc",
                    "--source-revision",
                    "f" * 40,
                    "--data-version",
                    "fixture-v1",
                )
            self.assertFalse(target.exists())
        self.assertEqual(error.exception.code, 1)
        self.assertIn("permits MD5 does not match", stderr.getvalue())
        self.assertEqual(stdout.getvalue(), "")
