"""Renderer invocation/alignment checks use a synthetic PDF, never a live Office app."""

import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from reportlab.pdfgen import canvas

from ingestion.fixtures import pptx_bytes
from ingestion.jobs import JobStore
from ingestion.inspect_pdf import InspectionError
from ingestion.render_slides import render_job,load_renderings


class RenderTests(unittest.TestCase):
    def setUp(self):
        root=Path(__file__).resolve().parents[2]/"tmp"/"render-tests";root.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=root);self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve();self.assertTrue(self.root.is_relative_to(root.resolve()))
        path=self.root/"fixture.pptx";path.write_bytes(pptx_bytes());self.store=JobStore(self.root/"jobs.sqlite3")
        self.job=self.store.create(path);self.store.run(self.job)
        self.executable=self.root/"mock-renderer.exe";self.executable.write_bytes(b"NOT EXECUTED")

    def convert(self,command,count=2):
        self.assertIn("--headless",command);self.assertIn('"ExportHiddenSlides":{"type":"boolean","value":"true"}'," ".join(command))
        directory=Path(command[command.index("--outdir")+1]);self.assertTrue(directory.is_relative_to(Path("tmp/ingestion-render").resolve()))
        self.assertTrue((directory/"profile"/"user"/"registrymodifications.xcu").is_file())
        document=canvas.Canvas(str(directory/"source.pdf"),pagesize=(720,405),invariant=1)
        for n in range(count):document.drawString(30,300,f"MOCK SOURCE RENDER {n}");document.showPage()
        document.save()

    def render(self,folder,count=2):
        with patch("ingestion.render_slides.convert",side_effect=lambda c:self.convert(c,count)),patch("ingestion.render_slides.subprocess.run",return_value=SimpleNamespace(stdout=b"MockOffice TEST",returncode=0)):
            return render_job(self.store,self.job,folder,self.executable)

    def test_render_and_copy_are_source_bound_and_leave_checkpoints_unchanged(self):
        before=self.store.status(self.job);root=self.root/"renders";result=self.render(root/self.job)
        self.assertEqual(self.store.status(self.job),before);self.assertEqual(len(result["pages"]),2)
        snapshot=self.store.snapshot(self.job)[0];output=self.root/"workspace";(output/self.job).mkdir(parents=True)
        mappings=load_renderings(root,[snapshot],output)
        self.assertEqual(len(mappings),2);self.assertTrue((output/self.job/"render-001.jpg").is_file())
        self.assertFalse(result["eligible_for_answer_index"])

    def test_missing_hidden_slide_fails_instead_of_shifting_source_numbers(self):
        with self.assertRaisesRegex(InspectionError,"slide count differs"):self.render(self.root/"renders",count=1)
        self.assertFalse((self.root/"renders").exists())

    def test_tampered_preview_and_manifest_are_rejected_before_copy(self):
        root=self.root/"renders";self.render(root/self.job);output=self.root/"workspace";(output/self.job).mkdir(parents=True)
        (root/self.job/"render-001.jpg").write_bytes(b"corrupt")
        with self.assertRaisesRegex(InspectionError,"checksum"):load_renderings(root,[self.store.snapshot(self.job)[0]],output)
        self.assertFalse((output/self.job/"render-001.jpg").exists())


if __name__=="__main__":unittest.main()
