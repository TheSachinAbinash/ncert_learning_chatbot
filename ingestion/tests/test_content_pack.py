"""Portable source packs preserve bytes, source bindings, reviews and explicit gaps."""

import copy
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from ingestion.content_pack import build_pack,source_material,validate_pack
from ingestion.fixtures import png_bytes
from ingestion.jobs import JobStore
from ingestion.inspect_pdf import InspectionError
from ingestion.unit_review import build_bundle,empty_session
from ingestion.tests.test_unit_review import reviewed,scope


class ContentPackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root=Path(__file__).resolve().parents[2]/"tmp"/"pack-tests";root.mkdir(parents=True,exist_ok=True)
        cls.temp=tempfile.TemporaryDirectory(dir=root);cls.addClassCleanup(cls.temp.cleanup)
        cls.root=Path(cls.temp.name).resolve();assert cls.root.is_relative_to(root.resolve())
        path=cls.root/"sample.png";path.write_bytes(png_bytes());store=JobStore(cls.root/"jobs.sqlite3")
        job=store.create(path);store.run(job);snapshot,assets=store.snapshot(job)
        cls.bundle=build_bundle([snapshot]);cls.material=source_material([snapshot],cls.bundle,{f"{job}/{name}":b for name,b in assets.items()})

    def session(self):
        session=empty_session(self.bundle);session["text_reviews"]=reviewed(self.bundle)
        session["unit_decisions"]=scope(self.bundle,session["text_reviews"])
        return session

    def test_draft_roundtrip_is_portable_without_promoting_unreviewed_text(self):
        pack=build_pack(self.material,empty_session(self.bundle),title="Own test pack",version="0.1.0")
        result=validate_pack(json.loads(json.dumps(pack,ensure_ascii=False)))
        self.assertEqual(result["mode"],"draft");self.assertEqual(pack["entries"][0]["text_spans"],[])
        self.assertFalse(result["eligible_for_answer_index"]);self.assertTrue(pack["source_material"]["assets"])

    def test_reviewed_pack_requires_all_review_gates_and_retains_raw_and_corrected_text(self):
        with self.assertRaisesRegex(InspectionError,"still need"):build_pack(self.material,empty_session(self.bundle),title="Own",version="0.1.0",mode="reviewed")
        pack=build_pack(self.material,self.session(),title="Own",version="0.1.0",mode="reviewed")
        validate_pack(pack);span=pack["entries"][0]["text_spans"][0]
        self.assertEqual(span["raw_text"],"");self.assertIn("synthetic",span["text"])
        self.assertEqual(pack["entries"][0]["source_authority"],"unverified")
        self.assertEqual(pack["answer_policy"],"not_approved_for_answers")

    def test_text_or_readiness_tampering_cannot_survive_validation(self):
        original=build_pack(self.material,self.session(),title="Own",version="0.1.0",mode="reviewed")
        for change in ("text","version","approval","state","identity"):
            pack=copy.deepcopy(original)
            if change=="text":pack["entries"][0]["text_spans"][0]["text"]="Unsupported replacement"
            if change=="version":pack["version"]="0.2.0"
            if change=="approval":pack["eligible_for_answer_index"]=True
            if change=="state":pack["readiness"][0]["state"]="answered"
            if change=="identity":pack["content_id"]="sha256:"+"0"*64
            with self.subTest(change=change),self.assertRaises(InspectionError):validate_pack(pack)

    def test_missing_corrupt_duplicate_and_traversing_assets_fail(self):
        original=build_pack(self.material,empty_session(self.bundle),title="Own",version="0.1.0")
        for change in ("missing","corrupt","duplicate","path"):
            pack=copy.deepcopy(original);assets=pack["source_material"]["assets"]
            if change=="missing":assets.clear()
            if change=="corrupt":assets[0]["data_base64"]="Y29ycnVwdA=="
            if change=="duplicate":assets.append(copy.deepcopy(assets[0]))
            if change=="path":assets[0]["path"]="../outside.jpg"
            with self.subTest(change=change),self.assertRaises(InspectionError):validate_pack(pack)

    def test_a_stale_text_revision_cannot_remain_pack_ready(self):
        session=self.session();revision=copy.deepcopy(session["text_reviews"]["records"][0]["revisions"][0])
        revision.update(revision=2,text="New synthetic transcription")
        session["text_reviews"]["records"][0]["revisions"].append(revision)
        with self.assertRaisesRegex(InspectionError,"still need"):build_pack(self.material,session,title="Own",version="0.1.1",mode="reviewed")

    def test_versions_are_explicit_and_identical_reviews_produce_identical_content_ids(self):
        a=build_pack(self.material,self.session(),title="Own",version="0.1.0",mode="reviewed")
        b=build_pack(self.material,self.session(),title="Own",version="0.1.0",mode="reviewed")
        self.assertEqual(a["content_id"],b["content_id"])
        c=build_pack(self.material,self.session(),title="Own",version="0.1.1",mode="reviewed")
        self.assertNotEqual(a["content_id"],c["content_id"])
        with self.assertRaisesRegex(InspectionError,"MAJOR.MINOR"):build_pack(self.material,self.session(),title="Own",version="latest")

    def test_visual_selection_retains_original_and_an_all_excluded_pack_cannot_be_reviewed(self):
        session=self.session();unit=self.bundle["units"][0];decision=session["unit_decisions"]["records"][0]
        decision["selected_visuals"]=[unit["visuals"][0]["id"]]
        pack=build_pack(self.material,session,title="Own",version="0.1.0",mode="reviewed")
        self.assertEqual(pack["entries"][0]["figures"],[unit["visuals"][0]])
        self.assertEqual(pack["entries"][0]["figures"][0]["role"],"unclassified")
        decision.update(state="excluded",reason="Synthetic source deliberately withheld",selected_visuals=[],
                        checks={key:False for key in decision["checks"]})
        draft=build_pack(self.material,session,title="Own",version="0.1.0")
        self.assertEqual(draft["entries"],[]);self.assertEqual(draft["excluded_units"][0]["reason"],decision["reason"])
        with self.assertRaisesRegex(InspectionError,"at least one"):build_pack(self.material,session,title="Own",version="0.1.0",mode="reviewed")

    @unittest.skipUnless(shutil.which("node"),"Node required for browser/backend pack round-trip")
    def test_browser_pack_export_roundtrips_through_python_validation(self):
        root=Path(__file__).resolve().parents[2]
        script="const fs=require('node:fs');const x=JSON.parse(fs.readFileSync(0,'utf8'));require('./ingestion/ui/source-pack.js').build(x.material,x.session,{title:'Own cross-language pack ≡',version:'0.1.0',mode:'reviewed'}).then(p=>process.stdout.write(JSON.stringify(p))).catch(e=>{process.stderr.write(e.stack);process.exitCode=1;});"
        result=subprocess.run([shutil.which("node"),"-e",script],cwd=root,input=json.dumps({"material":self.material,"session":self.session()},ensure_ascii=False),encoding="utf-8",capture_output=True,check=True)
        pack=json.loads(result.stdout);self.assertTrue(validate_pack(pack)["valid"])
        python_pack=build_pack(self.material,self.session(),title="Own cross-language pack ≡",version="0.1.0",mode="reviewed")
        self.assertEqual(pack["content_id"],python_pack["content_id"])


if __name__=="__main__":unittest.main()
