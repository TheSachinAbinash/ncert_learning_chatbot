"""Lookup fidelity, edition isolation and citation integrity on synthetic sources."""

import copy
from contextlib import closing
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from PIL import Image,ImageDraw
from ingestion.fixtures import png_bytes
from ingestion.jobs import JobStore
from ingestion.content_pack import build_pack,source_material
from ingestion.unit_review import build_bundle,empty_session
from ingestion.tests.test_unit_review import reviewed,scope
from ingestion.library_builder import build
from study.library import Library,LibraryError


class LibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        parent=Path(__file__).resolve().parents[2]/'tmp/library-tests';parent.mkdir(parents=True,exist_ok=True)
        cls.temp=tempfile.TemporaryDirectory(dir=parent);cls.addClassCleanup(cls.temp.cleanup)
        cls.root=Path(cls.temp.name).resolve();assert cls.root.is_relative_to(parent.resolve())
        store=JobStore(cls.root/'jobs.sqlite3');snapshots=[];assets={}
        for n in range(2):
            pixels=Image.open(io.BytesIO(png_bytes())).convert('RGB');ImageDraw.Draw(pixels).text((10,10),str(n),fill='black')
            path=cls.root/f'source-{n}.png';pixels.save(path);pixels.close()
            job=store.create(path);store.run(job);snapshot,blobs=store.snapshot(job)
            snapshots.append(snapshot);assets.update({f'{job}/{name}':data for name,data in blobs.items()})
        bundle=build_bundle(snapshots);session=empty_session(bundle)
        texts=['Resistance and current. NaCl H₂O C=C ρ. This is an original synthetic test transcription.',
               'Resistance and current. C≡C. This is a separate synthetic edition.']
        for unit,text in zip(bundle['units'],texts):
            payload=reviewed(bundle,unit);payload['records'][0]['revisions'][0]['text']=text
            session['text_reviews']['records'].extend(payload['records'])
        for unit in bundle['units']:
            decision=scope(bundle,session['text_reviews'],unit)['records'][0]
            decision['selected_visuals']=[unit['visuals'][0]['id']]
            session['unit_decisions']['records'].append(decision)
        cls.material=source_material(snapshots,bundle,assets)
        cls.pack=build_pack(cls.material,session,title='AUTOMATED TEST FIXTURE',version='0.1.0',mode='reviewed')
        cls.catalog={'schema_version':1,'kind':'study_source_catalog','pack_content_id':cls.pack['content_id'],'books':[], 'chapters':[],'units':[]}
        for n,entry in enumerate(cls.pack['entries']):
            book=f'book-{n}'
            cls.catalog['books'].append({'id':book,'source_id':entry['source_id'],'document_id':entry['document_id'],
                'title':'Synthetic source','subject':'Physics','class_level':12,'edition':f'fixture-{n}','language':'en',
                'publisher':'Original test author','source_role':'original_demo'})
            cls.catalog['chapters'].append({'book_id':book,'id':'chapter-1','title':'Synthetic chapter','order':1})
            cls.catalog['units'].append({'unit_key':entry['unit_key'],'book_id':book,'chapter_id':'chapter-1','printed_page_label':None})
        cls.path=cls.root/'library.sqlite3';cls.report=build(cls.pack,cls.catalog,cls.path)

    def test_catalog_and_lookup_preserve_scope_and_exact_unicode_source_text(self):
        library=Library(self.path);result=library.search('resistance current',book_id='book-0',chapter_id='chapter-1')
        self.assertEqual(result['status'],'source_matches');self.assertEqual(len(result['results']),1)
        match=result['results'][0];self.assertIn('NaCl H₂O C=C ρ',match['quote'])
        self.assertEqual(library.resolve_citation(match['citation'])['quote'],match['quote'])
        self.assertIsNone(match['source']['printed_page_label']);self.assertEqual(match['source']['physical_unit_number'],1)
        self.assertFalse(result['eligible_for_answer_index']);self.assertTrue(match['figures'])
        self.assertTrue(library.asset(match['source_preview']).startswith(b'\xff\xd8'))
        unit=library.read_unit(match['source']['unit_key'])
        self.assertIn(match['citation']['span_id'],unit['span_ids']);self.assertEqual(unit['figures'],match['figures'])

    def test_literal_mode_preserves_chemical_bonds_and_case(self):
        library=Library(self.path)
        self.assertEqual(library.search('C=C',mode='literal',book_id='book-1')['status'],'no_matches')
        self.assertEqual(library.search('C≡C',mode='literal',book_id='book-1')['status'],'source_matches')
        self.assertEqual(library.search('nacl',mode='literal')['status'],'no_matches')
        with self.assertRaisesRegex(LibraryError,'literal'):library.search('C=C')

    def test_missing_scope_and_empty_results_are_distinct_without_edition_fallback(self):
        library=Library(self.path)
        self.assertEqual(library.search('photosynthesis',book_id='book-0')['status'],'no_matches')
        for filters in [{'book_id':'missing'},{'edition':'missing'},{'class_level':11},{'subject':'Biology'}]:
            self.assertEqual(library.search('resistance',**filters)['status'],'scope_not_installed')
        self.assertEqual(len(library.search('resistance',edition='fixture-1')['results']),1)
        with self.assertRaises(LibraryError):library.search('resistance',chapter_id='chapter-1')

    def test_citations_reject_wrong_library_revision_and_outside_offsets(self):
        library=Library(self.path);citation=library.search('resistance')['results'][0]['citation']
        for key,value in [('library_id','wrong'),('pack_content_id','wrong'),('span_sha256','wrong'),('start',-1),('end',100000),('start',True)]:
            changed={**citation,key:value}
            with self.subTest(key=key),self.assertRaises(LibraryError):library.resolve_citation(changed)

    def test_draft_stale_catalog_cross_source_and_duplicates_cannot_install(self):
        draft=build_pack(self.material,self.pack['review_session'],title='Fixture',version='0.1.0',mode='draft')
        with self.assertRaisesRegex(LibraryError,'reviewed'):build(draft,self.catalog,self.root/'draft.sqlite3')
        for kind in ['pack','duplicate','source','missing','chapter']:
            catalog=copy.deepcopy(self.catalog)
            if kind=='pack':catalog['pack_content_id']='wrong'
            if kind=='duplicate':catalog['units'][1]=copy.deepcopy(catalog['units'][0])
            if kind=='source':catalog['books'][0]['document_id']='sha256:'+'0'*64
            if kind=='missing':catalog['units'].pop()
            if kind=='chapter':catalog['units'][0]['chapter_id']='absent'
            with self.subTest(kind=kind),self.assertRaises(LibraryError):build(self.pack,catalog,self.root/(kind+'.sqlite3'))

    def test_existing_files_are_preserved_and_runtime_is_read_only(self):
        before=self.path.read_bytes()
        with self.assertRaises(LibraryError):build(self.pack,self.catalog,self.path)
        Library(self.path).search('resistance');self.assertEqual(self.path.read_bytes(),before)
        with Library(self.path).connection() as connection,self.assertRaises(sqlite3.OperationalError):connection.execute('DELETE FROM spans')
        self.assertLess(self.report['bytes'],32*1024*1024)

    def test_tampered_source_text_and_preview_fail_before_display(self):
        for kind in ['span','asset']:
            path=self.root/(kind+'-tampered.sqlite3');path.write_bytes(self.path.read_bytes())
            with closing(sqlite3.connect(path)) as connection,connection:
                if kind=='span':
                    row=connection.execute('SELECT id,data FROM spans LIMIT 1').fetchone();data=json.loads(row[1]);data['text']='Injected'
                    connection.execute('UPDATE spans SET data=? WHERE id=?',(json.dumps(data),row[0]))
                else:connection.execute("UPDATE assets SET data=x'00'")
            library=Library(path)
            with self.assertRaises(LibraryError):
                if kind=='span':library.read_span(row[0])
                else:library.asset(self.pack['entries'][0]['source_preview'])

    def test_runtime_import_requires_no_ingestion_or_ml_packages(self):
        code="import sys;from study.library import Library;assert not any(x in sys.modules for x in ['ingestion','PIL','pdfplumber','torch']);print(Library(sys.argv[1]).search('resistance')['status'])"
        result=subprocess.run([sys.executable,'-c',code,str(self.path)],capture_output=True,text=True,check=True)
        self.assertIn('source_matches',result.stdout)

    def test_figure_only_units_remain_readable_without_indexing_excluded_text(self):
        session=copy.deepcopy(self.pack['review_session'])
        for record in session['text_reviews']['records']:
            revision=record['revisions'][0];revision.update(state='excluded',reason='Synthetic figure-only test scope',
                checks={'compared_with_source':False,'text_complete_for_region':False})
        latest={json.dumps([r[k] for k in ('source_id','document_id','page_number','region_id')],ensure_ascii=False,separators=(',',':')):r['revisions'][-1]
                for r in session['text_reviews']['records']}
        for decision in session['unit_decisions']['records']:
            for item in decision['text_review_snapshot']:item['revision']=latest[item['target']]
        pack=build_pack(self.material,session,title='Figure fixture',version='0.1.0',mode='reviewed')
        catalog=copy.deepcopy(self.catalog);catalog['pack_content_id']=pack['content_id']
        path=self.root/'figures.sqlite3';build(pack,catalog,path);library=Library(path)
        unit=library.read_unit(pack['entries'][0]['unit_key'])
        self.assertTrue(unit['figures']);self.assertEqual(unit['span_ids'],[])
        self.assertEqual(library.search('resistance')['status'],'no_matches')


if __name__=='__main__':unittest.main()
