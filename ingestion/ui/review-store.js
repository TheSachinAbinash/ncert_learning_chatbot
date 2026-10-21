/* Pure review contract shared by the offline UI and Node's built-in tests. */
(function (root, factory) {
  'use strict';
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.ReviewStore = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  const MAX_BYTES = 2 * 1024 * 1024;
  const identity = ['source_id', 'document_id', 'page_number', 'region_id', 'base_text_sha256', 'region_sha256'];
  const states = ['needs_correction', 'corrected_pending_review', 'verified_text', 'excluded'];
  const checkFields = ['compared_with_source', 'text_complete_for_region'];
  const recordFields = [...identity, 'revisions', 'eligible_for_answer_index'];
  const revisionFields = ['revision', 'state', 'text', 'reason', 'reviewer', 'updated_at', 'checks', 'eligible_for_answer_index'];
  const require = (condition, message) => { if (!condition) throw new Error(message); };
  const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
  const fields = (value, keys) => object(value) && Object.keys(value).length === keys.length && keys.every(k => Object.hasOwn(value, k));
  const copy = value => JSON.parse(JSON.stringify(value));
  const key = value => JSON.stringify([value.source_id, value.document_id, value.page_number, value.region_id]);
  const empty = () => ({schema_version: 1, kind: 'extraction_review_overlays', records: []});
  const canonical = value => JSON.stringify(value, (_, v) => object(v) ? Object.fromEntries(Object.keys(v).sort().map(k => [k, v[k]])) : v);

  function validate(payload, targets) {
    require(new TextEncoder().encode(JSON.stringify(payload)).length <= MAX_BYTES, 'Review file exceeds 2 MiB.');
    require(fields(payload, ['schema_version', 'kind', 'records']) && payload.schema_version === 1 && payload.kind === 'extraction_review_overlays', 'Unsupported review format.');
    require(Array.isArray(payload.records) && payload.records.length <= 250, 'Invalid review record count.');
    const index = new Map(targets.map(t => [key(t), t])), seen = new Set();
    for (const record of payload.records) {
      require(fields(record, recordFields), 'Invalid review record fields.');
      require(Number.isInteger(record.page_number) && record.eligible_for_answer_index === false, 'Review cannot grant answer eligibility.');
      const id = key(record), target = index.get(id);
      require(target && !seen.has(id), 'Unknown or duplicate review region.'); seen.add(id);
      require(identity.every(k => record[k] === target[k]), 'Stale extraction: text or source region differs.');
      require(Array.isArray(record.revisions) && record.revisions.length >= 1 && record.revisions.length <= 50, 'Invalid revision count.');
      let previousTime = '';
      record.revisions.forEach((revision, i) => {
        require(fields(revision, revisionFields), 'Invalid revision fields.');
        require(revision.revision === i + 1 && states.includes(revision.state) && revision.eligible_for_answer_index === false, 'Invalid review state or sequence.');
        for (const [name, limit] of [['text', 20000], ['reason', 2000], ['reviewer', 80]]) {
          require(typeof revision[name] === 'string' && Array.from(revision[name]).length <= limit, `Invalid review ${name}.`);
          require(!Array.from(revision[name]).some(c => c.codePointAt(0) >= 0xd800 && c.codePointAt(0) <= 0xdfff), 'Invalid Unicode in review.');
        }
        require(Boolean(revision.reviewer.trim()), 'Reviewer name is required.');
        const stamp = revision.updated_at;
        require(typeof stamp === 'string' && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(stamp) && Number.isFinite(Date.parse(stamp)) && new Date(stamp).toISOString() === stamp, 'Invalid revision timestamp.');
        require(stamp >= previousTime, 'Revision timestamps go backwards.'); previousTime = stamp;
        require(fields(revision.checks, checkFields) && Object.values(revision.checks).every(v => typeof v === 'boolean'), 'Invalid verification checks.');
        if (revision.state === 'verified_text') {
          require(target.reviewable && Boolean(revision.text.trim()) && Object.values(revision.checks).every(Boolean), 'Text verification requires a readable candidate and both source checks.');
        } else require(!Object.values(revision.checks).some(Boolean), 'Only verified text can carry verification checks.');
        if (['needs_correction', 'excluded'].includes(revision.state)) require(Boolean(revision.reason.trim()), 'This review state requires a reason.');
      });
    }
    return payload;
  }

  function append(payload, target, draft, targets) {
    validate(payload, targets);
    const next = copy(payload);
    let record = next.records.find(r => key(r) === key(target));
    if (!record) {
      record = Object.fromEntries(identity.map(k => [k, target[k]]));
      Object.assign(record, {revisions: [], eligible_for_answer_index: false}); next.records.push(record);
    }
    record.revisions.push({...copy(draft), revision: record.revisions.length + 1, eligible_for_answer_index: false});
    return validate(next, targets);
  }

  function merge(local, incoming, targets) {
    validate(local, targets); validate(incoming, targets);
    const next = copy(local);
    for (const record of incoming.records) {
      const i = next.records.findIndex(r => key(r) === key(record));
      if (i < 0) { next.records.push(copy(record)); continue; }
      const existing = next.records[i];
      const shared = Math.min(existing.revisions.length, record.revisions.length);
      require(existing.revisions.slice(0, shared).every((r, n) => canonical(r) === canonical(record.revisions[n])), 'Conflicting revision history. Export both copies before resolving the conflict.');
      if (record.revisions.length > existing.revisions.length) next.records[i] = copy(record);
    }
    return validate(next, targets);
  }
  return Object.freeze({MAX_BYTES, key, empty, validate, append, merge});
});
