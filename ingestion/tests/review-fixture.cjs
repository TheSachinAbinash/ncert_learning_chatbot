'use strict';
const store = require('../ui/review-store.js');
const {createHash} = require('node:crypto');
const hash = text => createHash('sha256').update(text).digest('hex');
const targets = ['source-one', 'source-two'].map(source_id => ({
  source_id, document_id:'sha256:' + hash(source_id), page_number:2, region_id:'cell-1',
  base_text_sha256:hash('C = C'), region_sha256:hash('fixture-region'), text:'C = C',
  method:'grid_cell', bbox:[0, 0, 100, 100], reviewable:true
}));
const draft = (overrides = {}) => ({
  state:'corrected_pending_review', text:'C ≡ C', reason:'Triple bond visible in the source crop.',
  reviewer:'Fixture reviewer', updated_at:'2026-10-21T10:00:00.000Z',
  checks:{compared_with_source:false, text_complete_for_region:false}, ...overrides
});
const payload = store.append(store.empty(), targets[0], draft(), targets);
module.exports = {targets, payload, draft};
