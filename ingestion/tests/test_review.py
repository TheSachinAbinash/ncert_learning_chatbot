"""Correction imports are untrusted metadata, never an automatic evidence approval."""

import copy
import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from ingestion.inspect_pdf import InspectionError
from ingestion.review import IDENTITY, MAX_BYTES, read_json, review_key, review_targets, validate_reviews


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.documents = [{"document_id": "sha256:" + "a" * 64, "source": {"id": "fixture"},
            "pages": [{"page_number": 2, "width_points": 100, "height_points": 200,
                "native": {"native_text": "Original Text C = C"}, "candidates": [
                    {"id": "cell-1", "method": "grid_cell", "text": "C = C", "bbox": [1, 2, 30, 40]},
                    {"id": "failed-ocr", "method": "full_page", "status": "failed", "bbox": [0, 0, 100, 200]}]}]}]
        self.targets = review_targets(self.documents)
        target = self.targets[1]
        record = {k: target[k] for k in IDENTITY}
        record.update(eligible_for_answer_index=False, revisions=[{"revision": 1, "state": "corrected_pending_review",
            "text": "C ≡ C", "reason": "Triple bond visible", "reviewer": "Synthetic reviewer",
            "updated_at": "2026-10-21T10:00:00.000Z", "eligible_for_answer_index": False,
            "checks": {"compared_with_source": False, "text_complete_for_region": False}}])
        self.payload = {"schema_version": 1, "kind": "extraction_review_overlays", "records": [record]}

    def test_targets_bind_original_case_unicode_geometry_and_do_not_mutate_reports(self):
        before = copy.deepcopy(self.documents)
        self.assertEqual(self.targets[0]["base_text_sha256"], hashlib.sha256(b"Original Text C = C").hexdigest())
        self.assertFalse(self.targets[2]["reviewable"])
        validate_reviews(self.payload, self.targets)
        self.assertEqual(self.documents, before)
        other = copy.deepcopy(self.documents[0])
        other["source"]["id"] = "other"
        targets = review_targets([self.documents[0], other])
        self.assertEqual(len({review_key(t) for t in targets}), 6)
        with self.assertRaisesRegex(InspectionError, "Duplicate"):
            review_targets([self.documents[0], self.documents[0]])

    def test_text_or_crop_changes_invalidate_saved_reviews(self):
        for change in ("text", "bbox", "method"):
            documents = copy.deepcopy(self.documents)
            documents[0]["pages"][0]["candidates"][0][change] = {
                "text": "Different native extraction", "bbox": [5, 5, 30, 40], "method": "raster_region"}[change]
            with self.assertRaisesRegex(InspectionError, "Stale extraction"):
                validate_reviews(self.payload, review_targets(documents))

    def test_verification_requires_both_checks_and_is_never_index_approval(self):
        revision = self.payload["records"][0]["revisions"][0]
        revision["state"] = "verified_text"
        with self.assertRaisesRegex(InspectionError, "both source checks"):
            validate_reviews(self.payload, self.targets)
        revision["checks"] = {"compared_with_source": True, "text_complete_for_region": True}
        records = validate_reviews(self.payload, self.targets)
        self.assertFalse(records[0]["eligible_for_answer_index"])
        self.assertFalse(records[0]["revisions"][0]["eligible_for_answer_index"])
        failed = self.targets[2]
        self.payload["records"][0].update({k: failed[k] for k in IDENTITY})
        with self.assertRaisesRegex(InspectionError, "readable candidate"):
            validate_reviews(self.payload, self.targets)

    def test_malformed_and_false_approval_records_fail(self):
        mutations = [lambda p: p["records"][0].update(eligible_for_answer_index=True),
            lambda p: p["records"][0]["revisions"][0].update(eligible_for_answer_index=True),
            lambda p: p["records"][0]["revisions"][0].update(state="excluded", reason=""),
            lambda p: p["records"][0]["revisions"][0].update(updated_at="2026-02-30T10:00:00.000Z"),
            lambda p: p["records"][0]["revisions"][0].update(text="\ud800"),
            lambda p: p["records"].append(p["records"][0]),
            lambda p: p["records"][0].update(source_id="outside-scope"),
            lambda p: p["records"][0]["revisions"][0].update(text="x" * 20001)]
        for mutate in mutations:
            payload = copy.deepcopy(self.payload)
            mutate(payload)
            with self.assertRaises((InspectionError, UnicodeError)):
                validate_reviews(payload, self.targets)

    def test_import_file_limits_and_duplicate_json_fields(self):
        root = Path(__file__).resolve().parents[2] / "tmp" / "review-tests"
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as directory:
            path = Path(directory).resolve() / "reviews.json"
            self.assertTrue(path.is_relative_to(root.resolve()))
            path.write_text('{"schema_version":1,"schema_version":2}', encoding="utf-8")
            with self.assertRaisesRegex(InspectionError, "Duplicate JSON"):
                read_json(path)
            path.write_bytes(b" " * (MAX_BYTES + 1))
            with self.assertRaisesRegex(InspectionError, "2 MiB"):
                read_json(path)

    def test_revision_order_checks_and_history_budget_are_enforced(self):
        revisions = self.payload["records"][0]["revisions"]
        revisions.append(copy.deepcopy(revisions[0]))
        revisions[1].update(revision=2, updated_at="2025-10-21T10:00:00.000Z")
        with self.assertRaisesRegex(InspectionError, "backwards"):
            validate_reviews(self.payload, self.targets)
        revisions[1]["updated_at"] = revisions[0]["updated_at"]
        revisions[1]["checks"]["compared_with_source"] = True
        with self.assertRaisesRegex(InspectionError, "Only verified"):
            validate_reviews(self.payload, self.targets)
        self.payload["records"][0]["revisions"] = [revisions[0]] * 51
        with self.assertRaisesRegex(InspectionError, "revision count"):
            validate_reviews(self.payload, self.targets)

    @unittest.skipUnless(shutil.which("node"), "Node required for browser/backend contract round-trip")
    def test_javascript_export_is_accepted_by_python_with_unicode_preserved(self):
        root = Path(__file__).resolve().parents[2]
        result = subprocess.run([shutil.which("node"), "-e",
            "const f=require('./ingestion/tests/review-fixture.cjs'); process.stdout.write(JSON.stringify(f));"],
            cwd=root, capture_output=True, check=True, encoding="utf-8")
        fixture = json.loads(result.stdout)
        records = validate_reviews(fixture["payload"], fixture["targets"])
        self.assertEqual(records[0]["revisions"][0]["text"], "C ≡ C")


if __name__ == "__main__":
    unittest.main()
