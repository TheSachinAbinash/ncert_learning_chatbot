"""Packaging checks do not need a browser, private PDFs, or network access."""

import json
import re
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from ingestion.build_workspace import REPORTS, build_workspace
from ingestion.inspect_pdf import AUTHORIZED_ROOT, InspectionError


class EmbeddedData(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_payload = False
        self.payload = ""
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "script" and attrs.get("id") == "inspection-data":
            self.in_payload = True

    def handle_data(self, data):
        if self.in_payload:
            self.payload += data

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_payload = False


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[2] / "tmp" / "workspace-tests"
        root.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=root)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        if not self.root.is_relative_to(root.resolve()):
            raise RuntimeError("Fixture directory escaped its workspace root.")
        sources = []
        for subject, directory in REPORTS:
            folder = self.root / directory
            folder.mkdir()
            (folder / "page-001.jpg").write_bytes(b"fixture preview, never opened")
            source = {"id": directory, "name": "</script><script>alert(1)</script>",
                      "url": f"https://drive.google.com/file/d/{directory}/view",
                      "mime_type": "application/pdf", "parent_ids": ["fixture-subject"]}
            sources.append(source)
            report = {"document_id": "sha256:" + "a" * 64, "source": source,
                      "engine": {}, "limitations": [], "summary": {"source_pages": 2},
                      "pages": [{"page_number": 1, "preview": "page-001.jpg", "width_points": 100,
                                 "height_points": 100, "candidates": [],
                                 "native": {"native_text": "safe source", "flags": [], "words": [], "characters": []}}]}
            (folder / "recovery.json").write_text(json.dumps(report), encoding="utf-8")
        self.manifest = self.root / "inventory.json"
        self.manifest.write_text(json.dumps({"scope": {"root_folder_id": AUTHORIZED_ROOT},
                                            "subjects": [{"id": "fixture-subject", "files": sources}]}), encoding="utf-8")

    def test_package_embeds_inert_data_and_preserves_required_ui_elements(self):
        result = build_workspace(self.root, self.manifest, annotations_path=None)
        html = (self.root / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("</script><script>alert(1)</script>", html)
        parsed = EmbeddedData()
        parsed.feed(html)
        data = json.loads(parsed.payload)
        self.assertEqual(len(data["documents"]), 3)
        self.assertEqual(data["documents"][0]["source"]["name"], "</script><script>alert(1)</script>")
        script = (self.root / "workbench.js").read_text(encoding="utf-8")
        self.assertTrue(set(re.findall(r"byId\('([^']+)'\)", script)).issubset(parsed.ids))
        self.assertNotIn("fetch(", script)
        self.assertEqual(len(data["review_targets"]), 3)
        self.assertEqual(data["review_targets"][0]["text"], "safe source")
        self.assertTrue((self.root / "review-store.js").is_file())
        self.assertTrue((self.root / "structure-view.js").is_file())
        self.assertEqual(json.loads((self.root / "structures.json").read_text(encoding="utf-8")), data["structure_manifest"])
        self.assertEqual(data["structure_manifest"]["summary"]["approved_for_answers"], 0)
        self.assertIn('src="review-store.js"', html)
        self.assertEqual(data["documents"][0]["pages"][0]["native"]["native_text"], "safe source")
        self.assertEqual(result["sampled_content_pages"], 3)

    def test_traversal_in_preview_is_rejected(self):
        path = self.root / "chemistry" / "recovery.json"
        report = json.loads(path.read_text())
        report["pages"][0]["preview"] = "../../private.jpg"
        path.write_text(json.dumps(report))
        with self.assertRaisesRegex(InspectionError, "preview name"):
            build_workspace(self.root, self.manifest, annotations_path=None)

    def test_failed_diagnostic_is_embedded_without_changing_source_reports(self):
        checks = {"schema_version": 1, "split": "development_diagnostic", "checks": [
            {"id": "missing-table", "kind": "table_shape", "source_id": "chemistry",
             "document_id": "sha256:" + "a" * 64, "page_number": 1,
             "target_id": "not-recovered", "expected": [2, 2]}]}
        (self.root / "structure-checks.json").write_text(json.dumps(checks), encoding="utf-8")
        original = (self.root / "chemistry" / "recovery.json").read_bytes()
        build_workspace(self.root, self.manifest, annotations_path=None)
        result = json.loads((self.root / "structure-evaluation.json").read_text(encoding="utf-8"))
        self.assertEqual(result["summary"]["unmatched"], 1)
        self.assertFalse(result["held_out"])
        self.assertFalse(result["eligible_for_answer_index"])
        self.assertEqual((self.root / "chemistry" / "recovery.json").read_bytes(), original)

    def test_unregistered_source_and_changed_url_are_rejected(self):
        path = self.root / "chemistry" / "recovery.json"
        report = json.loads(path.read_text())
        report["source"]["id"] = "outside"
        path.write_text(json.dumps(report))
        with self.assertRaises(InspectionError):
            build_workspace(self.root, self.manifest, annotations_path=None)
        report["source"]["id"] = "chemistry"
        report["source"]["url"] = "https://example.com/"
        path.write_text(json.dumps(report))
        with self.assertRaisesRegex(InspectionError, "URL differs"):
            build_workspace(self.root, self.manifest, annotations_path=None)


if __name__ == "__main__":
    unittest.main()
