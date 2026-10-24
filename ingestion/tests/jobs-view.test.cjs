'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const view=require('../ui/jobs-view.js');
test('saved, failed and pending units remain distinct in job totals',()=>{
  const jobs=[{units:[{state:'succeeded'},{state:'failed'},{state:'pending'}]},{units:[{state:'succeeded'}]}];
  assert.deepEqual(view.summary(jobs),{jobs:2,saved:2,failed:1});
});
test('asset links cannot navigate outside a snapshot or load remote URLs',()=>{
  const job={job_id:'a'.repeat(32)};
  assert.equal(view.assetUrl(job,'unit-001.jpg'),`${job.job_id}/unit-001.jpg`);
  for(const name of ['../secret.jpg','https://example.com/x.jpg','unit-001.svg','unit-1.jpg'])assert.throws(()=>view.assetUrl(job,name));
  assert.throws(()=>view.assetUrl({job_id:'../../other'},'unit-001.jpg'));
});
test('missing unit results never substitute another saved page',()=>{
  const job={results:[{unit_number:2,text:'Second source unit'}]};
  assert.equal(view.resultFor(job,1),null);assert.equal(view.resultFor(job,2).text,'Second source unit');
  assert.throws(()=>view.resultFor({results:[{unit_number:1},{unit_number:1}]},1));
});

test('bounded document review batches show the correct runner and staging volume',()=>{
  assert.equal(view.runnerPrefix({store_path:'E:/audit.sqlite3',runner:{kind:'bounded_documents',stage_root:"E:/student's sources"}}),
    "python -m ingestion.documents --db 'E:/audit.sqlite3' --stage-root 'E:/student''s sources'");
  assert.equal(view.runnerPrefix({store_path:'old.sqlite3'}),"python -m ingestion.jobs --db 'old.sqlite3'");
});
