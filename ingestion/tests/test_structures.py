"""Do not turn diagram lines, missing slots, or readable text into verified structure."""

import copy
import unittest

from ingestion.inspect_pdf import InspectionError
from ingestion.structures import build_manifest


def fixture():
    candidates = []
    for r, c, text, status in ((0, 0, "C ≡ C", "recognized_unverified"),
                               (0, 1, "NaCl", "recognized_unverified"),
                               (1, 0, "", "failed")):
        candidates.append({"id": f"cell-{r}-{c}", "method": "grid_cell", "text": text,
            "status": status, "bbox": [c * 50 + 2, r * 50 + 102, c * 50 + 48, r * 50 + 148],
            "cell": {"grid_id": "grid", "row": r, "column": c},
            "flags": ["possible_merged_or_open_cell"]})
    page = {"page_number": 2, "width_points": 200, "height_points": 300, "preview": "page-002.jpg",
        "native": {"native_text": "Synthetic source", "words": [
            {"text": "Own", "bbox": [112, 165, 130, 176]}, {"text": "caption", "bbox": [132, 165, 180, 176]}],
            "raster_regions": [[0, 0, 200, 300]], "tables": [{"bbox": [10, 10, 100, 80],
                "rows": [["C = C", None], ["", "NaCl"]]}]},
        "candidates": candidates,
        "grids": [{"id": "grid", "bbox": [0, 100, 100, 200], "status": "grid_candidate",
            "rows_pixels": [0, 100, 200], "columns_pixels": [0, 100, 200],
            "cells": [c["id"] for c in candidates], "skipped_for_budget": 1, "flags": []}]}
    documents = [{"source": {"id": "fixture"}, "document_id": "sha256:" + "a" * 64, "pages": [page]}]
    annotations = {"schema_version": 1, "kind": "manual_visual_regions", "regions": [
        {"source_id": "fixture", "document_id": "sha256:" + "a" * 64, "page_number": 2,
         "id": "manual-vector", "bbox": [110, 70, 195, 160], "role": "figure",
         "title": "Own vector illustration", "caption_bbox": [100, 161, 200, 180]}]}
    return documents, annotations


class StructureTests(unittest.TestCase):
    def setUp(self):
        self.documents, self.annotations = fixture()

    def page(self, **kwargs):
        return build_manifest(self.documents, **kwargs)["documents"][0]["pages"][0]

    def test_native_null_empty_and_missing_slots_are_distinct(self):
        rows = self.documents[0]["pages"][0]["native"]["tables"][0]["rows"]
        rows.append(["only one entry"])
        table = self.page()["tables"][0]
        self.assertEqual([c["text_state"] for c in table["cells"]],
                         ["raw", "native_null", "blank", "raw", "raw", "missing_slot"])
        self.assertEqual(table["cells"][1]["text"], None)
        self.assertEqual(table["cells"][2]["text"], "")
        self.assertEqual(table["missing_slots"], 1)
        self.assertTrue(all(c["bbox"] is None and c["row_span"] is None for c in table["cells"]))

    def test_grid_is_dense_but_unextracted_and_failed_cells_remain_explicit(self):
        table = self.page()["tables"][1]
        self.assertEqual((table["rows"], table["columns"], len(table["cells"])), (2, 2, 4))
        self.assertEqual(table["cells"][0]["text"], "C ≡ C")
        self.assertEqual(table["cells"][2]["text_state"], "failed")
        self.assertEqual(table["cells"][3]["text_state"], "not_extracted")
        self.assertEqual(table["missing_slots"], 1)
        self.assertEqual(table["skipped_for_budget"], 1)
        self.assertIn('"cell-0-0"', table["cells"][0]["review_target_key"])
        self.assertFalse(table["eligible_for_answer_index"])
        self.assertIsNone(table["header_rows"])

    def test_sparse_diagram_grid_and_native_footer_receive_warnings(self):
        raw = self.documents[0]["pages"][0]
        raw["native"]["tables"][0]["bbox"] = [0, 275, 200, 300]
        raw["candidates"] = raw["candidates"][:1]
        raw["grids"][0]["cells"] = [raw["candidates"][0]["id"]]
        tables = self.page()["tables"]
        self.assertIn("possible_footer_not_table", tables[0]["flags"])
        self.assertIn("sparse_grid_may_not_be_table", tables[1]["flags"])

    def test_background_image_is_not_automatically_a_figure_and_vector_region_is_manual(self):
        page = self.page(annotations=self.annotations)
        raster, manual = page["visual_regions"]
        self.assertEqual(raster["role"], "unclassified")
        self.assertIn("page_sized_image_may_be_background_or_scan", raster["flags"])
        self.assertEqual(manual["method"], "manual_source_region")
        self.assertEqual(manual["caption"]["text"], "Own caption")
        self.assertFalse(manual["scientific_meaning_verified"])
        self.assertEqual(page["vector_figure_detection"], "not_implemented")

    def test_caption_is_not_taken_from_unrelated_words_elsewhere(self):
        self.annotations["regions"][0]["caption_bbox"] = [0, 240, 100, 260]
        page = self.page(annotations=self.annotations)
        self.assertEqual(page["visual_regions"][-1]["caption"]["text"], "")

    def test_stale_or_unknown_annotations_and_duplicate_ids_are_rejected(self):
        for field, value in (("source_id", "outside"), ("document_id", "sha256:" + "b" * 64),
                             ("page_number", 3), ("bbox", [-1, 0, 1, 1])):
            annotations = copy.deepcopy(self.annotations)
            annotations["regions"][0][field] = value
            with self.assertRaises(InspectionError):
                self.page(annotations=annotations)
        self.annotations["regions"].append(copy.deepcopy(self.annotations["regions"][0]))
        with self.assertRaisesRegex(InspectionError, "duplicate"):
            self.page(annotations=self.annotations)

    def test_orphan_duplicate_slot_wrong_parent_and_outside_cells_are_rejected(self):
        for change in ("orphan", "slot", "parent", "bounds", "duplicate", "order"):
            documents = copy.deepcopy(self.documents)
            page = documents[0]["pages"][0]
            if change == "orphan": page["grids"][0]["cells"].pop()
            if change == "slot": page["candidates"][1]["cell"].update(row=0, column=0)
            if change == "parent": page["candidates"][0]["cell"]["grid_id"] = "wrong"
            if change == "bounds": page["candidates"][0]["bbox"] = [0, 0, 40, 40]
            if change == "duplicate": page["grids"][0]["cells"].append(page["grids"][0]["cells"][0])
            if change == "order": page["grids"][0]["rows_pixels"] = [0, 200, 100]
            with self.subTest(change=change), self.assertRaises(InspectionError):
                build_manifest(documents)

    def test_record_fingerprints_are_repeatable_and_originals_are_immutable(self):
        before = copy.deepcopy(self.documents)
        one = build_manifest(self.documents, self.annotations)
        two = build_manifest(self.documents, self.annotations)
        self.assertEqual(one, two)
        self.assertEqual(self.documents, before)
        self.documents[0]["pages"][0]["candidates"][0]["text"] = "C = C"
        changed = build_manifest(self.documents, self.annotations)
        self.assertNotEqual(one["documents"][0]["pages"][0]["tables"][1]["record_sha256"],
                            changed["documents"][0]["pages"][0]["tables"][1]["record_sha256"])
        self.assertEqual(one["summary"]["approved_for_answers"], 0)


if __name__ == "__main__":
    unittest.main()
