"""Vision stages preserve native sources and survive failures without duplicate inference."""

import copy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from reportlab.pdfgen import canvas

from ingestion.fixtures import write_fixtures
from ingestion.jobs import JobStore
from ingestion.unit_review import build_bundle,empty_session,validate_membership,readiness,empty_reviews,empty_decisions
from ingestion.content_pack import source_material,build_pack,validate_pack
from ingestion.inspect_pdf import InspectionError

PIN={'model':'own-vision:test','digest':'a'*64,'runtime_version':'TEST 1','details':{'quantization_level':'TEST'}}


def response(text='Own unverified transcription',tables=None):
    return {'model':PIN['model'],'done':True,'done_reason':'stop','message':{'role':'assistant',
            'content':json.dumps({'text':text,'tables':tables or [],'uncertain':[]})}}


class VisionJobTests(unittest.TestCase):
    def setUp(self):
        parent=Path(__file__).resolve().parents[2]/'tmp/vision-job-tests';parent.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=parent);self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve();self.assertTrue(self.root.is_relative_to(parent.resolve()))
        self.paths=write_fixtures(self.root/'inputs');self.store=JobStore(self.root/'jobs.sqlite3')
        self.plan={'schema_version':1,'endpoint':'http://127.0.0.1:11435','identity':copy.deepcopy(PIN),'policy':'always','regions':[]}
        self.identity=patch('ingestion.vision_adapter.identity',return_value=copy.deepcopy(PIN));self.identity.start();self.addCleanup(self.identity.stop)

    def create(self,path=None,plan=None,units=None):
        return self.store.create(path or self.paths[0],units=units,config={'ocr':'disabled','language':'en-US','vision':plan or self.plan})

    def test_resumes_pdf_without_replacing_native_text_or_repeating_completed_units(self):
        job=self.create(self.paths[2],units=[1,2])
        with patch('ingestion.vision_adapter.local_api',return_value=response()) as api:
            first=self.store.run(job,max_units=1);checksum=first['units'][0]['sha256']
            result=self.store.run(job);self.assertEqual(api.call_count,2)
            self.assertEqual([u['attempts'] for u in result['units']],[1,1]);self.assertEqual(result['units'][0]['sha256'],checksum)
        snapshot,_=self.store.snapshot(job);unit=snapshot['results'][0]
        self.assertIn('Own ingestion fixture',unit['blocks'][0]['text'])
        self.assertEqual(unit['vision']['candidates'][0]['answer']['text'],'Own unverified transcription')
        self.assertTrue(snapshot['stage_audit']);self.assertFalse(unit['eligible_for_answer_index'])

    def test_region_failure_retries_only_failed_work_and_keeps_raw_diagnostics(self):
        plan=copy.deepcopy(self.plan);plan['regions']=[{'unit_number':1,'bbox':[0,0,.5,1]},{'unit_number':1,'bbox':[.5,0,1,1]}]
        job=self.create(plan=plan)
        with patch('ingestion.vision_adapter.local_api',side_effect=[response('First crop'),OSError('local timeout')]) as api:
            failed=self.store.run(job);self.assertEqual(api.call_count,2)
        self.assertEqual(failed['units'][0]['state'],'failed')
        native=self.store.read_stage(job,1,'native');self.assertIsNotNone(native)
        with (patch('ingestion.adapters.ImageAdapter.extract',side_effect=AssertionError('Native stage repeated')),
              patch('ingestion.vision_adapter.local_api',return_value=response('Second crop')) as api):
            self.store.run(job);self.assertEqual(api.call_count,0)
            done=self.store.run(job,retry_failed=True);self.assertEqual(api.call_count,1)
        self.assertEqual(done['state'],'awaiting_review')
        snapshot,_=self.store.snapshot(job);candidates=snapshot['results'][0]['vision']['candidates']
        self.assertEqual([c['answer']['text'] for c in candidates],['First crop','Second crop'])
        audit=[s['result'] for s in snapshot['stage_audit'] if s['result']]
        self.assertTrue(any(a['status']=='failed' and 'timeout' in a['error'] for a in audit))
        self.assertTrue(any(a['raw_response_json'] for a in audit if a['status']=='completed_unverified'))

    def test_interruption_after_response_checkpoint_reuses_it_even_if_server_is_offline(self):
        job=self.create();write=self.store.write_stage
        def interrupt(job,number,name,*args):
            write(job,number,name,*args)
            if name=='vision-01-attempt-01':raise KeyboardInterrupt()
        with patch.object(self.store,'write_stage',side_effect=interrupt),patch('ingestion.vision_adapter.local_api',return_value=response()),self.assertRaises(KeyboardInterrupt):
            self.store.run(job)
        with (patch('ingestion.vision_adapter.local_api',side_effect=AssertionError('Inference repeated')),
              patch('ingestion.adapters.ImageAdapter.vision_region',side_effect=AssertionError('Pixels prepared again')),
              patch('ingestion.vision_adapter.identity',side_effect=AssertionError('Server contacted'))):
            result=self.store.run(job)
        self.assertEqual(result['state'],'awaiting_review');self.assertEqual(result['units'][0]['attempts'],2)

    def test_preparation_failure_retains_native_and_attempt_audit_without_inference(self):
        job=self.create()
        with (patch('ingestion.adapters.ImageAdapter.vision_region',side_effect=InspectionError('source pixel budget')),
              patch('ingestion.vision_adapter.local_api') as api):
            result=self.store.run(job)
        self.assertEqual(result['units'][0]['state'],'failed');api.assert_not_called()
        self.assertIsNotNone(self.store.read_stage(job,1,'native'))
        audit=self.store.read_stage(job,1,'vision-01-attempt-01')[0]
        self.assertIsNone(audit['request']['preparation']);self.assertEqual(audit['request']['request_version'],2)
        self.assertIn('source pixel budget',audit['error'])
        with patch('ingestion.vision_adapter.local_api',return_value=response()) as api:
            self.assertEqual(self.store.run(job,retry_failed=True)['state'],'awaiting_review');self.assertEqual(api.call_count,1)

    def test_changed_preparation_cannot_reuse_a_saved_job(self):
        job=self.create()
        with patch('ingestion.vision_adapter.local_api',return_value=response()):self.store.run(job)
        with (patch('ingestion.region_inputs.PDF_SCALE',5),
              patch('ingestion.vision_adapter.local_api',side_effect=AssertionError('Inference repeated')),
              self.assertRaisesRegex(InspectionError,'runtime')):
            self.store.run(job)

    def test_changed_model_truncated_output_and_duplicate_fields_cannot_become_candidates(self):
        for kind in ['model','truncated','duplicate']:
            path=self.root/(kind+'.sqlite3');self.store=JobStore(path);job=self.create()
            raw=response()
            if kind=='truncated':raw['done_reason']='length'
            if kind=='duplicate':raw['message']['content']='{"text":"a","text":"b","tables":[],"uncertain":[]}'
            with patch('ingestion.vision_adapter.local_api',return_value=raw),patch('ingestion.vision_adapter.identity',return_value={**PIN,'digest':'b'*64} if kind=='model' else PIN):
                result=self.store.run(job)
            self.assertEqual(result['units'][0]['state'],'failed');self.assertIsNotNone(self.store.read_stage(job,1,'native'))
            self.assertIsNone(self.store.read_stage(job,1,'vision-01'))

    def test_model_replacement_during_inference_keeps_raw_failure_without_a_candidate(self):
        job=self.create()
        with patch('ingestion.vision_adapter.local_api',return_value=response()),patch('ingestion.vision_adapter.identity',side_effect=[PIN,{**PIN,'digest':'b'*64}]):
            result=self.store.run(job)
        self.assertEqual(result['state'],'completed_with_errors')
        audit=self.store.read_stage(job,1,'vision-01-attempt-01')[0]
        self.assertEqual(audit['status'],'failed');self.assertIn('changed',audit['error']);self.assertTrue(audit['raw_response_json'])
        self.assertIsNone(self.store.read_stage(job,1,'vision-01'))

    def test_whole_unit_vision_is_only_a_draft_alternative_and_empty_output_is_flagged(self):
        for text in ['New unverified text','']:
            self.store=JobStore(self.root/('nonempty.sqlite3' if text else 'empty.sqlite3'));job=self.create()
            with patch('ingestion.vision_adapter.local_api',return_value=response(text)):self.store.run(job)
            snapshot,_=self.store.snapshot(job);bundle=build_bundle([snapshot]);target=bundle['targets'][0]
            self.assertEqual(target['text'],'');self.assertEqual(target['alternatives'][-1]['text'],text)
            if not text:self.assertIn('vision_returned_no_text',bundle['units'][0]['issues'])

    def test_tables_and_crop_text_enter_review_as_unverified_source_bound_targets(self):
        plan=copy.deepcopy(self.plan);plan['regions']=[{'unit_number':1,'bbox':[.1,.1,.9,.9]}]
        job=self.create(plan=plan)
        with patch('ingestion.vision_adapter.local_api',return_value=response('C≡N',[{'rows':[['Label','Value'],['H₂O','1']]}])):self.store.run(job)
        snapshot,assets=self.store.snapshot(job);bundle=build_bundle([snapshot])
        self.assertTrue(any(t['method']=='vision_region_transcription' and t['text']=='C≡N' for t in bundle['targets']))
        cells=[t for t in bundle['targets'] if t['method']=='vision_table_cell'];self.assertEqual(len(cells),4)
        self.assertTrue(all(t['context']['cell_geometry_available'] is False for t in cells))
        material=source_material([snapshot],bundle,{f'{job}/{name}':data for name,data in assets.items()})
        pack=build_pack(material,empty_session(bundle),title='Own vision test',version='0.1.0')
        self.assertTrue(validate_pack(pack)['valid']);self.assertEqual(pack['entries'][0]['text_spans'],[])
        with self.assertRaisesRegex(InspectionError,'still need'):build_pack(material,empty_session(bundle),title='Own',version='0.1.0',mode='reviewed')

    def test_parent_membership_survives_tables_later_crops_units_and_jobs(self):
        plan=copy.deepcopy(self.plan)
        plan['regions']=[{'unit_number':n,'bbox':box} for n in [1,2] for box in [[0,0,.5,1],[.5,0,1,1]]]
        jobs=[self.create(self.paths[2],units=[1,2],plan=plan),self.create()]
        table_response=response('H₂O',[{'rows':[['A','B'],['1','2']]},{'rows':[['C','D'],['3','4']]}])
        with patch('ingestion.vision_adapter.local_api',side_effect=[table_response,response('Later crop')]*2+[table_response]):
            for job in jobs:self.store.run(job)
        bundle=build_bundle([self.store.snapshot(job)[0] for job in jobs]);validate_membership(bundle)
        self.assertEqual(len(bundle['units']),3)
        self.assertEqual(sum(t['method']=='vision_table_cell' for t in bundle['targets']),24)
        self.assertEqual(sum(t['text']=='Later crop' for t in bundle['targets']),2)
        for unit in bundle['units']:
            targets=[t for t in bundle['targets'] if t['unit_key']==unit['key']]
            self.assertEqual(len(targets),len(unit['targets']))
        for change in ['parent','orphan','duplicate','unknown','table']:
            changed=copy.deepcopy(bundle)
            if change=='parent':changed['targets'][0]['unit_key']='another-unit'
            if change=='orphan':changed['units'][0]['targets'].pop()
            if change=='duplicate':changed['units'][0]['targets'].append(changed['units'][0]['targets'][0])
            if change=='unknown':changed['units'][0]['targets'][0]='missing'
            if change=='table':changed['units'][0]['tables'][0]['rows'][0][0]['target_key']=changed['units'][-1]['targets'][0]
            with self.subTest(change=change),self.assertRaises(InspectionError):
                readiness(changed,empty_reviews(),empty_decisions(changed))

    def test_gaps_policy_skips_readable_native_page_and_never_calls_model(self):
        source=self.root/'readable.pdf';pdf=canvas.Canvas(str(source),pagesize=(600,400))
        for n in range(5):pdf.drawString(20,350-n*30,'This original readable paragraph has enough native words for the diagnostic routing policy.')
        pdf.save();plan=copy.deepcopy(self.plan);plan['policy']='gaps';job=self.create(source,plan=plan)
        with patch('ingestion.vision_adapter.local_api',side_effect=AssertionError('Unnecessary model call')):result=self.store.run(job)
        self.assertEqual(result['state'],'awaiting_review')
        self.assertEqual(self.store.snapshot(job)[0]['results'][0]['vision']['status'],'not_requested_for_unit')

    def test_remote_cloud_outside_regions_and_slides_are_rejected(self):
        for field,value in [('endpoint','https://example.com'),('regions',[{'unit_number':2,'bbox':[0,0,1,1]}]),
                            ('regions',[{'unit_number':1,'bbox':[0,0,2,1]}])]:
            plan=copy.deepcopy(self.plan);plan[field]=value
            with self.assertRaises(InspectionError):self.create(plan=plan)
        with self.assertRaisesRegex(InspectionError,'rendered slide'):self.create(self.paths[1])

    def test_stage_tampering_is_rejected_before_inference(self):
        job=self.create()
        with patch('ingestion.vision_adapter.local_api',side_effect=OSError('offline')):self.store.run(job)
        with self.store.connection() as connection:connection.execute("UPDATE stages SET result='{}' WHERE name='native'")
        with patch('ingestion.vision_adapter.local_api',return_value=response()) as api:result=self.store.run(job,retry_failed=True)
        self.assertIn('checksum',result['units'][0]['error']);self.assertEqual(api.call_count,0)

    def test_final_checkpoint_counts_stages_and_reuses_inference_after_budget_failure(self):
        job=self.create();checkpoint=self.store.checkpoint
        def cap(*args):
            with self.store.connection() as connection:used=self.store.stage_bytes(connection,job)
            with patch('ingestion.jobs.MAX_JOB_BYTES',used+1):return checkpoint(*args)
        with patch.object(self.store,'checkpoint',side_effect=cap),patch('ingestion.vision_adapter.local_api',return_value=response()):
            result=self.store.run(job)
        self.assertEqual(result['state'],'completed_with_errors');self.assertIn('8 MiB',result['units'][0]['error'])
        with patch('ingestion.vision_adapter.local_api',side_effect=AssertionError('Inference repeated')):
            self.assertEqual(self.store.run(job,retry_failed=True)['state'],'awaiting_review')

    def test_schema_one_migration_preserves_saved_units_and_rolls_back_failed_migration(self):
        job=self.store.create(self.paths[0]);self.store.run(job);before=self.store.snapshot(job)
        with self.store.connection() as connection:
            connection.execute('DROP TABLE stage_assets');connection.execute('DROP TABLE stages');connection.execute('PRAGMA user_version=1')
        migrated=JobStore(self.store.path);self.assertEqual(migrated.snapshot(job),before)
        with migrated.connection() as connection:
            self.assertEqual(connection.execute('PRAGMA user_version').fetchone()[0],2)
            connection.execute('DROP TABLE stages');connection.execute('PRAGMA user_version=1')
        with self.assertRaises(sqlite3.OperationalError):JobStore(self.store.path)
        with migrated.connection() as connection:
            self.assertEqual(connection.execute('PRAGMA user_version').fetchone()[0],1)
            self.assertIsNone(connection.execute("SELECT name FROM sqlite_master WHERE name='stages'").fetchone())


if __name__=='__main__':unittest.main()
