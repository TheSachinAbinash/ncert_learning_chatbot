"""Canonical structures survive review, compilation, exact lookup and updates."""

import base64
import copy
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import unittest

from ingestion import canonical_content as cc
from ingestion.demo_canonical import fixture,STAMP,REVIEWER
from ingestion.library_builder import build
from ingestion.inspect_pdf import InspectionError
from study.library import Library,LibraryError

ROOT=Path(__file__).resolve().parents[2]


class CanonicalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        parent=ROOT/'tmp/canonical-tests';parent.mkdir(parents=True,exist_ok=True)
        cls.temp=tempfile.TemporaryDirectory(dir=parent);cls.addClassCleanup(cls.temp.cleanup)
        cls.root=Path(cls.temp.name);cls.source,cls.content,cls.reviews,cls.assets,cls.pack,cls.catalog=fixture(cls.root/'source')
        cls.path=cls.root/'library.sqlite3';build(cls.pack,cls.catalog,cls.path)

    def install(self,content,reviews,name,source=None,assets=None):
        pack=cc.build_pack(source or self.source,content,reviews,self.assets if assets is None else assets,mode='reviewed')
        catalog={**self.catalog,'pack_content_id':pack['content_id']};path=self.root/(name+'.sqlite3');build(pack,catalog,path)
        return pack,Library(path)

    def rebind(self,content,reviews):
        cc.refresh(content);by_id={b['id']:b for b in content['blocks']}
        for r in reviews['records']:
            r['block_revision']=by_id[r['block_id']]['revision_id'];r['linked_revisions']=cc.linked_revisions(content,by_id[r['block_id']])

    def test_table_row_has_reviewed_headers_values_and_independent_exact_citations(self):
        library=Library(self.path);result=library.search('Iron Resistance',book_id='original-canonical')
        self.assertEqual(result['schema_version'],3);row=next(r for r in result['results'] if r['structure']['kind']=='table')
        self.assertEqual(row['structure']['row'],2)
        self.assertEqual([c['excerpt']['quote'] for c in row['components']],['Material','Resistance','Iron','20'])
        self.assertEqual([c['role'] for c in row['components']],['header','header','header','value'])
        self.assertEqual(row['excerpts'][0],{'quote':row['quote'],'citation':row['citation']})
        for excerpt in row['excerpts']:self.assertEqual(library.resolve_citation(excerpt['citation'])['quote'],excerpt['quote'])
        self.assertNotIn('Iron Resistance 20',row['quote'])
        block=library.read_block(row['structure']['block_id']);self.assertEqual(block['table']['header_rows'],[0])
        self.assertFalse(library.read_unit(row['source']['unit_key'])['raw_table_candidates'])

    def test_table_component_order_uses_coordinates_after_source_cells_are_reordered(self):
        content=copy.deepcopy(self.content);reviews=copy.deepcopy(self.reviews)
        next(b for b in content['blocks'] if b['kind']=='table')['table']['cells'].reverse()
        self.rebind(content,reviews);_,library=self.install(content,reviews,'reordered-cells')
        row=next(r for r in library.search('Iron Resistance')['results'] if r['structure']['kind']=='table')
        self.assertEqual([c['excerpt']['quote'] for c in row['components']],['Material','Resistance','Iron','20'])

    def test_reviewed_cell_correction_survives_pack_compile_without_raw_candidate_leakage(self):
        content=copy.deepcopy(self.content);reviews=copy.deepcopy(self.reviews)
        table=next(b for b in content['blocks'] if b['kind']=='table');cell=table['table']['cells'][-1]
        cell['text']='2O';cc.refresh(content)
        with self.assertRaisesRegex(InspectionError,'stale'):cc.build_pack(self.source,content,reviews,self.assets,mode='reviewed')
        cell['text']='20';self.rebind(content,reviews)
        pack,library=self.install(content,reviews,'corrected-cell')
        self.assertEqual(next(b for b in pack['content']['blocks'] if b['kind']=='table')['table']['cells'][-1]['text'],'20')
        row=next(r for r in library.search('Iron Resistance')['results'] if r['structure']['kind']=='table')
        self.assertIn('20',[e['quote'] for e in row['excerpts']]);self.assertEqual(library.search('2O',mode='literal')['status'],'no_matches')

    def test_vector_figure_original_pixels_caption_and_equation_context_are_accessible(self):
        library=Library(self.path);figure=next(b for b in self.content['blocks'] if b['kind']=='figure')
        value=library.read_block(figure['id']);caption=value['linked_blocks'][0]['block']
        self.assertEqual(caption['text'],'Fig. 1: Original circuit.')
        self.assertEqual(next(l['block']['text'] for l in value['linked_blocks'] if l['relation']=='figure_number'),'Fig. 1')
        payload=next(a for a in self.assets if a['path']==figure['asset']['path'])
        self.assertEqual(library.asset(figure['asset']['path']),base64.b64decode(payload['data_base64']))
        self.assertEqual(figure['asset']['preparation']['source_geometry']['rotation_cw'],0)
        match=library.search('Original circuit')['results'][0];self.assertEqual(match['figures'][0]['id'],figure['id'])
        equation=next(b for b in self.content['blocks'] if b['kind']=='equation');context=library.read_block(equation['id'])
        self.assertEqual({e['relation'] for e in context['linked_blocks']},{'defines','units','conditions','worked_example'})
        self.assertEqual(next(e for e in context['linked_blocks'] if e['relation']=='worked_example')['block']['source']['physical_unit_number'],2)

    def test_untranscribed_equation_keeps_original_crop_and_is_not_invented_search_text(self):
        content=copy.deepcopy(self.content);reviews=copy.deepcopy(self.reviews)
        equation=next(b for b in content['blocks'] if b['kind']=='equation')
        equation['bbox']=[.08,.21,.24,.24];equation['text']=None;equation['unresolved']=['transcription_unresolved']
        unit=content['units'][0];content,assets=cc.attach_regions(cc.refresh(content),{unit['unit_key']:self.root/'source/original.pdf'})
        self.rebind(content,reviews);pack,library=self.install(content,reviews,'equation-crop',assets=assets)
        equation=next(b for b in content['blocks'] if b['kind']=='equation')
        self.assertIsNone(library.read_block(equation['id'])['text']);self.assertTrue(library.asset(equation['asset']['path']))
        self.assertEqual(library.search('V = I R',mode='literal')['status'],'no_matches')
        self.assertFalse(any(c['unassigned_ranges'] for c in pack['coverage']))

    def test_logical_bookmarks_survive_repack_while_old_citations_never_retarget(self):
        old=Library(self.path);block=next(b for b in self.content['blocks'] if b['kind']=='equation')
        unit=next(u for u in self.content['units'] if u['unit_key']==block['unit_key'])
        bookmark={k:unit[k] for k in ['source_id','document_id']};bookmark.update(block_id=block['id'],revision_id=block['revision_id'])
        old_citation=old.search('V = I R',mode='literal')['results'][0]['citation']
        source=copy.deepcopy(self.source)
        from ingestion.content_pack import build_pack
        source=build_pack(source['source_material'],source['review_session'],title=source['title'],version='0.1.1',mode='reviewed')
        pack,new=self.install(self.content,self.reviews,'repacked',source=source)
        self.assertNotEqual(pack['content_id'],self.pack['content_id']);self.assertEqual(new.resolve_bookmark(bookmark)['status'],'unchanged')
        with self.assertRaisesRegex(LibraryError,'another library'):new.resolve_citation(old_citation)
        self.assertEqual(old.resolve_citation(old_citation)['quote'],'V = I R')
        changed=copy.deepcopy(self.content);reviews=copy.deepcopy(self.reviews);next(b for b in changed['blocks'] if b['id']==block['id'])['text']='V = I R (authored correction)'
        self.rebind(changed,reviews);_,newer=self.install(changed,reviews,'changed-block')
        self.assertEqual(newer.resolve_bookmark(bookmark)['status'],'revised')

    def test_source_edits_missing_coverage_stale_decisions_and_bad_assets_are_rejected(self):
        for kind in ['source','coverage','stale','asset','false_approval','link','empty_text']:
            content=copy.deepcopy(self.content);reviews=copy.deepcopy(self.reviews);assets=copy.deepcopy(self.assets)
            if kind=='source':content['units'][0]['source_binding']['checkpoint_sha256']='0'*64;cc.refresh(content)
            if kind=='coverage':
                block=next(b for b in content['blocks'] if b['source_ranges'] and b['kind']=='paragraph');block['source_ranges']=[];self.rebind(content,reviews)
            if kind=='stale':content['blocks'][0]['text']='Changed';cc.refresh(content)
            if kind=='empty_text':content['blocks'][0]['text']='';self.rebind(content,reviews)
            if kind=='asset':assets[0]['data_base64']=base64.b64encode(b'not the original crop').decode()
            if kind=='false_approval':content['eligible_for_answer_index']=True
            if kind=='link':
                caption=next(b for b in content['blocks'] if b['kind']=='caption');r=next(r for r in reviews['records'] if r['block_id']==caption['id']);r['state']='excluded';r['checks']={k:False for k in cc.CHECKS}
            with self.subTest(kind=kind),self.assertRaises(InspectionError):cc.build_pack(self.source,content,reviews,assets,mode='reviewed')

    def test_unchanged_builds_do_not_duplicate_blocks_and_data_tampering_is_detected(self):
        _,other=self.install(self.content,self.reviews,'identical')
        old=Library(self.path)
        self.assertEqual(old.id,other.id)
        with other.connection() as connection:
            self.assertEqual(connection.execute('SELECT count(*) FROM blocks').fetchone()[0],len(cc.review_states(self.content,self.reviews))-3)
        path=self.root/'tampered.sqlite3';shutil.copyfile(self.path,path)
        with sqlite3.connect(path) as connection:connection.execute("UPDATE content_views SET text='invented'")
        with self.assertRaisesRegex(LibraryError,'checksum'):Library(path).search('Resistance',mode='literal')

    def test_legacy_structures_adapter_retains_unknown_slots_and_rejects_wrong_viewports(self):
        from ingestion.structures import fingerprint
        unit=self.content['units'][0];raw={'id':'manual-vector','bbox':[90,310,310,420],'role':'figure','caption':None}
        raw['record_sha256']=fingerprint(raw)
        table={'id':'old-table','bbox':[50,85,420,170],'rows':2,'columns':2,
               'cells':[{'row':0,'column':0,'text':'Header'},{'row':0,'column':1,'text':None},{'row':1,'column':0,'text':''},{'row':1,'column':1,'text':'20'}]}
        table['record_sha256']=fingerprint(table)
        manifest={'schema_version':1,'kind':'source_structure_candidates','eligible_for_answer_index':False,'documents':[
            {'source':{'id':unit['source_id']},'document_id':unit['document_id'],'pages':[
                {'page_number':1,'width_points':600,'height_points':800,'tables':[table],'visual_regions':[raw]}]}]}
        imported=cc.from_structures(self.content,manifest);candidate=next(b for b in imported['blocks'] if b['anchor']=='legacy-old-table')
        self.assertEqual([c['text'] for c in candidate['table']['cells']],['Header',None,'','20'])
        self.assertTrue(all(c['state']=='unresolved' for c in candidate['table']['cells']))
        self.assertIn('table_topology',candidate['unresolved'])
        changed=copy.deepcopy(self.content);changed['units'][0]['source_geometry']['display_to_pdf']=[1,0,0,-1,10,800]
        with self.assertRaisesRegex(InspectionError,'viewport rebase'):cc.from_structures(cc.refresh(changed),manifest)

    def test_lookup_keeps_empty_missing_and_merged_slots_explicit(self):
        for name,state,value in [('empty','empty',''),('missing','missing',None),('merged','covered',None)]:
            content=copy.deepcopy(self.content);reviews=copy.deepcopy(self.reviews)
            table=next(b for b in content['blocks'] if b['kind']=='table');cell=table['table']['cells'][-1]
            cell['state']=state;cell['text']=value
            if state=='covered':
                table['table']['cells'][-2]['column_span']=2;cell.update(row_span=None,column_span=None,covered_by=[2,0])
            self.rebind(content,reviews);_,library=self.install(content,reviews,'slots-'+name)
            row=next(r for r in library.search('Iron Resistance')['results'] if r['structure']['kind']=='table')
            displayed=next(c for c in row['components'] if c.get('row')==2 and c.get('column')==1)
            self.assertEqual(displayed['state'],state);self.assertIsNone(displayed['excerpt'])
            self.assertEqual(displayed['covered_by'],[2,0] if state=='covered' else None)

    def test_canonical_paragraph_keeps_distant_matches_and_codepoint_citations(self):
        content=copy.deepcopy(self.content);reviews=copy.deepcopy(self.reviews)
        block=next(b for b in content['blocks'] if b['kind']=='paragraph' and b['text'].startswith('Resistance'))
        block['text']='🧪 Voltage '+('original fixture filler '*70)+'resistance at the end.'
        self.rebind(content,reviews);_,library=self.install(content,reviews,'distant-canonical')
        match=next(r for r in library.search('voltage resistance')['results'] if r['structure']['block_id']==block['id'])
        self.assertEqual(len(match['excerpts']),2)
        for word in ['Voltage','resistance']:self.assertIn(word,' '.join(e['quote'] for e in match['excerpts']))
        self.assertEqual(match['components'][0]['excerpts'],match['excerpts'])
        for excerpt in match['excerpts']:self.assertEqual(library.resolve_citation(excerpt['citation'])['quote'],excerpt['quote'])

    def test_literal_lookup_does_not_match_across_assembled_cells(self):
        library=Library(self.path)
        self.assertEqual(library.search('Resistance\nIron',mode='literal')['status'],'no_matches')
        self.assertEqual(library.search('V = I R',mode='literal')['status'],'source_matches')

    def test_cross_page_continuation_preserves_source_page_and_offsets(self):
        content=copy.deepcopy(self.content);reviews=copy.deepcopy(self.reviews)
        paragraphs=[b for b in content['blocks'] if b['kind']=='paragraph']
        first=next(b for b in paragraphs if b['unit_key']==content['units'][0]['unit_key'] and b['text'].startswith('Resistance'))
        later=next(b for b in paragraphs if b['unit_key']==content['units'][1]['unit_key'])
        first['links'].append({'relation':'continues','block_id':later['id']});self.rebind(content,reviews)
        _,library=self.install(content,reviews,'continuation');block=library.read_block(first['id'])
        continued=next(l['block'] for l in block['linked_blocks'] if l['relation']=='continues')
        self.assertEqual(continued['source']['physical_unit_number'],2);self.assertEqual(continued['source_ranges'],later['source_ranges'])

    def test_raster_source_crop_preserves_exif_and_installs_without_any_transcription(self):
        from PIL import Image,ImageDraw
        from ingestion.jobs import JobStore
        from ingestion.unit_review import build_bundle,empty_session
        from ingestion.content_pack import source_material,build_pack
        from ingestion.review import IDENTITY
        root=self.root/'raster';root.mkdir();path=root/'source.png'
        pixels=Image.new('RGB',(80,48),'white');ImageDraw.Draw(pixels).rectangle((10,10,60,35),outline='black');exif=pixels.getexif();exif[274]=6;pixels.save(path,exif=exif);pixels.close()
        store=JobStore(root/'jobs.sqlite3');job=store.create(path);store.run(job);snapshot,blobs=store.snapshot(job)
        bundle=build_bundle([snapshot]);session=empty_session(bundle);target=bundle['targets'][0];unit=bundle['units'][0]
        record={k:target[k] for k in IDENTITY};record.update(eligible_for_answer_index=False,revisions=[{'revision':1,'state':'excluded','text':'',
            'reviewer':REVIEWER,'reason':'Original visual-only fixture, no source text.','updated_at':STAMP,
            'checks':{'compared_with_source':False,'text_complete_for_region':False},'eligible_for_answer_index':False}])
        session['text_reviews']['records']=[record]
        from ingestion.tests.test_unit_review import scope
        session['unit_decisions']=scope(bundle,session['text_reviews'],unit)
        session['unit_decisions']['records'][0]['selected_visuals']=['image']
        material=source_material([snapshot],bundle,{f'{job}/{name}':data for name,data in blobs.items()})
        source=build_pack(material,session,title='Original raster-only fixture',version='0.1.0',mode='reviewed')
        content=cc.from_pack(source);content['blocks'][0]['unresolved']=[]
        content,assets=cc.attach_regions(cc.refresh(content),{unit['key']:path});block=content['blocks'][0]
        decisions=cc.empty_decisions();decisions['records']=[{'block_id':block['id'],'block_revision':block['revision_id'],'linked_revisions':[],'state':'included',
            'reviewer':REVIEWER,'reason':'Original automated raster fixture.','checks':{k:True for k in cc.CHECKS},'updated_at':STAMP,'eligible_for_answer_index':False}]
        pack=cc.build_pack(source,content,decisions,assets,mode='reviewed')
        self.assertEqual(block['asset']['preparation']['source_geometry']['orientation_applied'],6)
        self.assertEqual(block['asset']['preparation']['input_size'],[48,80])
        catalog=copy.deepcopy(self.catalog);catalog['pack_content_id']=pack['content_id'];catalog['books'][0].update(source_id=unit['source']['id'],document_id=unit['document_id'])
        catalog['units']=[{**catalog['units'][0],'unit_key':unit['key']}]
        output=root/'library.sqlite3';build(pack,catalog,output);library=Library(output)
        self.assertTrue(library.asset(block['asset']['path']));self.assertEqual(library.search('text')['status'],'no_matches')

    def test_related_text_edit_invalidates_relationship_review_without_cyclic_hashes(self):
        content=copy.deepcopy(self.content);reviews=copy.deepcopy(self.reviews)
        example=next(b for b in content['blocks'] if b['kind']=='worked_example');example['text']+=' Authored update.';cc.refresh(content)
        record=next(r for r in reviews['records'] if r['block_id']==example['id']);record['block_revision']=example['revision_id']
        record['linked_revisions']=cc.linked_revisions(content,example)
        with self.assertRaisesRegex(InspectionError,'Related content changed'):cc.build_pack(self.source,content,reviews,self.assets,mode='reviewed')

    def test_partial_structure_review_can_be_saved_as_draft_but_cannot_install(self):
        reviews=copy.deepcopy(self.reviews);equation=next(b for b in self.content['blocks'] if b['kind']=='equation')
        reviews['records']=[r for r in reviews['records'] if r['block_id']==equation['id']]
        draft=cc.build_pack(self.source,self.content,reviews,self.assets)
        self.assertTrue(cc.validate_canonical_pack(draft));self.assertTrue(any(r['unassigned_ranges'] for r in draft['coverage']))
        with self.assertRaisesRegex(InspectionError,'still needs'):cc.build_pack(self.source,self.content,reviews,self.assets,mode='reviewed')

    @unittest.skipUnless(shutil.which('node'),'Node required for canonical source conformance')
    def test_javascript_seal_and_review_policy_agree_with_python_on_actual_original_fixture(self):
        script="""const fs=require('node:fs'),api=require('./ingestion/ui/canonical-content.js');const x=JSON.parse(fs.readFileSync(0,'utf8'));(async()=>{await api.reviews(x.content,x.reviews);process.stdout.write(JSON.stringify(await api.seal(x.content)));})().catch(e=>{process.stderr.write(e.stack);process.exitCode=1;});"""
        result=subprocess.run([shutil.which('node'),'-e',script],cwd=ROOT,input=json.dumps({'content':self.content,'reviews':self.reviews}),text=True,encoding='utf-8',capture_output=True,check=True)
        self.assertEqual(json.loads(result.stdout),self.content)

    def test_shared_canonical_conformance_vectors(self):
        fixture=json.loads((ROOT/'contracts/canonical-conformance.json').read_text(encoding='utf-8'))
        for vector in fixture['hash_vectors']:self.assertEqual(cc.sha(vector['value']),vector['sha256'])
        for case in fixture['cases']:
            content=copy.deepcopy(fixture['content']);reviews=copy.deepcopy(fixture['reviews'])
            for patch in case['patches']:
                value=content if patch['root']=='content' else reviews
                for key in patch['path'][:-1]:value=value[key]
                value[patch['path'][-1]]=copy.deepcopy(patch['value'])
            try:
                if case['seal']:
                    cc.refresh(content)
                    revisions={b['id']:b['revision_id'] for b in content['blocks']}
                    if case['phase']=='reviews':
                        for record in reviews['records']:
                            record['block_revision']=revisions[record['block_id']]
                            record['linked_revisions']=cc.linked_revisions(content,next(b for b in content['blocks'] if b['id']==record['block_id']))
                cc.validate_content(content)
                if case['phase']=='reviews':cc.review_states(content,reviews)
                accepted=True
            except (InspectionError,KeyError,TypeError):accepted=False
            with self.subTest(case=case['name']):self.assertEqual(accepted,case['expected'])


if __name__=='__main__':unittest.main()
