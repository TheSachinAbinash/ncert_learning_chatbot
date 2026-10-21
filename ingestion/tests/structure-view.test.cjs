'use strict';
const test=require('node:test'), assert=require('node:assert/strict');
const {tableModel}=require('../ui/structure-view.js');
const {targets,payload,draft}=require('./review-fixture.cjs');
const store=require('../ui/review-store.js');
const fixture=()=>({rows:1,columns:2,status:'needs_review',eligible_for_answer_index:false,
  cells:[{row:0,column:0,text:'C = C',text_state:'raw',review_target_key:store.key(targets[0]),flags:[],eligible_for_answer_index:false},
    {row:0,column:1,text:null,text_state:'not_extracted',review_target_key:null,flags:[],eligible_for_answer_index:false}]});

test('saved correction is displayed without replacing raw cell text or approving layout',()=>{
  const table=fixture(),model=tableModel(table,payload);
  assert.equal(model.cells[0].display_text,'C ≡ C');assert.equal(model.cells[0].text,'C = C');
  assert.equal(table.cells[0].text,'C = C');assert.equal(model.cells[0].text_review_state,'corrected_pending_review');
  assert.equal(model.eligible_for_answer_index,false);assert.equal(model.status,'needs_review');
  assert.equal(model.cells[1].display_text,null);assert.equal(model.cells[1].text_state,'not_extracted');
});
test('verified cell text cannot turn the table into verified evidence',()=>{
  const verified=store.append(payload,targets[0],draft({state:'verified_text',checks:{compared_with_source:true,text_complete_for_region:true}}),targets);
  const model=tableModel(fixture(),verified);
  assert.equal(model.cells[0].text_review_state,'verified_text');
  assert.equal(model.status,'needs_review');assert.equal(model.cells[0].eligible_for_answer_index,false);
});
test('matching source and page are required; another source with the same cell ID cannot replace it',()=>{
  const other=store.append(store.empty(),targets[1],draft(),targets);
  assert.equal(tableModel(fixture(),other).cells[0].display_text,'C = C');
});
test('exclusion hides the working transcription while preserving original text and its decision',()=>{
  const excluded=store.append(payload,targets[0],draft({state:'excluded',reason:'Unclear source'}),targets);
  const model=tableModel(fixture(),excluded);
  assert.equal(model.cells[0].display_text,null);assert.equal(model.cells[0].text_review_state,'excluded');
  assert.equal(model.cells[0].text,'C = C');
});
