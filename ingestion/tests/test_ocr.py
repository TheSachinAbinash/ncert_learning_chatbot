"""Offline checks for transforms, false certainty, sampling, and local failure."""

import copy
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw
from reportlab.pdfgen import canvas

from ingestion.inspect_pdf import InspectionError
from ingestion.ocr import (OcrUnavailable, WindowsOcr, detect_grid, evaluate_anchors,
                           map_candidate, pixel_box_to_page, text_in_box)
from ingestion.recover_pdf import prepare_candidates, recover_document


class OcrTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[2] / "tmp" / "ocr-tests"
        root.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=root)
        self.root = Path(self.temp.name).resolve()
        if not self.root.is_relative_to(root.resolve()):
            raise RuntimeError("Fixture path escaped test root.")
        self.addCleanup(self.temp.cleanup)

    def candidate(self):
        return {"id": "one", "path": "not-exported", "method": "raster_region",
                "bbox": [10, 20, 110, 220], "width": 200, "height": 400, "flags": []}

    def test_nonuniform_crop_transform(self):
        self.assertEqual(pixel_box_to_page([10, 20, 30, 40], [100, 200, 200, 600], 100, 200),
                         [110, 240, 130, 280])

    def test_invalid_or_outside_coordinates_are_rejected(self):
        for box in ([0, 0, 201, 40], [-1, 0, 20, 40], [0, 0, math.nan, 40]):
            with self.assertRaises(InspectionError):
                pixel_box_to_page(box, [0, 0, 100, 200], 200, 400)
        with self.assertRaises(InspectionError):
            pixel_box_to_page([0, 0, 1, 1], [0, 0, 100, 200], 0, 400)

    def test_mapping_keeps_raw_text_without_inventing_confidence(self):
        candidate = self.candidate()
        raw = {"status": "recognized_unverified", "text": "NaCI", "width": 200, "height": 400,
               "text_angle_degrees": 0, "lines": [{"words": [{"text": "NaCI", "bbox": [0, 0, 20, 20]}]}]}
        mapped = map_candidate(raw, candidate)
        self.assertEqual(mapped["text"], "NaCI")
        self.assertIsNone(mapped["confidence"])
        self.assertFalse(mapped["eligible_for_answer_index"])
        self.assertEqual(candidate["flags"], [])
        self.assertNotIn("path", mapped)

    def test_nonzero_angle_is_not_claimed_as_verified_word_mapping(self):
        mapped = map_candidate({"status": "recognized_unverified", "width": 200, "height": 400,
                                "text_angle_degrees": 4, "lines": []}, self.candidate())
        self.assertFalse(mapped["coordinate_mapping_verified"])
        self.assertIn("nonzero_ocr_angle_mapping_unverified", mapped["flags"])

    def test_dimension_mismatch_and_explicit_failure(self):
        with self.assertRaises(InspectionError):
            map_candidate({"status": "recognized_unverified", "width": 201, "height": 400}, self.candidate())
        failed = map_candidate({"status": "failed", "error": "decoder error"}, self.candidate())
        self.assertEqual(failed["status"], "failed")
        self.assertFalse(failed["eligible_for_answer_index"])

    def test_grid_detection_distinguishes_lines_from_plain_image(self):
        im = Image.new("RGB", (300, 300), "white")
        self.assertEqual(detect_grid(im)["status"], "no_reliable_grid")
        draw = ImageDraw.Draw(im)
        for position in (10, 150, 290):
            draw.line((position, 10, position, 290), fill="black", width=3)
            draw.line((10, position, 290, position), fill="black", width=3)
        grid = detect_grid(im)
        self.assertEqual(grid["status"], "grid_candidate")
        self.assertEqual(len(grid["cells"]), 4)
        self.assertIn("grid_topology_unverified", grid["cells"][0]["flags"])

    def test_candidate_budget_is_accounted_instead_of_silently_overrun(self):
        im = Image.new("RGB", (300, 300), "white")
        page = {"width_points": 300, "height_points": 300, "page_number": 1,
                "raster_regions": [[0, 0, 150, 150], [150, 150, 300, 300]], "flags": []}
        candidates, _ = prepare_candidates(im, page, self.root, [0], candidate_budget=1)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(page["ocr_images_not_sampled"], 2)

    def test_spatial_checks_do_not_match_an_unrelated_word_elsewhere(self):
        words = [{"text": "correct", "bbox": [200, 200, 250, 250]},
                 {"text": "wrong", "bbox": [0, 0, 10, 10]}]
        self.assertEqual(text_in_box(words, [0, 0, 20, 20]), "wrong")

    def test_known_cell_crop_can_be_checked_without_claiming_word_transform(self):
        pages = [{"page_number": 1, "native": {"words": []}, "candidates": [
            {"method": "grid_cell", "bbox": [1, 1, 19, 19], "text": "NaCl",
             "words": [], "coordinate_mapping_verified": False}]}]
        gold = {"cases": [{"id": "case", "page_number": 1, "bbox": [0, 0, 20, 20], "expected": "NaCl"}]}
        r = evaluate_anchors(pages, gold)
        self.assertEqual(r["counts"]["grid_cell"]["matched"], 1)
        wrong_case = copy.deepcopy(gold)
        wrong_case["cases"][0]["expected"] = "Nacl"
        self.assertEqual(evaluate_anchors(pages, wrong_case)["counts"]["grid_cell"]["matched"], 0)

    def test_gold_cannot_be_empty_or_refer_to_unsampled_page(self):
        pages = [{"page_number": 1, "native": {"words": []}, "candidates": []}]
        for number, expected in ((2, "text"), (1, "")):
            with self.assertRaises(InspectionError):
                evaluate_anchors(pages, {"cases": [{"page_number": number, "expected": expected, "bbox": [0, 0, 1, 1]}]})

    def test_adapter_reports_unavailable_instead_of_success_with_empty_text(self):
        image = self.root / "image.png"
        Image.new("RGB", (10, 10), "white").save(image)
        candidate = {**self.candidate(), "path": str(image)}
        response = type("Result", (), {"returncode": 2, "stdout": json.dumps({"status": "unavailable", "error": "language absent"})})()
        with patch("ingestion.ocr.subprocess.run", return_value=response):
            with self.assertRaisesRegex(OcrUnavailable, "language absent"):
                WindowsOcr().recognize([candidate], self.root)

    def test_adapter_rejects_omitted_result_ids(self):
        image = self.root / "image.png"
        Image.new("RGB", (10, 10), "white").save(image)
        response = type("Result", (), {"returncode": 0, "stdout": '{"results":[]}'})()
        with patch("ingestion.ocr.subprocess.run", return_value=response):
            with self.assertRaisesRegex(OcrUnavailable, "omitted"):
                WindowsOcr().recognize([{**self.candidate(), "path": str(image)}], self.root)

    def test_sampled_pipeline_keeps_failed_ocr_visible_and_excludes_indexing(self):
        pdf = self.root / "sample.pdf"
        drawing = canvas.Canvas(str(pdf), pagesize=(300, 300))
        for n in range(4):
            drawing.drawString(30, 250, f"Original source page {n + 1}")
            drawing.showPage()
        drawing.save()
        source = {"id": "fixture", "name": "sample.pdf", "url": "https://example.com/",
                  "size_bytes": pdf.stat().st_size}
        adapter = type("Unavailable", (), {"name": "test", "recognize": lambda *args: (_ for _ in ()).throw(OcrUnavailable("offline failure"))})()
        result = recover_document(pdf, source, [2, 4], self.root / "result", adapter=adapter)
        self.assertEqual(result["summary"]["source_pages"], 4)
        self.assertEqual([p["page_number"] for p in result["pages"]], [2, 4])
        self.assertEqual(result["ocr_status"], "unavailable")
        self.assertEqual(result["summary"]["approved_candidates"], 0)
        self.assertEqual(result["summary"]["failed_candidates"], 2)
        with self.assertRaises(InspectionError):
            recover_document(pdf, source, [2], self.root / "result", adapter=adapter)
        with self.assertRaisesRegex(InspectionError, "fingerprint"):
            recover_document(pdf, {**source, "sha256": "wrong"}, [2], self.root / "new", adapter=adapter)


if __name__ == "__main__":
    unittest.main()
