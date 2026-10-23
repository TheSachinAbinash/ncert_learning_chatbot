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

    def render(self,folder,count=2,regions=None):
        with patch("ingestion.render_slides.convert",side_effect=lambda c:self.convert(c,count)),patch("ingestion.render_slides.subprocess.run",return_value=SimpleNamespace(stdout=b"MockOffice TEST",returncode=0)):
            return render_job(self.store,self.job,folder,self.executable,region_requests=regions)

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

    def test_original_slide_region_uses_converted_vectors_and_keeps_conversion_identity(self):
        before=self.store.status(self.job)
        result=self.render(self.root/'regions',regions=[{'id':'a'*64,'unit_number':1,'bbox':[0,.1,.5,.5]}])
        region=result['regions'][0];metadata=region['preparation'];conversion=metadata['source_conversion']
        self.assertEqual(conversion['source_document_id'],before['document_id']);self.assertEqual(conversion['source_units'],2)
        self.assertTrue(conversion['hidden_slides_rendered']);self.assertEqual(conversion['source_size_emu'],[9144000,5143500])
        self.assertEqual(metadata['render_scale'],6);self.assertGreater(metadata['input_size'][0],1100)
        self.assertEqual(metadata['input_png_sha256'],region['sha256']);self.assertEqual(self.store.status(self.job),before)
        self.assertTrue((self.root/'regions'/region['file']).read_bytes().startswith(b'\x89PNG'))

    def test_canonical_slide_crop_wraps_original_pptx_with_explicit_structure_review(self):
        import copy
        from ingestion.content_pack import collect_source,build_pack
        from ingestion.unit_review import empty_session
        from ingestion.review import IDENTITY
        from ingestion.tests.test_unit_review import scope
        from ingestion import canonical_content as cc
        self.job=self.store.create(self.root/'fixture.pptx',units=[1]);self.store.run(self.job)
        self.render(self.root/'renders'/self.job)
        material=collect_source(self.store,[self.job],self.root/'renders');bundle=json.loads(material['bundle_json']);unit=bundle['units'][0]
        session=empty_session(bundle)
        for target in bundle['targets']:
            record={k:target[k] for k in IDENTITY};record.update(eligible_for_answer_index=False,revisions=[{
                'revision':1,'state':'excluded','text':target['text'],'reviewer':'AUTOMATED ORIGINAL FIXTURE',
                'reason':'Visual-only mock-conversion policy test; source text deliberately withheld.',
                'updated_at':'2026-10-23T12:00:00.000Z','checks':{'compared_with_source':False,'text_complete_for_region':False},'eligible_for_answer_index':False}])
            session['text_reviews']['records'].append(record)
        session['unit_decisions']=scope(bundle,session['text_reviews'],unit)
        session['unit_decisions']['records'][0]['selected_visuals']=[unit['visuals'][0]['id']]
        source=build_pack(material,session,title='Original mock-conversion fixture',version='0.1.0',mode='reviewed')
        content=cc.from_pack(source);content['blocks']=[b for b in content['blocks'] if b['kind']=='figure'];content['blocks'][0]['unresolved']=[]
        with (patch('ingestion.render_slides.libreoffice_path',return_value=self.executable),
              patch('ingestion.render_slides.convert',side_effect=self.convert),
              patch('ingestion.render_slides.subprocess.run',return_value=SimpleNamespace(stdout=b'MockOffice TEST',returncode=0))):
            content,assets=cc.attach_regions(cc.refresh(content),{unit['key']:self.root/'fixture.pptx'})
        block=content['blocks'][0];reviews=cc.empty_decisions()
        reviews['records']=[{'block_id':block['id'],'block_revision':block['revision_id'],'linked_revisions':[],'state':'included','reviewer':'AUTOMATED ORIGINAL FIXTURE',
                            'reason':'Mock conversion provenance test, not source fidelity acceptance.','checks':{k:True for k in cc.CHECKS},
                            'updated_at':'2026-10-23T12:00:00.000Z','eligible_for_answer_index':False}]
        pack=cc.build_pack(source,content,reviews,assets,mode='reviewed');self.assertTrue(cc.validate_canonical_pack(pack))
        changed=copy.deepcopy(content);changed['blocks'][0]['asset']['preparation']['source_conversion']['source_unit_number']=2;cc.refresh(changed)
        reviews['records'][0]['block_revision']=changed['blocks'][0]['revision_id']
        with self.assertRaisesRegex(InspectionError,'alignment'):cc.build_pack(source,changed,reviews,assets,mode='reviewed')


if __name__=="__main__":unittest.main()
