"""Original full-book controls and harmless bounded-process failure injection."""
import copy
import errno
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from reportlab.pdfgen import canvas

from ingestion.documents import DocumentStore, MAX_UNITS, file_hash
from ingestion.fixtures import write_fixtures
from ingestion.inspect_pdf import InspectionError
from ingestion.supervisor import WorkerFailure, WorkerCancelled, run_worker
from ingestion.unit_review import build_bundle, sha


class DocumentTests(unittest.TestCase):
    def setUp(self):
        parent = Path(__file__).resolve().parents[2]/'tmp/document-tests'
        parent.mkdir(parents=True,exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=parent); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.paths = write_fixtures(self.root/'inputs')
        self.store = DocumentStore(self.root/'audit.sqlite3',stage_root=self.root/'staged')

    def book(self, count=84):
        path = self.root/'original-book.pdf'
        pdf = canvas.Canvas(str(path),pagesize=(240,240),invariant=1)
        for n in range(1,count+1):
            pdf.drawString(20,200,f'Original fixture physical page {n}')
            pdf.showPage()
        pdf.save()
        return path

    def test_long_original_multiple_batches_keep_identity_numbers_and_review_projection(self):
        source = self.book()
        job = self.store.create(source,units=[2,81,84])
        self.assertEqual(self.store.create(source,units=[2,81,84]),job)
        staged = next(self.store.sources.glob('*.pdf'))
        before = staged.stat().st_mtime_ns
        first = self.store.run(job,max_units=1)
        pinned = first['units'][0]['sha256']
        # No access to original required between batches.
        source.unlink()
        result = self.store.run(job)
        self.assertEqual(result['state'],'awaiting_review')
        self.assertEqual(result['units'][0]['sha256'],pinned)
        self.assertEqual([u['number'] for u in result['units']],[2,81,84])
        self.assertEqual([u['attempts'] for u in result['units']],[1,1,1])
        self.assertEqual(staged.stat().st_mtime_ns,before)
        snapshot,assets = self.store.snapshot(job,units=[81,84])
        self.assertEqual(snapshot['source_units'],84)
        self.assertTrue(all(r['document_id']==result['document_id'] for r in snapshot['results']))
        bundle = build_bundle([snapshot]); self.assertEqual(len(bundle['units']),2)
        self.assertTrue(any('physical page 81' in t['text'] for t in bundle['targets']))
        self.assertTrue(all(u['checkpoint_sha256']==sha(r) for u,r in zip(bundle['units'],snapshot['results'])))
        self.assertIn('unit-081.jpg',assets)
        coverage = self.store.coverage(job)
        self.assertEqual(len(coverage['pages']),84)
        self.assertEqual(coverage['selection_scope'],'selected_units')
        self.assertTrue(coverage['extraction_complete'])
        self.assertFalse(coverage['full_document_extraction_complete'])
        self.assertEqual(coverage['pages'][0]['processing'],'unselected')
        self.assertTrue(all(p['review']=='unreviewed' for p in coverage['pages'] if p['selected']))
        self.assertTrue(all(u['metrics']['peak_memory_bytes']>0 for u in result['units']))
        self.assertEqual(self.store.storage()['worker_temporary_bytes'],0)

    def test_full_long_original_accounts_for_every_page_and_retries_do_not_duplicate(self):
        job = self.store.create(self.book(81))
        first = self.store.run(job,max_units=80)
        self.assertEqual(first['state'],'paused')
        final = self.store.run(job)
        self.assertEqual(final['state'],'awaiting_review')
        coverage = self.store.coverage(job)
        self.assertTrue(coverage['full_document_extraction_complete'])
        self.assertEqual([p['number'] for p in coverage['pages']],list(range(1,82)))
        self.assertTrue(all(p['processing']=='succeeded' for p in coverage['pages']))
        before = self.store.storage()
        self.store.run(job,retry_failed=True)
        self.assertEqual(self.store.storage(),before)
        self.assertTrue(all(u['attempts']==1 for u in self.store.status(job)['units']))
        evidence = os.environ.get('NCERT_R4_EVIDENCE')
        if evidence:
            target = Path(evidence); target.mkdir(parents=True,exist_ok=True)
            import shutil
            shutil.copyfile(self.root/'original-book.pdf',target/'original-81-pages.pdf')
            (target/'coverage.json').write_text(json.dumps(coverage,indent=2),encoding='utf-8')
            measured = {'kind':'authored_full_document_control','source_sha256':file_hash(self.root/'original-book.pdf'),
                'units':81,'before_release':before,'unit_metrics':[u['metrics'] for u in final['units']],
                'peak_worker_memory_bytes':max(u['metrics']['peak_memory_bytes'] for u in final['units']),
                'peak_worker_temporary_bytes':max(u['metrics']['peak_temporary_bytes'] for u in final['units']),
                'total_worker_seconds':sum(u['metrics']['wall_seconds'] for u in final['units']),
                'all_page_outcomes_recorded':True,'attempts_all_one_after_retry':True,
                'limitations':['Authored short native-text pages, not representative textbook/scanned/PPTX stress.',
                               'Worker memory excludes controller and an external model server; file samples can miss brief peaks.']}
            self.store.release_source(job)
            measured['after_release'] = self.store.storage()
            (target/'resources.json').write_text(json.dumps(measured,indent=2),encoding='utf-8')

    def test_hard_timeout_crash_and_mid_worker_cancellation_preserve_committed_units(self):
        job = self.store.create(self.paths[2])
        first = self.store.run(job,max_units=1); pinned = first['units'][0]['sha256']
        worker = self.store.worker
        def fault(request,**kwargs):
            request = {**request,'action':'test_stall'}
            return worker(request,**kwargs)
        self.store.deadline = .25
        with patch.object(self.store,'worker',side_effect=fault):
            failed = self.store.run(job,max_units=1)
        self.assertIn('deadline',failed['units'][1]['error'])
        self.assertEqual(failed['units'][0]['sha256'],pinned)
        self.store.deadline = 60
        def crash(request,**kwargs): return worker({**request,'action':'test_crash'},**kwargs)
        with patch.object(self.store,'worker',side_effect=crash):
            failed = self.store.run(job,max_units=1,retry_failed=True)
        self.assertIn('exit 17',failed['units'][1]['error'])
        def cancel(request,**kwargs):
            count = 0
            def requested():
                nonlocal count
                count += 1
                if count==4: self.store.request(job,'cancel')
                return self.store.cancelled(job)
            return worker({**request,'action':'test_stall'},cancelled=requested)
        with patch.object(self.store,'worker',side_effect=cancel):
            stopped = self.store.run(job,max_units=1,retry_failed=True)
        self.assertEqual(stopped['state'],'cancelled')
        self.assertEqual(stopped['units'][1]['state'],'pending')
        self.assertEqual(stopped['units'][0]['sha256'],pinned)
        with self.assertRaisesRegex(InspectionError,'cancelled'): self.store.run(job)
        self.store.request(job,'resume')
        self.assertEqual(self.store.run(job)['state'],'awaiting_review')
        self.assertEqual(self.store.storage()['worker_temporary_bytes'],0)

    def test_interrupted_controller_retries_only_uncommitted_unit(self):
        job = self.store.create(self.paths[2]); checkpoint = self.store.checkpoint
        def interrupt(job,number,*args):
            if number==2: raise KeyboardInterrupt()
            return checkpoint(job,number,*args)
        with patch.object(self.store,'checkpoint',side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            self.store.run(job)
        before = self.store.status(job)
        self.assertEqual(before['state'],'interrupted')
        final = self.store.run(job)
        self.assertEqual([u['attempts'] for u in final['units']],[1,2,1])
        self.assertEqual(final['units'][0]['sha256'],before['units'][0]['sha256'])

    def test_enospc_after_asset_insert_rolls_back_entire_unit_and_retries(self):
        job = self.store.create(self.paths[2]); first = self.store.run(job,max_units=1)
        def full(db,value): raise sqlite3.OperationalError('database or disk is full (simulated)')
        with patch.object(self.store,'put_value',side_effect=full):
            failed = self.store.run(job,max_units=1)
        self.assertEqual(failed['units'][0]['sha256'],first['units'][0]['sha256'])
        self.assertIn('disk is full',failed['units'][1]['error'])
        with self.store.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM assets WHERE job=? AND number=2",(job,)).fetchone()[0],0)
        self.assertEqual(self.store.run(job,retry_failed=True)['state'],'awaiting_review')

    def test_cas_deduplicates_stage_and_final_assets_and_long_raw_text(self):
        job = self.store.create(self.paths[0])
        with self.store.connection() as db:
            db.execute("UPDATE units SET state='running' WHERE job=?",(job,))
        raw = 'original raw candidate '*1024
        result = {'unit_number':1,'eligible_for_answer_index':False,'raw_response_json':raw}
        asset = {'unit-001.jpg':b'original-fixture-asset'}
        self.store.write_stage(job,1,'native',result,asset)
        self.store.write_stage(job,1,'vision-01',result,asset)
        self.store.checkpoint(job,1,copy.deepcopy(result),asset,{})
        with self.store.connection() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM blobs WHERE data=?',(asset['unit-001.jpg'],)).fetchone()[0],1)
            self.assertEqual(db.execute('SELECT count(*) FROM blobs WHERE data=?',(raw.encode(),)).fetchone()[0],1)
            self.assertEqual(db.execute('SELECT count(*) FROM assets').fetchone()[0],3)
        self.assertEqual(self.store.read_stage(job,1,'native')[0],result)
        snapshot,_ = self.store.snapshot(job,units=[1])
        self.assertNotIn('stage_audit',snapshot)

    def test_source_release_honors_other_job_reference_and_restage_reuses_history(self):
        source = self.book()
        a = self.store.create(source,units=[1]); b = self.store.create(source,units=[81])
        self.store.run(a)
        pinned = self.store.status(a)['units'][0]['sha256']
        self.store.release_source(a)
        self.assertTrue(self.store.status(b)['staging']['source_cached'])
        self.store.release_source(b)
        self.assertEqual(self.store.storage()['staged_source_bytes'],0)
        with self.assertRaisesRegex(InspectionError,'released'): self.store.run(a)
        self.assertEqual(self.store.create(source,units=[1]),a)
        self.store.run(a)
        self.assertEqual(self.store.status(a)['units'][0]['sha256'],pinned)
        self.assertEqual(self.store.status(a)['units'][0]['attempts'],1)

    def test_staging_corruption_cannot_replace_history(self):
        job = self.store.create(self.paths[2]); first = self.store.run(job,max_units=1)
        staged = next(self.store.sources.glob('*.pdf')); staged.write_bytes(b'damaged')
        with self.assertRaisesRegex(InspectionError,'fingerprint'): self.store.run(job)
        self.assertEqual(self.store.status(job)['state'],'source_required')
        self.assertEqual(self.store.status(job)['units'][0]['sha256'],first['units'][0]['sha256'])
        with self.assertRaisesRegex(InspectionError,'fingerprint'): self.store.create(self.paths[2])

    def test_partial_stage_enospc_cleanup_and_crash_recovery(self):
        partial = self.store.sources/('a'*64+'.pdf.partial'); partial.write_bytes(b'partial')
        orphan = self.store.work/'run-original-fixture'; orphan.mkdir(); (orphan/'request.json').write_text('{}')
        job = self.store.create(self.paths[0])
        self.assertFalse(partial.exists()); self.assertFalse(orphan.exists())
        other = self.paths[2]
        original = Path.open
        def full(path,*args,**kwargs):
            if path.name.endswith('.partial') and args and args[0]=='xb':
                raise OSError(errno.ENOSPC,'No space left (simulated)')
            return original(path,*args,**kwargs)
        with patch.object(Path,'open',full), self.assertRaises(OSError): self.store.create(other)
        self.assertEqual(list(self.store.sources.glob('*.partial')),[])
        self.assertEqual(self.store.status(job)['state'],'queued')

    def test_failed_export_is_atomic_and_blob_corruption_is_detected(self):
        job = self.store.create(self.paths[0]); self.store.run(job)
        output = self.root/'published'
        from ingestion.documents import atomic_file
        def full(path,data):
            if path.name=='job.json': raise OSError(errno.ENOSPC,'No space left (simulated)')
            return atomic_file(path,data)
        with patch('ingestion.documents.atomic_file',side_effect=full), self.assertRaises(OSError):
            self.store.export(job,output,units=[1])
        self.assertFalse(output.exists()); self.assertEqual(list(self.root.glob('.document-export-*')),[])
        self.store.export(job,output,units=[1])
        with self.assertRaises(FileExistsError): self.store.export(job,output,units=[1])
        with self.store.connection() as db:
            pointer = db.execute('SELECT result FROM units WHERE job=?',(job,)).fetchone()[0]
            db.execute('UPDATE blobs SET data=? WHERE sha=?',(b'corrupt',pointer))
        with self.assertRaisesRegex(InspectionError,'checksum'): self.store.snapshot(job,units=[1])

    def test_runtime_changes_do_not_reuse_checkpoints_and_limits_are_explicit(self):
        job = self.store.create(self.paths[2]); self.store.run(job,max_units=1)
        with patch('ingestion.documents.MAX_UNITS',799):
            with self.assertRaisesRegex(InspectionError,'runtime changed'): self.store.run(job)
        for units in ([0],[1,1],[True],[99]):
            with self.assertRaises(InspectionError): self.store.create(self.paths[2],units=units)
        with self.assertRaisesRegex(InspectionError,'stage-root'): DocumentStore(self.root/'other.sqlite3')
        with self.assertRaisesRegex(InspectionError,'pinned'): DocumentStore(self.store.path,stage_root=self.root/'other-root')
        with self.assertRaisesRegex(InspectionError,'1–80'): self.store.run(job,max_units=81)
        with self.assertRaisesRegex(InspectionError,'unselected'): self.store.snapshot(job,units=[99])

    def test_cleanup_only_removes_unreferenced_owned_sources(self):
        job = self.store.create(self.paths[0])
        other = self.store.sources/('b'*64+'.pdf'); other.write_bytes(b'original orphan fixture')
        unrelated = self.store.sources/'keep.txt'; unrelated.write_bytes(b'keep')
        report = self.store.cleanup()
        self.assertEqual(report['removed_unreferenced_sources'],[other.name])
        self.assertTrue(unrelated.exists()); self.assertTrue(self.store.status(job)['staging']['source_cached'])
        with self.assertRaisesRegex(InspectionError,'another database'):
            DocumentStore(self.root/'second.sqlite3',stage_root=self.store.root)

    def test_original_regions_are_supervised_cached_and_keep_canonical_identity(self):
        from ingestion.content_pack import source_material, build_pack
        from ingestion.unit_review import empty_session
        from ingestion import canonical_content as cc
        job = self.store.create(self.book(),units=[81]); self.store.run(job)
        snapshot,assets = self.store.snapshot(job,units=[81]); bundle = build_bundle([snapshot])
        material = source_material([snapshot],bundle,{f'{job}/{name}':data for name,data in assets.items()})
        pack = build_pack(material,empty_session(bundle),title='Original authored region control',version='0.1.0')
        content = cc.from_pack(pack); unit = content['units'][0]
        figure = cc.make_block(unit,'original-vector','figure',100,bbox=[0,.05,1,.3]); figure['unresolved']=['original_crop_required']
        content['blocks'].append(figure); cc.refresh(content)
        first, blobs = self.store.canonical_regions(job,content)
        self.assertEqual(first['blocks'][-1]['id'],figure['id'])
        self.assertNotEqual(first['blocks'][-1]['revision_id'],figure['revision_id'])
        self.assertEqual(first['blocks'][-1]['asset']['source_document_id'],snapshot['document_id'])
        self.assertEqual(first['units'][0]['unit_number'],81)
        with patch.object(self.store,'worker',side_effect=AssertionError('Cached crop was rerendered')):
            second, same = self.store.canonical_regions(job,content)
        self.assertEqual(first,second); self.assertEqual(blobs,same)
        with self.assertRaisesRegex(InspectionError,'physical page'):
            self.store.regions(job,[{'id':'a'*64,'unit_number':80,'bbox':[0,0,1,1]}])
        self.assertEqual(self.store.storage()['worker_temporary_bytes'],0)

    def test_coverage_accepts_only_validated_source_bound_reviewed_packs(self):
        from ingestion.content_pack import source_material, build_pack
        from ingestion.unit_review import empty_session
        from ingestion.tests.test_unit_review import reviewed, scope
        job = self.store.create(self.paths[2],units=[1,2]); self.store.run(job)
        snapshot,assets = self.store.snapshot(job,units=[1,2]); bundle = build_bundle([snapshot])
        material = source_material([snapshot],bundle,{f'{job}/{name}':data for name,data in assets.items()})
        session = empty_session(bundle)
        for unit in bundle['units']:
            session['text_reviews']['records'].extend(reviewed(bundle,unit)['records'])
            session['unit_decisions']['records'].extend(scope(bundle,session['text_reviews'],unit)['records'])
        excluded = session['unit_decisions']['records'][1]
        excluded.update(state='excluded',reason='Original authored test exclusion; not curriculum review.',checks={k:False for k in excluded['checks']})
        pack = build_pack(material,session,title='Original authored review coverage',version='0.1.0',mode='reviewed')
        report = self.store.coverage(job,reviewed_pack=pack)
        self.assertEqual([p['review'] for p in report['pages']],['reviewed','excluded','not_selected'])
        self.assertIn('authored test exclusion',report['pages'][1]['review_reason'])
        self.assertEqual(report['pages'][0]['review_pack_content_id'],pack['content_id'])
        draft = build_pack(material,session,title='Original draft',version='0.1.0')
        with self.assertRaisesRegex(InspectionError,'not a draft'): self.store.coverage(job,reviewed_pack=draft)
        changed = copy.deepcopy(pack); changed['readiness'][0]['state']='excluded'
        with self.assertRaises(InspectionError): self.store.coverage(job,reviewed_pack=changed)

    def test_review_batch_reuses_existing_contract_and_correct_resume_command(self):
        job = self.store.create(self.paths[2]); self.store.run(job,max_units=1)
        output = self.root/'review'
        report = self.store.review_workspace(job,output,units=[1])
        html = (output/'index.html').read_text(encoding='utf-8')
        self.assertEqual(report['jobs'],1)
        self.assertIn('bounded_documents',html)
        self.assertTrue((output/'coverage.json').is_file())
        snapshot = json.loads((output/job/'job.json').read_text(encoding='utf-8'))
        self.assertEqual(len(snapshot['units']),1); self.assertEqual(snapshot['source_units'],3)
        with self.assertRaises(FileExistsError): self.store.review_workspace(job,output,units=[1])

    def test_supervised_image_and_slide_native_extraction_preserve_visibility(self):
        image = self.store.create(self.paths[0]); slides = self.store.create(self.paths[1])
        self.assertEqual(self.store.run(image)['state'],'awaiting_review')
        self.assertEqual(self.store.run(slides)['state'],'awaiting_review')
        snapshot,_ = self.store.snapshot(slides,units=[1,2]); bundle = build_bundle([snapshot])
        self.assertEqual([u['source_visibility'] for u in bundle['units']],['visible','hidden'])
        self.assertTrue(all(not u['eligible_for_answer_index'] for u in bundle['units']))
        if os.name=='nt':
            with patch('ingestion.documents.MAX_WINDOWS_PPTX_STAGE_CHARS',1), patch.object(self.store,'worker',side_effect=AssertionError('Invalid path launched converter')):
                with self.assertRaisesRegex(InspectionError,'short staging root'):
                    self.store.regions(slides,[{'id':'b'*64,'unit_number':1,'bbox':[0,0,1,1]}])
            self.assertEqual(self.store.status(slides)['state'],'awaiting_review')
        crop = self.store.regions(image,[{'id':'a'*64,'unit_number':1,'bbox':[.1,.1,.8,.8]}])[0]
        self.assertEqual(crop['preparation']['source_geometry']['original_size'],[640,360])

    def test_supervised_vision_reuses_committed_stages_after_final_checkpoint_failure(self):
        # A loopback fake protocol server proves cross-process stage persistence.
        # No weights, Ollama process, private source, or external service is used.
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import threading
        calls = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_GET(self): self.reply()
            def do_POST(self):
                self.rfile.read(int(self.headers.get('Content-Length','0'))); self.reply()
            def reply(self):
                calls.append(self.path)
                values = {'/api/version':{'version':'fixture-1'},
                    '/api/tags':{'models':[{'name':'fixture:vision','digest':'a'*64}]},
                    '/api/show':{'capabilities':['vision'],'details':{}},
                    '/api/chat':{'model':'fixture:vision','done':True,'done_reason':'stop','message':{'role':'assistant',
                        'content':json.dumps({'text':'Original fake response H₂O','tables':[],'uncertain':[]})}}}
                data = json.dumps(values[self.path]).encode(); self.send_response(200)
                self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
        server = ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread = threading.Thread(target=server.serve_forever,daemon=True); thread.start()
        try:
            config = {'ocr':'disabled','language':'en-US','vision':{'schema_version':1,
                'endpoint':f'http://127.0.0.1:{server.server_port}','identity':{'model':'fixture:vision','digest':'a'*64,'runtime_version':'fixture-1','details':{}},
                'policy':'always','regions':[]}}
            job = self.store.create(self.paths[0],config=config)
            with patch.object(self.store,'checkpoint',side_effect=OSError('simulated final write failure')):
                failed = self.store.run(job)
            self.assertEqual(failed['state'],'completed_with_errors')
            self.assertEqual(calls.count('/api/chat'),1)
            final = self.store.run(job,retry_failed=True)
            self.assertEqual(final['state'],'awaiting_review')
            self.assertEqual(calls.count('/api/chat'),1)
            snapshot,_ = self.store.snapshot(job,units=[1]); bundle = build_bundle([snapshot])
            self.assertTrue(any(a['text']=='Original fake response H₂O' for t in bundle['targets'] for a in t.get('alternatives',[])))
            self.assertNotIn('stage_audit',snapshot)
        finally:
            server.shutdown(); server.server_close(); thread.join(timeout=5)

    def test_low_disk_admission_does_not_copy_source(self):
        import collections
        usage = collections.namedtuple('usage','total used free')(10,9,1)
        with patch('ingestion.documents.shutil.disk_usage',return_value=usage), self.assertRaisesRegex(InspectionError,'headroom'):
            self.store.create(self.paths[0])
        self.assertEqual(list(self.store.sources.iterdir()),[])


if __name__=='__main__': unittest.main()
