"""Durable checkpoint, interruption, retry, lock and source-identity behavior."""

import copy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from ingestion.adapters import open_adapter
from ingestion.fixtures import png_bytes, pptx_bytes, pptx_parts, write_fixtures
from ingestion.inspect_pdf import InspectionError
from ingestion.jobs import JobStore, exclusive


class JobTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[2] / "tmp" / "job-tests"
        root.mkdir(parents=True,exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=root);self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.assertTrue(self.root.is_relative_to(root.resolve()))
        self.paths = write_fixtures(self.root / "inputs")
        self.store = JobStore(self.root / "jobs.sqlite3")

    def test_duplicate_create_and_resume_skip_successful_pdf_pages(self):
        job = self.store.create(self.paths[2])
        self.assertEqual(job,self.store.create(self.paths[2]))
        first = self.store.run(job,max_units=1)
        self.assertEqual(first["state"],"paused")
        checksum = first["units"][0]["sha256"]
        resumed = JobStore(self.store.path).run(job)
        self.assertEqual(resumed["state"],"awaiting_review")
        self.assertEqual([u["attempts"] for u in resumed["units"]],[1,1,1])
        self.assertEqual(resumed["units"][0]["sha256"],checksum)
        self.assertFalse(resumed["eligible_for_answer_index"])

    def test_interruption_before_checkpoint_retries_only_uncommitted_unit(self):
        job = self.store.create(self.paths[2]); original = self.store.checkpoint
        def interrupt(job,number,*args):
            if number == 2: raise KeyboardInterrupt()
            return original(job,number,*args)
        with patch.object(self.store,"checkpoint",side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            self.store.run(job)
        status = self.store.status(job)
        self.assertEqual(status["state"],"interrupted")
        self.assertEqual([u["state"] for u in status["units"]],["succeeded","running","pending"])
        resumed = JobStore(self.store.path).run(job)
        self.assertEqual([u["attempts"] for u in resumed["units"]],[1,2,1])

    def test_interruption_after_checkpoint_does_not_duplicate_artifacts(self):
        job = self.store.create(self.paths[0]); original = self.store.checkpoint
        def interrupt(*args):
            original(*args);raise KeyboardInterrupt()
        with patch.object(self.store,"checkpoint",side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            self.store.run(job)
        resumed = self.store.run(job)
        self.assertEqual(resumed["units"][0]["attempts"],1)
        with self.store.connection() as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM assets WHERE job=?",(job,)).fetchone()[0],1)

    def test_unit_failures_leave_other_slides_available_and_retry_is_explicit(self):
        job = self.store.create(self.paths[1]); original = self.store.checkpoint
        def fail(job,number,*args):
            if number == 1: raise OSError("fixture temporary failure")
            return original(job,number,*args)
        with patch.object(self.store,"checkpoint",side_effect=fail): result=self.store.run(job)
        self.assertEqual(result["state"],"completed_with_errors")
        again=self.store.run(job)
        self.assertEqual([u["attempts"] for u in again["units"]],[1,1])
        retried=self.store.run(job,retry_failed=True)
        self.assertEqual(retried["state"],"awaiting_review")
        self.assertEqual([u["attempts"] for u in retried["units"]],[2,1])

    def test_cancel_between_units_preserves_completed_work_and_needs_explicit_resume(self):
        job=self.store.create(self.paths[2]);original=self.store.checkpoint
        def cancel(*args):
            original(*args);self.store.request(job,"cancel")
        with patch.object(self.store,"checkpoint",side_effect=cancel): result=self.store.run(job)
        self.assertEqual(result["state"],"cancelled")
        self.assertEqual([u["state"] for u in result["units"]],["succeeded","pending","pending"])
        with self.assertRaisesRegex(InspectionError,"cancelled"): self.store.run(job)
        self.store.request(job,"resume")
        self.assertEqual(self.store.run(job)["state"],"awaiting_review")

    def test_pause_requested_during_source_open_is_not_lost(self):
        job=self.store.create(self.paths[2])
        def pause(*args):
            self.store.request(job,"pause");return open_adapter(*args)
        with patch("ingestion.jobs.open_adapter",side_effect=pause): result=self.store.run(job)
        self.assertEqual(result["state"],"paused")
        self.assertEqual([u["attempts"] for u in result["units"]],[0,0,0])

    def test_changed_missing_or_relocated_source_never_discards_checkpoints(self):
        job=self.store.create(self.paths[2]); first=self.store.run(job,max_units=1)
        alternate=self.root/"same.pdf";alternate.write_bytes(self.paths[2].read_bytes())
        self.paths[2].write_bytes(b"changed")
        with self.assertRaisesRegex(InspectionError,"fingerprint"): self.store.run(job)
        self.assertEqual(self.store.status(job)["state"],"source_required")
        self.assertEqual(self.store.status(job)["units"][0]["sha256"],first["units"][0]["sha256"])
        self.assertEqual(self.store.run(job,source_path=alternate)["state"],"awaiting_review")

    def test_runtime_change_cannot_mix_new_extraction_with_old_checkpoints(self):
        job=self.store.create(self.paths[2]);self.store.run(job,max_units=1)
        with patch("ingestion.adapters.ADAPTER_VERSION","different"):
            with self.assertRaisesRegex(InspectionError,"runtime changed"): self.store.run(job)
            self.assertNotEqual(self.store.create(self.paths[2]),job)

    def test_concurrent_worker_lock_and_invalid_export_identifier(self):
        job=self.store.create(self.paths[0])
        with exclusive(self.store.locks/(job+".lock")):
            with self.assertRaisesRegex(InspectionError,"Another worker"): self.store.run(job)
        with self.assertRaisesRegex(InspectionError,"Invalid job"): self.store.export("../../bad",self.root/"export")
        self.assertEqual(self.store.status(job)["units"][0]["attempts"],0)

    def test_failed_checkpoint_transaction_has_no_partial_assets_and_budget_is_explicit(self):
        job=self.store.create(self.paths[0])
        with patch("ingestion.jobs.MAX_JOB_BYTES",1): result=self.store.run(job)
        self.assertEqual(result["units"][0]["state"],"failed")
        self.assertIn("8 MiB",result["units"][0]["error"])
        with self.store.connection() as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM assets WHERE job=?",(job,)).fetchone()[0],0)
        self.assertEqual(self.store.run(job,retry_failed=True)["state"],"awaiting_review")

    def test_export_is_bounded_no_overwrite_and_checks_stored_integrity(self):
        job=self.store.create(self.paths[0]);self.store.run(job)
        exported=self.store.export(job,self.root/"export")
        self.assertEqual(len(exported["results"]),1)
        self.assertTrue((self.root/"export"/"unit-001.jpg").is_file())
        with self.assertRaises(FileExistsError): self.store.export(job,self.root/"export")
        with self.store.connection() as connection:
            connection.execute("UPDATE assets SET data=? WHERE job=?",(b"corrupt",job))
        with self.assertRaisesRegex(InspectionError,"checksum"): self.store.export(job,self.root/"bad-export")
        self.assertFalse((self.root/"bad-export").exists())

    def test_unrelated_database_and_wrong_drive_identity_are_rejected(self):
        path=self.root/"unrelated.sqlite3"
        connection = sqlite3.connect(path)
        try:
            with connection: connection.execute("CREATE TABLE personal(value)")
        finally: connection.close()
        before=path.read_bytes()
        with self.assertRaisesRegex(InspectionError,"not a compatible"): JobStore(path)
        self.assertEqual(path.read_bytes(),before)
        with self.assertRaises(InspectionError): self.store.create(self.paths[0],drive_source_id="outside")

    def test_nested_approvals_and_asset_names_from_another_unit_cannot_checkpoint(self):
        job=self.store.create(self.paths[0]);original=self.store.checkpoint
        def false_approval(job,number,result,assets,row):
            result["blocks"][0]["eligible_for_answer_index"]=True
            return original(job,number,result,assets,row)
        with patch.object(self.store,"checkpoint",side_effect=false_approval): result=self.store.run(job)
        self.assertEqual(result["units"][0]["state"],"failed")
        self.assertIn("cannot grant",result["units"][0]["error"])
        def wrong_asset(job,number,result,assets,row):
            return original(job,number,result,{"unit-002.jpg":next(iter(assets.values()))},row)
        with patch.object(self.store,"checkpoint",side_effect=wrong_asset): result=self.store.run(job,retry_failed=True)
        self.assertEqual(result["units"][0]["state"],"failed")
        self.assertIn("Invalid or oversized",result["units"][0]["error"])
        self.assertEqual(self.store.run(job,retry_failed=True)["state"],"awaiting_review")


if __name__ == "__main__": unittest.main()
