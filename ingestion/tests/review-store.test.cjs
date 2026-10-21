'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const store = require('../ui/review-store.js');
const {targets, payload, draft} = require('./review-fixture.cjs');
const clone = value => JSON.parse(JSON.stringify(value));

test('same region IDs in different sources cannot overwrite each other', () => {
  const next = store.append(payload, targets[1], draft(), targets);
  assert.equal(next.records.length, 2);
  assert.notEqual(store.key(next.records[0]), store.key(next.records[1]));
  assert.equal(payload.records.length, 1);
  assert.equal(targets[0].text, 'C = C');
});

test('text verification needs both checks and a readable OCR candidate', () => {
  assert.throws(() => store.append(payload, targets[0], draft({state:'verified_text'}), targets), /both source checks/);
  const checked = draft({state:'verified_text', checks:{compared_with_source:true, text_complete_for_region:true}});
  const verified = store.append(payload, targets[0], checked, targets);
  assert.equal(verified.records[0].eligible_for_answer_index, false);
  const failedTargets = targets.map(t => ({...t, reviewable:false}));
  assert.throws(() => store.append(payload, targets[0], checked, failedTargets), /readable candidate/);
});

test('a new saved correction does not inherit previous verification', () => {
  const verified = store.append(payload, targets[0], draft({state:'verified_text',checks:{compared_with_source:true,text_complete_for_region:true}}), targets);
  const edited = store.append(verified, targets[0], draft({text:'C ≡ C\nRechecked transcription'}), targets);
  assert.equal(edited.records[0].revisions.at(-1).state, 'corrected_pending_review');
  assert.deepEqual(edited.records[0].revisions.at(-1).checks, {compared_with_source:false,text_complete_for_region:false});
  assert.equal(edited.records[0].revisions.at(-2).state, 'verified_text');
  assert.equal(edited.records[0].revisions.at(-1).eligible_for_answer_index, false);
});

test('stale text, moved crop and unknown sources invalidate the entire import', () => {
  for(const field of ['base_text_sha256','region_sha256','source_id']) {
    const incoming = store.append(payload, targets[1], draft(), targets);
    incoming.records[1][field] = 'changed';
    assert.throws(() => store.merge(payload, incoming, targets), /Stale extraction|Unknown/);
    assert.equal(payload.records.length, 1);
  }
});

test('conflicting histories cannot silently replace local decisions', () => {
  const conflicting = clone(payload);
  conflicting.records[0].revisions[0].text = 'Different review';
  assert.throws(() => store.merge(payload, conflicting, targets), /Conflicting revision history/);
  assert.equal(payload.records[0].revisions[0].text, 'C ≡ C');
});

test('newer histories merge once; importing an older prefix never rolls them back', () => {
  const newer = store.append(payload, targets[0], draft({state:'excluded',reason:'Unclear source crop'}), targets);
  const merged = store.merge(payload, newer, targets);
  assert.deepEqual(store.merge(merged, newer, targets), newer);
  assert.deepEqual(store.merge(merged, payload, targets), newer);
  const reordered = JSON.parse(JSON.stringify(newer), (_, value) => value);
  reordered.records[0].revisions[0].checks = {text_complete_for_region:false,compared_with_source:false};
  assert.deepEqual(store.merge(merged, reordered, targets), newer);
});

test('false answer approval, missing reasons and malformed input are rejected', () => {
  for(const mutation of [
    p => p.records[0].eligible_for_answer_index = true,
    p => p.records[0].revisions[0].eligible_for_answer_index = true,
    p => p.records[0].revisions[0].revision = 2,
    p => p.records.push(p.records[0]),
    p => p.records[0].revisions[0].updated_at = '2026-02-30T10:00:00.000Z',
    p => p.records[0].revisions[0].text = '\ud800'
  ]) { const invalid = clone(payload); mutation(invalid); assert.throws(() => store.validate(invalid, targets)); }
  assert.throws(() => store.append(payload, targets[0], draft({state:'excluded',reason:''}), targets), /reason/);
  assert.throws(() => store.append(payload, targets[0], draft({reviewer:''}), targets), /Reviewer/);
  assert.throws(() => store.append(payload, targets[0], draft({text:'x'.repeat(20001)}), targets), /text/);
  assert.throws(() => store.validate(null, targets), /format/);
});

test('backdated revisions and exhausted histories are explicit failures', () => {
  assert.throws(() => store.append(payload, targets[0], draft({updated_at:'2025-10-21T10:00:00.000Z'}), targets), /backwards/);
  let full = payload;
  for(let i = 1; i < 50; i++) full = store.append(full, targets[0], draft(), targets);
  assert.throws(() => store.append(full, targets[0], draft(), targets), /revision count/);
  assert.equal(full.records[0].revisions.length, 50);
});
