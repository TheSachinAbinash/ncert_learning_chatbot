"""Common text review is bound to checkpoints, renders, unit scope and revisions."""

import copy
from pathlib import Path
import tempfile
import unittest

from ingestion.fixtures import write_fixtures
from ingestion.jobs import JobStore
from ingestion.inspect_pdf import InspectionError
from ingestion.review import IDENTITY,review_key,validate_reviews
from ingestion.unit_review import build_bundle,empty_reviews,empty_decisions,readiness


def reviewed(bundle,unit=None):
    unit=unit or bundle["units"][0];payload=empty_reviews();targets={review_key(t):t for t in bundle["targets"]}
    for key in unit["targets"]:
        target=targets[key];record={k:target[k] for k in IDENTITY}
        record.update(eligible_for_answer_index=False,revisions=[{"revision":1,"state":"verified_text",
            "text":target["text"] or "Original synthetic manual transcription", "reason":"Synthetic test assertion",
            "reviewer":"AUTOMATED TEST FIXTURE","updated_at":"2026-10-22T10:00:00.000Z",
            "checks":{"compared_with_source":True,"text_complete_for_region":True},"eligible_for_answer_index":False}])
        payload["records"].append(record)
    return payload


def scope(bundle,reviews,unit=None):
    unit=unit or bundle["units"][0];decisions=empty_decisions(bundle)
    latest={review_key(r):r["revisions"][-1] for r in reviews["records"]}
    decisions["records"].append({"unit_key":unit["key"],"unit_sha256":unit["review_sha256"],"state":"ready_for_pack",
        "reviewer":"AUTOMATED TEST FIXTURE","reason":"Synthetic source scope assertion",
        "checks":{"source_compared":True,"text_scope_complete":True,"structures_checked":True,"exclusions_reviewed":True},
        "text_review_snapshot":[{"target":k,"revision":copy.deepcopy(latest.get(k))} for k in unit["targets"]],
        "selected_visuals":[],"updated_at":"2026-10-22T10:00:00.000Z","eligible_for_answer_index":False})
    decisions['records'][0]['include_hidden_source']=False
    return decisions


class UnitReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root=Path(__file__).resolve().parents[2]/"tmp"/"unit-review-tests";root.mkdir(parents=True,exist_ok=True)
        cls.temp=tempfile.TemporaryDirectory(dir=root);cls.addClassCleanup(cls.temp.cleanup)
        cls.root=Path(cls.temp.name).resolve();assert cls.root.is_relative_to(root.resolve())
        paths=write_fixtures(cls.root/"inputs");store=JobStore(cls.root/"jobs.sqlite3");cls.snapshots=[]
        for path in paths:
            job=store.create(path);store.run(job);cls.snapshots.append(store.snapshot(job)[0])

    def setUp(self):self.jobs=copy.deepcopy(self.snapshots)

    def test_image_without_ocr_can_be_manually_transcribed_with_its_source_visible(self):
        bundle=build_bundle(self.jobs[:1]);target=bundle["targets"][0]
        self.assertEqual(target["text"],"");self.assertTrue(target["reviewable"])
        reviews=reviewed(bundle);validate_reviews(reviews,bundle["targets"])
        self.assertEqual(readiness(bundle,reviews,scope(bundle,reviews))[0]["state"],"ready_for_pack")
        self.assertFalse(bundle["eligible_for_answer_index"])

    def test_slide_cells_keep_merge_context_and_cannot_verify_without_a_render(self):
        bundle=build_bundle(self.jobs[1:2]);targets=bundle["targets"]
        self.assertTrue(any(t["method"]=="slide_table_cell" and t["context"]["merge_attributes"] for t in targets))
        self.assertFalse(any(t["reviewable"] for t in targets))
        with self.assertRaisesRegex(InspectionError,"readable candidate"):validate_reviews(reviewed(bundle),targets)
        self.assertIn("source_preview_missing",readiness(bundle,empty_reviews(),empty_decisions(bundle))[0]["blockers"])

    def test_pdf_has_one_transcription_and_retains_raw_native_ocr_choices(self):
        bundle=build_bundle(self.jobs[2:]);self.assertEqual(len(bundle["targets"]),3)
        self.assertIn("Own ingestion fixture",bundle["targets"][0]["text"])
        self.assertEqual(bundle["targets"][0]["bbox"],[0,0,1,1])
        self.assertEqual(bundle["targets"][0]["alternatives"][0]["method"],"native")

    def test_changed_checkpoint_or_render_rejects_stale_text_reviews(self):
        bundle=build_bundle(self.jobs[:1]);reviews=reviewed(bundle)
        job=self.jobs[0];raw=job["results"][0];raw["issues"].append("different_extraction")
        from ingestion.unit_review import sha
        job["units"][0]["sha256"]=sha(raw)
        changed=build_bundle([job])
        with self.assertRaisesRegex(InspectionError,"Stale extraction"):validate_reviews(reviews,changed["targets"])
        job=self.jobs[1];number=job["units"][0]["number"];key=f"{job['job_id']}:{number}"
        render={key:{"job_id":job["job_id"],"document_id":job["document_id"],"unit_number":number,"preview":f"{job['job_id']}/render-001.jpg","sha256":"a"*64,"engine":"MOCK TEST RENDER"}}
        original=build_bundle([job],render);text=reviewed(original)
        render[key]["sha256"]="b"*64
        with self.assertRaisesRegex(InspectionError,"Stale extraction"):validate_reviews(text,build_bundle([job],render)["targets"])

    def test_a_text_edit_invalidates_scope_readiness_even_if_still_verified(self):
        bundle=build_bundle(self.jobs[:1]);reviews=reviewed(bundle);decisions=scope(bundle,reviews)
        self.assertEqual(readiness(bundle,reviews,decisions)[0]["state"],"ready_for_pack")
        revision=copy.deepcopy(reviews["records"][0]["revisions"][0]);revision.update(revision=2,text="Different source transcription")
        reviews["records"][0]["revisions"].append(revision)
        self.assertIn("text_changed_since_unit_review",readiness(bundle,reviews,decisions)[0]["blockers"])

    def test_false_eligibility_unknown_figures_and_incomplete_checks_cannot_be_ready(self):
        bundle=build_bundle(self.jobs[:1]);reviews=reviewed(bundle);decisions=scope(bundle,reviews)
        decisions["records"][0]["checks"]["structures_checked"]=False
        self.assertIn("source_or_structure_checks_incomplete",readiness(bundle,reviews,decisions)[0]["blockers"])
        decisions["records"][0]["selected_visuals"]=["unknown"]
        with self.assertRaisesRegex(InspectionError,"selected figure"):readiness(bundle,reviews,decisions)
        decisions["records"][0]["selected_visuals"]=[];decisions["records"][0]["eligible_for_answer_index"]=True
        with self.assertRaisesRegex(InspectionError,"readiness state"):readiness(bundle,reviews,decisions)

    def test_exclusion_needs_a_reason_and_keeps_coverage_visible(self):
        bundle=build_bundle(self.jobs[:1]);reviews=empty_reviews();decisions=scope(bundle,reviews)
        decision=decisions["records"][0];decision.update(state="excluded",checks={k:False for k in decision["checks"]},reason="")
        with self.assertRaisesRegex(InspectionError,"reason"):readiness(bundle,reviews,decisions)
        decision["reason"]="Synthetic fixture deliberately withheld"
        self.assertEqual(readiness(bundle,reviews,decisions)[0]["state"],"excluded")

    def test_readiness_of_completed_unit_survives_adding_another_job(self):
        bundle=build_bundle(self.jobs[:1]);reviews=reviewed(bundle);decisions=scope(bundle,reviews)
        expanded=build_bundle(self.jobs)
        self.assertEqual(readiness(expanded,reviews,decisions)[0]["state"],"ready_for_pack")

    def test_renderings_cannot_attach_to_unknown_units_or_image_jobs(self):
        job=self.jobs[0];key=f"{job['job_id']}:1"
        record={"job_id":job["job_id"],"document_id":job["document_id"],"unit_number":1,
                "preview":f"{job['job_id']}/render-001.jpg","sha256":"a"*64,"engine":"MOCK TEST RENDER"}
        with self.assertRaisesRegex(InspectionError,"different source"):build_bundle([job],{key:record})
        with self.assertRaisesRegex(InspectionError,"unknown or uncheckpointed"):build_bundle([job],{"unknown:1":record})


if __name__=="__main__":unittest.main()
