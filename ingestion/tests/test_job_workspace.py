"""Static packaging checks; not a replacement for browser acceptance."""

import json
from html.parser import HTMLParser
from pathlib import Path
import re
import tempfile
import unittest

from ingestion.fixtures import pptx_bytes,pptx_parts
from ingestion.job_workspace import build_workspace
from ingestion.jobs import JobStore


class Payload(HTMLParser):
    def __init__(self):
        super().__init__();self.active=False;self.text="";self.ids=set()
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if "id" in attrs:self.ids.add(attrs["id"])
        if tag=="script" and attrs.get("id")=="job-data":self.active=True
    def handle_endtag(self,tag):
        if tag=="script":self.active=False
    def handle_data(self,text):
        if self.active:self.text+=text


class JobWorkspaceTests(unittest.TestCase):
    def setUp(self):
        root=Path(__file__).resolve().parents[2]/"tmp"/"job-workspace-tests";root.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=root);self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve();self.assertTrue(self.root.is_relative_to(root.resolve()))
        parts=pptx_parts();parts["ppt/slides/slide2.xml"]=parts["ppt/slides/slide2.xml"].replace("C≡N","&lt;/script&gt;&lt;img src=x onerror=alert(1)&gt;")
        path=self.root/"sample.pptx";path.write_bytes(pptx_bytes(parts))
        self.store=JobStore(self.root/"jobs.sqlite3");self.job=self.store.create(path)

    def test_package_preserves_pending_units_history_and_inert_document_text(self):
        self.store.run(self.job,max_units=1)
        result=build_workspace(self.store,[self.job],self.root/"workspace")
        html=(self.root/"workspace"/"index.html").read_text(encoding="utf-8")
        self.assertNotIn("</script><img src=x",html)
        parser=Payload();parser.feed(html);data=json.loads(parser.text)
        job=data["jobs"][0]
        self.assertIn("</script>",job["results"][0]["blocks"][0]["text"])
        self.assertEqual([u["state"] for u in job["units"]],["succeeded","pending"])
        self.assertTrue(any(e["event"]=="unit_checkpointed" for e in job["events"]))
        script=(self.root/"workspace"/"jobs-view.js").read_text(encoding="utf-8")
        self.assertTrue(set(re.findall(r"byId\('([^']+)'\)",script)).issubset(parser.ids))
        self.assertNotIn("fetch(",script)
        self.assertLess(result["retained_bytes"],8*1024*1024)
        self.assertFalse(job["eligible_for_answer_index"])
        self.assertEqual(job,json.loads((self.root/"workspace"/self.job/"job.json").read_text(encoding="utf-8")))

    def test_unknown_jobs_and_existing_folders_are_not_overwritten(self):
        output=self.root/"workspace"
        with self.assertRaises(ValueError): build_workspace(self.store,["../../bad"],output)
        self.assertFalse(output.exists())
        output.mkdir();(output/"my-file.txt").write_text("keep me")
        with self.assertRaises(FileExistsError): build_workspace(self.store,[self.job],output)
        self.assertEqual((output/"my-file.txt").read_text(),"keep me")


if __name__=="__main__":unittest.main()
