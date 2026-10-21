"""Synthetic fixtures exercise source integrity and false-success failures."""

import copy
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image
from pypdf import PdfWriter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from ingestion.inspect_pdf import (AUTHORIZED_ROOT, InspectionError, area_fraction,
                                   inspect_document, inspect_page, registered_source,
                                   render_previews, write_report)
from ingestion.report import render_html


class InspectionTests(unittest.TestCase):
    def setUp(self):
        fixture_root = Path(__file__).resolve().parents[2] / "tmp" / "ingestion-tests"
        fixture_root.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=fixture_root)
        if not Path(self.temp.name).resolve().is_relative_to(fixture_root.resolve()):
            raise RuntimeError("Test fixture directory escaped its workspace root.")
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "fixture.pdf"
        drawing = canvas.Canvas(str(self.path), pagesize=(600, 800))
        drawing.drawString(40, 740, "Physics Chemistry Biology NaCl CO Co: preserve original case.")
        for x in (40, 180, 320):
            drawing.line(x, 500, x, 620)
        for y in (500, 560, 620):
            drawing.line(40, y, 320, y)
        drawing.drawString(50, 590, "Quantity")
        drawing.drawString(190, 590, "Unit")
        drawing.drawString(50, 530, "Mass")
        drawing.drawString(190, 530, "kg")
        drawing.showPage()
        buffer = io.BytesIO()
        Image.new("RGB", (100, 100), "navy").save(buffer, format="PNG")
        buffer.seek(0)
        drawing.drawImage(ImageReader(buffer), 40, 180, width=520, height=500)
        drawing.drawString(40, 25, "Footer only, page 2")
        drawing.showPage()
        drawing.showPage()
        drawing.save()
        self.source = {"id": "fixture", "name": "fixture.pdf", "mime_type": "application/pdf",
                       "size_bytes": self.path.stat().st_size, "parent_ids": ["subject"],
                       "url": "https://drive.google.com/file/d/fixture/view"}
        self.manifest = {"scope": {"root_folder_id": AUTHORIZED_ROOT},
                         "subjects": [{"id": "subject", "files": [self.source]}]}

    def inspect(self):
        return inspect_document(self.path, self.source)

    def test_registered_source_rejects_wrong_root_parent_and_unknown_id(self):
        self.assertEqual(registered_source(self.manifest, "fixture")["id"], "fixture")
        with self.assertRaises(InspectionError):
            registered_source(self.manifest, "outside")
        for field in ("root", "parent"):
            bad = copy.deepcopy(self.manifest)
            if field == "root":
                bad["scope"]["root_folder_id"] = "outside"
            else:
                bad["subjects"][0]["files"][0]["parent_ids"] = ["outside"]
            with self.assertRaises(InspectionError):
                registered_source(bad, "fixture")

    def test_duplicate_identity_and_wrong_url_are_rejected(self):
        bad = copy.deepcopy(self.manifest)
        bad["subjects"][0]["files"].append(self.source)
        with self.assertRaises(InspectionError):
            registered_source(bad, "fixture")
        bad = copy.deepcopy(self.manifest)
        bad["subjects"][0]["files"][0]["url"] = "https://example.com/"
        with self.assertRaises(InspectionError):
            registered_source(bad, "fixture")

    def test_text_case_source_words_coordinates_and_tables_survive(self):
        page = self.inspect()["pages"][0]
        self.assertIn("Physics Chemistry Biology NaCl CO Co", page["native_text"])
        self.assertTrue(page["words"])
        self.assertTrue(page["characters"])
        self.assertEqual(len(page["words"][0]["bbox"]), 4)
        self.assertTrue(any("kg" in str(t.get("rows")) for t in page["tables"]))

    def test_image_page_with_footer_is_not_treated_as_ingested(self):
        page = self.inspect()["pages"][1]
        self.assertEqual(page["body_word_count"], 0)
        self.assertIn("sparse_body_text", page["flags"])
        self.assertIn("raster_regions_require_review", page["flags"])
        self.assertGreater(page["raster_coverage"], 0.5)
        self.assertFalse(page["eligible_for_answer_index"])

    def test_blank_page_is_accounted_and_never_autoapproved(self):
        report = self.inspect()
        self.assertEqual(report["summary"]["page_count"], 3)
        self.assertEqual(report["summary"]["accounted_pages"], 3)
        self.assertEqual(report["summary"]["eligible_pages"], 0)
        self.assertIn("sparse_body_text", report["pages"][2]["flags"])

    def test_page_failure_does_not_discard_successful_pages(self):
        def sometimes_fails(page, text):
            if page.page_number == 2:
                raise RuntimeError("synthetic parser fault")
            return inspect_page(page, text)
        with patch("ingestion.inspect_pdf.inspect_page", side_effect=sometimes_fails):
            report = self.inspect()
        self.assertEqual(report["summary"]["failed_pages"], 1)
        self.assertEqual(len(report["pages"]), 3)
        self.assertEqual(report["pages"][1]["status"], "failed")
        self.assertIn("NaCl", report["pages"][0]["native_text"])

    def test_limits_and_source_byte_mismatch_are_explicit(self):
        with self.assertRaisesRegex(InspectionError, "byte experiment limit"):
            inspect_document(self.path, self.source, max_bytes=10)
        with self.assertRaisesRegex(InspectionError, "page experiment limit"):
            inspect_document(self.path, self.source, max_pages=2)
        with self.assertRaisesRegex(InspectionError, "size differs"):
            inspect_document(self.path, {**self.source, "size_bytes": 1})

    def test_encrypted_and_corrupt_files_fail_without_false_success(self):
        encrypted = Path(self.temp.name) / "locked.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        writer.encrypt("test-only")
        writer.write(encrypted)
        with self.assertRaisesRegex(InspectionError, "Encrypted"):
            inspect_document(encrypted, {**self.source, "size_bytes": encrypted.stat().st_size})
        corrupt = Path(self.temp.name) / "bad.pdf"
        corrupt.write_bytes(b"%PDF-1.7\nbroken")
        with self.assertRaisesRegex(InspectionError, "Cannot parse"):
            inspect_document(corrupt, {**self.source, "size_bytes": corrupt.stat().st_size})

    def test_overlapping_images_do_not_double_count_area(self):
        self.assertEqual(area_fraction([[0, 0, 60, 100], [40, 0, 100, 100]], 100, 100), 1)
        self.assertEqual(area_fraction([[-10, -10, 50, 50]], 100, 100), 0.25)

    def test_unmapped_pdf_glyphs_require_review(self):
        page = MagicMock()
        page.extract_text.return_value = "(cid:0) unresolved glyph"
        page.extract_words.return_value = []
        page.images = []
        page.chars = []
        page.width, page.height, page.page_number = 600, 800, 1
        page.find_tables.return_value = []
        self.assertIn("encoding_anomaly", inspect_page(page, "")["flags"])

    def test_source_is_unchanged_and_identity_is_repeatable(self):
        original = self.path.read_bytes()
        self.assertEqual(self.inspect()["document_id"], self.inspect()["document_id"])
        self.assertEqual(self.path.read_bytes(), original)
        with self.assertRaisesRegex(InspectionError, "fingerprint"):
            inspect_document(self.path, {**self.source, "sha256": "different source"})

    def test_report_escapes_document_content(self):
        report = self.inspect()
        report["pages"][0]["native_text"] = '<script>alert("x")</script>'
        html = render_html(report)
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;script&gt;', html)
        output = Path(self.temp.name) / "report"
        output.mkdir()
        write_report(report, output)
        self.assertTrue((output / "inspection.json").exists())
        self.assertTrue((output / "index.html").exists())

    def test_render_failure_remains_visible(self):
        report = self.inspect()
        with patch("ingestion.inspect_pdf.subprocess.run", side_effect=OSError):
            render_previews(self.path, report, Path(self.temp.name), "missing-renderer", (1,))
        self.assertIn("preview_render_failed", report["pages"][0]["flags"])
        with self.assertRaises(InspectionError):
            render_previews(self.path, report, Path(self.temp.name), "unused", (1, 2, 3, 4, 5))


if __name__ == "__main__":
    unittest.main()
