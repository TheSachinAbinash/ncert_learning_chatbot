"""Fidelity diagnostics must not pass on unrelated words or repaired notation."""

import copy
import unittest

from ingestion.evaluate_structures import evaluate
from ingestion.inspect_pdf import InspectionError
from ingestion.structures import build_manifest
from ingestion.tests.test_structures import fixture


class StructureEvaluationTests(unittest.TestCase):
    def setUp(self):
        documents, annotations = fixture()
        self.manifest = build_manifest(documents, annotations)
        common = {"source_id": "fixture", "document_id": documents[0]["document_id"], "page_number": 2}
        self.gold = {"schema_version": 1, "split": "development_diagnostic", "checks": [
            {**common, "id": "bond", "kind": "cell_symbol", "target_id": "ocr-grid:grid", "row": 0, "column": 0, "expected": "≡"},
            {**common, "id": "label", "kind": "cell_text", "target_id": "ocr-grid:grid", "row": 0, "column": 1, "expected": "NaCl"},
            {**common, "id": "shape", "kind": "table_shape", "target_id": "ocr-grid:grid", "expected": [2, 2]},
            {**common, "id": "figure", "kind": "figure_region", "target_id": "manual-vector", "expected_bbox": [110, 70, 195, 160]},
            {**common, "id": "caption", "kind": "caption_text", "target_id": "manual-vector", "expected": "Own caption"}]}

    def test_independent_checks_report_counts_without_promoting_evidence(self):
        result = evaluate(self.manifest, self.gold)
        self.assertEqual(result["summary"]["matched"], 5)
        self.assertFalse(result["held_out"])
        self.assertFalse(result["eligible_for_answer_index"])

    def test_bond_substitution_and_case_change_are_not_normalized_away(self):
        cells = self.manifest["documents"][0]["pages"][0]["tables"][1]["cells"]
        cells[0]["text"] = "C = C"
        cells[1]["text"] = "Nacl"
        result = evaluate(self.manifest, self.gold)
        self.assertEqual([r["matched"] for r in result["cases"][:2]], [False, False])

    def test_swapped_cells_do_not_match_an_unrelated_correct_label(self):
        cells = self.manifest["documents"][0]["pages"][0]["tables"][1]["cells"]
        cells[0]["text"], cells[1]["text"] = cells[1]["text"], cells[0]["text"]
        self.assertEqual(evaluate(self.manifest, self.gold)["summary"]["matched"], 3)

    def test_wrong_crop_unclassified_image_and_unlinked_caption_fail(self):
        region = self.manifest["documents"][0]["pages"][0]["visual_regions"][-1]
        region["bbox"] = [0, 0, 85, 90]
        region["caption"] = None
        result = evaluate(self.manifest, self.gold)
        self.assertFalse(result["cases"][3]["matched"])
        self.assertFalse(result["cases"][4]["matched"])
        region["bbox"] = [110, 70, 195, 160]
        region["role"] = "unclassified"
        self.assertFalse(evaluate(self.manifest, self.gold)["cases"][3]["matched"])

    def test_failed_or_missing_cell_cannot_pass_with_leftover_text(self):
        cell = self.manifest["documents"][0]["pages"][0]["tables"][1]["cells"][1]
        cell["text_state"] = "failed"
        self.assertFalse(evaluate(self.manifest, self.gold)["cases"][1]["matched"])
        self.gold["checks"][1]["column"] = 20
        self.assertFalse(evaluate(self.manifest, self.gold)["cases"][1]["matched"])

    def test_wrong_editions_duplicate_ids_and_unlabeled_sets_are_rejected(self):
        invalids = []
        wrong = copy.deepcopy(self.gold);wrong["checks"][0]["document_id"] = "sha256:" + "b" * 64;invalids.append(wrong)
        duplicate = copy.deepcopy(self.gold);duplicate["checks"].append(duplicate["checks"][0]);invalids.append(duplicate)
        mislabeled = copy.deepcopy(self.gold);mislabeled["split"] = "held_out";invalids.append(mislabeled)
        for gold in invalids:
            with self.assertRaises(InspectionError):
                evaluate(self.manifest, gold)


if __name__ == "__main__":
    unittest.main()
