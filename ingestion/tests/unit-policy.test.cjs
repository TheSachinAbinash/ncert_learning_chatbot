'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const policy=require('../ui/unit-policy.js'),store=require('../ui/review-store.js');
const {targets,draft}=require('./review-fixture.cjs');
const key=store.key(targets[0]);
const unit={key:'fixture:2',kind:'image',source_visibility:'not_applicable',review_sha256:'b'.repeat(64),targets:[key],visuals:[{id:'figure'}],preview:'fixture/unit-002.jpg',extraction_state:'succeeded'};
const bundle={schema_version:2,bundle_sha256:'c'.repeat(64),targets:[{...targets[0],unit_key:unit.key}],units:[unit]};
function reviewed(){const session=policy.empty(bundle);session.text_reviews=store.append(session.text_reviews,targets[0],draft({state:'verified_text',checks:{compared_with_source:true,text_complete_for_region:true}}),bundle.targets);return session;}
const scope=()=>({state:'ready_for_pack',reviewer:'AUTOMATED TEST FIXTURE',reason:'Own synthetic review',checks:{source_compared:true,text_scope_complete:true,structures_checked:true,exclusions_reviewed:true},selected_visuals:[],include_hidden_source:false,updated_at:'2026-10-22T10:00:00.000Z'});
test('text verification alone never makes a unit ready',()=>{
  const result=policy.readiness(bundle,reviewed())[0];assert.equal(result.state,'needs_review');assert.ok(result.blockers.includes('unit_scope_not_reviewed'));
});
test('source scope plus resolved text can be pack ready without answer approval',()=>{
  const session=policy.saveScope(reviewed(),bundle,unit,scope());assert.equal(policy.readiness(bundle,session)[0].state,'ready_for_pack');assert.equal(session.unit_decisions.records[0].eligible_for_answer_index,false);
});
test('editing even a verified text revision invalidates unit readiness',()=>{
  let session=policy.saveScope(reviewed(),bundle,unit,scope());session.text_reviews=store.append(session.text_reviews,targets[0],draft({state:'verified_text',text:'C ≡ N',checks:{compared_with_source:true,text_complete_for_region:true}}),bundle.targets);
  assert.ok(policy.readiness(bundle,session)[0].blockers.includes('text_changed_since_unit_review'));
});
test('scope cannot skip source checks, name unknown figures or approve an unresolved unit',()=>{
  assert.throws(()=>policy.saveScope(reviewed(),bundle,unit,{...scope(),checks:{...scope().checks,structures_checked:false}}),/still needs review/);
  assert.throws(()=>policy.saveScope(reviewed(),bundle,unit,{...scope(),selected_visuals:['unknown']}),/selected figure/);
  assert.throws(()=>policy.saveScope(policy.empty(bundle),bundle,unit,scope()),/still needs review/);
});
test('exclusion is explicit and conflicting scope imports are atomic',()=>{
  const excluded=policy.saveScope(policy.empty(bundle),bundle,unit,{...scope(),state:'excluded',reason:'Own test exclusion',checks:Object.fromEntries(Object.keys(scope().checks).map(k=>[k,false]))});
  assert.equal(policy.readiness(bundle,excluded)[0].state,'excluded');
  const ready=policy.saveScope(reviewed(),bundle,unit,scope());assert.throws(()=>policy.merge(ready,excluded,bundle),/Conflicting unit scope/);assert.equal(policy.readiness(bundle,ready)[0].state,'ready_for_pack');
});
test('a scope snapshot cannot inject an unknown text revision',()=>{
  const session=policy.saveScope(reviewed(),bundle,unit,scope());session.unit_decisions.records[0].text_review_snapshot[0].revision.text='Forged old review';
  assert.throws(()=>policy.readiness(bundle,session),/unknown text revision/);
});

test('import rejects malformed parent membership and table references',()=>{
  for(const change of ['parent','orphan','duplicate','unknown','table']){
    const changed=policy.copy(bundle);
    if(change==='parent')changed.targets[0].unit_key='another-unit';
    if(change==='orphan')changed.units[0].targets=[];
    if(change==='duplicate')changed.units[0].targets.push(key);
    if(change==='unknown')changed.units[0].targets[0]='missing';
    if(change==='table')changed.units[0].tables=[{rows:[[{target_key:'missing'}]]}];
    assert.throws(()=>policy.readiness(changed,policy.empty(changed)),/parent|target reference|not listed|another source unit/);
  }
});
