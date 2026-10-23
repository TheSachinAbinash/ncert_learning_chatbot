"""Hidden-slide policy survives review, browser export, and offline lookup."""

import copy
import hashlib
import io
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import unittest

from PIL import Image
from ingestion.content_pack import source_material,build_pack,validate_pack
from ingestion.fixtures import write_fixtures,png_bytes
from ingestion.jobs import JobStore
from ingestion.library_builder import build
from ingestion.unit_review import build_bundle,empty_session,readiness,sha
from ingestion.inspect_pdf import InspectionError
from ingestion.tests.test_unit_review import reviewed,scope
from study.library import Library,LibraryError


class VisibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        parent=Path(__file__).resolve().parents[2]/'tmp/visibility-tests';parent.mkdir(parents=True,exist_ok=True)
        cls.temp=tempfile.TemporaryDirectory(dir=parent);cls.addClassCleanup(cls.temp.cleanup)
        cls.root=Path(cls.temp.name)
        paths=write_fixtures(cls.root/'inputs');store=JobStore(cls.root/'jobs.sqlite3')
        cls.job=store.create(paths[1]);store.run(cls.job);cls.snapshot,assets=store.snapshot(cls.job)
        cls.assets={f'{cls.job}/{name}':data for name,data in assets.items()}
        # Mock previews are original fixture pixels, not actual slide-render acceptance.
        pixels=Image.open(io.BytesIO(png_bytes()));buf=io.BytesIO();pixels.convert('RGB').save(buf,format='JPEG');pixels.close()
        image=buf.getvalue();cls.renderings={}
        for n in [1,2]:
            path=f'{cls.job}/render-{n:03d}.jpg';cls.assets[path]=image
            cls.renderings[f'{cls.job}:{n}']={'job_id':cls.job,'document_id':cls.snapshot['document_id'],'unit_number':n,
                'preview':path,'sha256':hashlib.sha256(image).hexdigest(),'engine':'AUTOMATED MOCK PREVIEW'}

    def prepare(self,snapshot=None):
        snapshot=snapshot or self.snapshot;bundle=build_bundle([snapshot],self.renderings);session=empty_session(bundle)
        for unit in bundle['units']:session['text_reviews']['records'].extend(reviewed(bundle,unit)['records'])
        for unit in bundle['units']:session['unit_decisions']['records'].extend(scope(bundle,session['text_reviews'],unit)['records'])
        material=source_material([snapshot],bundle,self.assets,self.renderings)
        return bundle,session,material

    def test_hidden_requires_explicit_inclusion_and_unknown_cannot_be_included(self):
        bundle,session,material=self.prepare()
        self.assertEqual([u['source_visibility'] for u in bundle['units']],['visible','hidden'])
        rows=readiness(bundle,session['text_reviews'],session['unit_decisions'])
        self.assertEqual(rows[0]['state'],'ready_for_pack')
        self.assertIn('hidden_source_inclusion_required',rows[1]['blockers'])
        with self.assertRaisesRegex(InspectionError,'still need'):build_pack(material,session,title='Own',version='0.1.0',mode='reviewed')
        session['unit_decisions']['records'][1]['include_hidden_source']=True
        self.assertTrue(validate_pack(build_pack(material,session,title='Own',version='0.1.0',mode='reviewed'))['valid'])
        session['unit_decisions']['records'][0]['include_hidden_source']=True
        with self.assertRaisesRegex(InspectionError,'Hidden-source inclusion'):readiness(bundle,session['text_reviews'],session['unit_decisions'])
        legacy=copy.deepcopy(self.snapshot);legacy['results'][1].pop('hidden')
        legacy['units'][1]['sha256']=sha(legacy['results'][1])
        unknown,unknown_session,_=self.prepare(legacy)
        self.assertEqual(unknown['units'][1]['source_visibility'],'unknown')
        self.assertIn('source_visibility_unknown',readiness(unknown,unknown_session['text_reviews'],unknown_session['unit_decisions'])[1]['blockers'])
        unknown_session['unit_decisions']['records'][1]['include_hidden_source']=True
        with self.assertRaisesRegex(InspectionError,'Hidden-source inclusion'):readiness(unknown,unknown_session['text_reviews'],unknown_session['unit_decisions'])

    def test_visibility_is_independent_of_rendering_and_legacy_sessions_fail_explicitly(self):
        without=build_bundle([self.snapshot]);bundle,session,_=self.prepare()
        self.assertEqual([u['source_visibility'] for u in without['units']],[u['source_visibility'] for u in bundle['units']])
        decision=session['unit_decisions']['records'][1];decision['include_hidden_source']='true'
        with self.assertRaises(InspectionError):readiness(bundle,session['text_reviews'],session['unit_decisions'])
        decision['include_hidden_source']=False;session['unit_decisions']['schema_version']=1
        with self.assertRaisesRegex(InspectionError,'Unsupported'):readiness(bundle,session['text_reviews'],session['unit_decisions'])

    def catalog(self,pack):
        source=self.snapshot['source'];doc=self.snapshot['document_id']
        return {'schema_version':1,'kind':'study_source_catalog','pack_content_id':pack['content_id'],
            'books':[{'id':'own','source_id':source['id'],'document_id':doc,'title':'Original slide fixture',
                'subject':'Other','class_level':None,'edition':None,'language':'en','publisher':'Original test author','source_role':'original_demo'}],
            'chapters':[{'book_id':'own','id':'one','title':'Original fixture','order':1}],
            'units':[{'unit_key':e['unit_key'],'book_id':'own','chapter_id':'one','printed_page_label':None} for e in pack['entries']]}

    def test_hidden_inclusion_survives_pack_library_and_citation_metadata(self):
        bundle,session,material=self.prepare();session['unit_decisions']['records'][1]['include_hidden_source']=True
        pack=build_pack(material,session,title='Own slides',version='0.1.0',mode='reviewed')
        hidden=pack['entries'][1];self.assertEqual(hidden['source_visibility'],'hidden');self.assertTrue(hidden['hidden_source_included'])
        path=self.root/'included.sqlite3';build(pack,self.catalog(pack),path);library=Library(path)
        match=library.search('Grouped')['results'][0]
        self.assertEqual(match['source']['source_visibility'],'hidden');self.assertTrue(match['source']['hidden_source_included'])
        self.assertEqual(match['source']['physical_unit_number'],2)
        self.assertEqual(library.resolve_citation(match['citation'])['source'],match['source'])
        legacy_path=self.root/'legacy.sqlite3';legacy_path.write_bytes(path.read_bytes())
        connection=sqlite3.connect(legacy_path);connection.execute('PRAGMA user_version=1');connection.close()
        before=legacy_path.read_bytes()
        with self.assertRaisesRegex(LibraryError,'rebuild legacy'):Library(legacy_path)
        self.assertEqual(legacy_path.read_bytes(),before)

    def test_excluded_hidden_slide_does_not_enter_lookup_and_legacy_pack_requires_rebuild(self):
        bundle,session,material=self.prepare();decision=session['unit_decisions']['records'][1]
        decision.update(state='excluded',reason='Own fixture hidden slide withheld',checks={k:False for k in decision['checks']})
        pack=build_pack(material,session,title='Own visible slides',version='0.1.0',mode='reviewed')
        path=self.root/'withheld.sqlite3';build(pack,self.catalog(pack),path)
        library=Library(path);self.assertEqual(library.search('Grouped')['status'],'no_matches')
        with self.assertRaises(LibraryError):library.read_unit(bundle['units'][1]['key'])
        with self.assertRaises(LibraryError):library.asset(f'{self.job}/render-002.jpg')
        pack['schema_version']=1
        with self.assertRaisesRegex(InspectionError,'version-2 rebuild'):validate_pack(pack)

    @unittest.skipUnless(shutil.which('node'),'Node required for browser policy conformance')
    def test_browser_hidden_policy_and_pack_export_match_python(self):
        bundle,session,material=self.prepare()
        script="""const fs=require('node:fs'),x=JSON.parse(fs.readFileSync(0,'utf8'));
const policy=require('./ingestion/ui/unit-policy.js');
const rows=policy.readiness(x.bundle,x.session);if(!rows[1].blockers.includes('hidden_source_inclusion_required'))throw Error('missing gate');
x.session.unit_decisions.records[1].include_hidden_source=true;
require('./ingestion/ui/source-pack.js').build(x.material,x.session,{title:'Own cross-language hidden fixture',version:'0.1.0',mode:'reviewed'}).then(p=>process.stdout.write(JSON.stringify(p))).catch(e=>{process.stderr.write(e.stack);process.exitCode=1;});"""
        result=subprocess.run([shutil.which('node'),'-e',script],cwd=Path(__file__).resolve().parents[2],
            input=json.dumps({'bundle':bundle,'session':session,'material':material}),encoding='utf-8',capture_output=True,check=True)
        pack=json.loads(result.stdout);validate_pack(pack)
        session['unit_decisions']['records'][1]['include_hidden_source']=True
        self.assertEqual(pack,build_pack(material,session,title='Own cross-language hidden fixture',version='0.1.0',mode='reviewed'))


if __name__=='__main__':unittest.main()
