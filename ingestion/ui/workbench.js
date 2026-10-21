(() => {
  'use strict';
  const data = JSON.parse(document.getElementById('inspection-data').textContent);
  const byId = id => document.getElementById(id);
  const make = (tag, text, className) => { const n = document.createElement(tag); if (text !== undefined) n.textContent = text; if (className) n.className = className; return n; };
  const modes = {native:'Native selectable text, preserved as extracted. Reading order, notation, and tables remain unverified.',full_page:'OCR on the rendered source page. The recognizer does not provide confidence scores.',raster_region:'OCR focused on embedded image regions. The selected source crop is highlighted.',grid_cell:'OCR for detected cell crops. Merged cells, rotated headings, and missing borders are unresolved; cell text does not prove a correct table.'};
  const modeLabels = {native:'Native',full_page:'Page OCR',raster_region:'Region OCR',grid_cell:'Table cells'};
  let doc = data.documents[0], page = doc.pages[0], mode = 'raster_region', selected = 0;
  let notes = {};
  const drafts = {};
  const storageKey = 'ncert.source-studio.review-notes.v1';
  try { notes = JSON.parse(localStorage.getItem(storageKey) || '{}'); if (!notes || typeof notes !== 'object' || Array.isArray(notes)) notes = {}; } catch (_) { notes = {}; }
  const noteKey = () => `${doc.document_id}:${page.page_number}`;
  const store = globalThis.ReviewStore;
  const targets = data.review_targets;
  const targetIndex = new Map(targets.map(t => [store.key(t), t]));
  const reviewStorageKey = 'ncert.source-studio.corrections.v1:' + data.documents.map(d => d.document_id).sort().join('|');
  const correctionDrafts = new Map();
  const structureView = globalThis.StructureView.mount(byId('structure-workspace'),{
    onCellSelect(key){
      const target=targetIndex.get(key);if(!target)return;
      mode='grid_cell';selected=page.candidates.filter(c=>c.method===mode).findIndex(c=>c.id===target.region_id);
      renderContent();byId('corrected-text').focus();byId('corrected-text').scrollIntoView({block:'center'});
    },
    onHighlight(box){highlight(box);byId('source-image').scrollIntoView({block:'center'});}
  });
  const stateLabels = {needs_correction:'Needs correction',corrected_pending_review:'Awaiting text review',verified_text:'Text verified',excluded:'Excluded'};
  let reviews = store.empty(), persistentReviews = true;
  try { const saved = localStorage.getItem(reviewStorageKey); if(saved) reviews = store.validate(JSON.parse(saved), targets); }
  catch (_) { persistentReviews = false; byId('transfer-status').textContent='Stored corrections could not be loaded for this extraction. They remain untouched. New work stays in memory; export it before closing.'; }
  function activeTarget() {
    const candidate = mode === 'native' ? {id:'native'} : candidates()[selected];
    return candidate ? targetIndex.get(store.key({source_id:doc.source.id,document_id:doc.document_id,page_number:page.page_number,region_id:candidate.id})) : null;
  }
  function savedRecord(target) { return reviews.records.find(r=>store.key(r)===store.key(target)); }
  function persistReviews() {
    if(!persistentReviews) return false;
    try { localStorage.setItem(reviewStorageKey, JSON.stringify(reviews)); return true; }
    catch (_) { persistentReviews=false; return false; }
  }
  function download(payload, filename) {
    const url=URL.createObjectURL(new Blob([JSON.stringify(payload)],{type:'application/json'}));
    const a=make('a');a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  function currentDraft() {
    return {text:byId('corrected-text').value,reason:byId('review-reason').value,reviewer:byId('reviewer-name').value,
      checks:{compared_with_source:byId('check-source').checked,text_complete_for_region:byId('check-complete').checked}};
  }
  function renderCorrection() {
    const target=activeTarget(), panel=byId('correction-panel');panel.hidden=!target;if(!target)return;
    const record=savedRecord(target), latest=record?.revisions.at(-1), draft=correctionDrafts.get(store.key(target));
    const value=draft || latest || {text:target.text,reason:'',reviewer:byId('reviewer-name').value,checks:{compared_with_source:false,text_complete_for_region:false}};
    byId('corrected-text').value=value.text;byId('review-reason').value=value.reason;byId('reviewer-name').value=value.reviewer;
    byId('check-source').checked=value.checks.compared_with_source;byId('check-complete').checked=value.checks.text_complete_for_region;
    byId('region-state').textContent=draft?'Unsaved edits':stateLabels[latest?.state] || 'Unreviewed';
    byId('region-state').dataset.state=draft?'draft':latest?.state || 'unreviewed';
    byId('region-identity').textContent=`PDF page ${target.page_number} · ${target.region_id} · ${target.method.replaceAll('_',' ')}`;
    byId('verify-text').disabled=!target.reviewable;byId('discard-draft').disabled=!draft;
    byId('correction-status').textContent=draft?'Unsaved edits stay available as you switch regions. Save them before exporting or closing.':latest?`Revision ${latest.revision} · ${latest.reviewer} · ${new Date(latest.updated_at).toLocaleString()}. Answer eligibility unchanged.`:'No review decision saved for this region.';
    byId('history-label').textContent=`Revision history (${record?.revisions.length || 0})`;
    const history=byId('revision-list');history.replaceChildren();
    [...(record?.revisions || [])].reverse().forEach(revision=>{const item=make('li');item.append(make('strong',`Revision ${revision.revision} · ${stateLabels[revision.state]}`),make('p',`${revision.reviewer} · ${new Date(revision.updated_at).toLocaleString()}`));if(revision.reason)item.append(make('p',revision.reason));const details=make('details');details.append(make('summary','View transcription'),make('pre',revision.text));item.append(details);history.append(item);});
  }
  function editCorrection(invalidateChecks) {
    const target=activeTarget();if(!target)return;
    if(invalidateChecks){byId('check-source').checked=false;byId('check-complete').checked=false;}
    correctionDrafts.set(store.key(target),currentDraft());
    byId('region-state').textContent='Unsaved edits';byId('region-state').dataset.state='draft';byId('discard-draft').disabled=false;
    byId('correction-status').textContent='Unsaved changes. Editing clears source verification; save and review the new revision.';
  }
  function saveReview(state) {
    const target=activeTarget();if(!target)return;
    const draft=currentDraft();
    if(state!=='verified_text')draft.checks={compared_with_source:false,text_complete_for_region:false};
    try {
      reviews=store.append(reviews,target,{...draft,state,updated_at:new Date().toISOString()},targets);
      correctionDrafts.delete(store.key(target));const persisted=persistReviews();renderCorrection();renderStructures();
      byId('correction-status').textContent=persisted?'Saved on this device. Raw extraction is unchanged; no answer evidence approved.':'Saved in memory only. Browser storage is unavailable or held an incompatible copy. Export corrections before closing.';
      byId('transfer-status').textContent=`${reviews.records.length} regions with saved decisions. ${persistentReviews?'Export a backup to keep your review portable.':'Memory only: export your corrections before closing.'}`;
    }catch(error){byId('correction-status').textContent=error.message;}
  }
  function setSourceLink(anchor, url) { const target = new URL(url); if(target.protocol !== 'https:' || target.hostname !== 'drive.google.com') throw new Error('Unexpected source destination'); anchor.href = target.href; }
  function candidates() { return mode === 'native' ? [] : page.candidates.filter(c => c.method === mode); }
  function highlight(box) {
    const svg = byId('source-overlay'); svg.replaceChildren(); svg.setAttribute('viewBox',`0 0 ${page.width_points} ${page.height_points}`); svg.setAttribute('preserveAspectRatio','none');
    if(!box) return;
    const rect=document.createElementNS('http://www.w3.org/2000/svg','rect');
    ['x','y','width','height'].forEach((name,i)=>rect.setAttribute(name,String([box[0],box[1],box[2]-box[0],box[3]-box[1]][i])));
    svg.append(rect);
  }
  function renderContent() {
    document.querySelectorAll('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.mode===mode)));
    byId('method-description').textContent=modes[mode];
    const options=candidates(); selected=Math.max(0,Math.min(selected,options.length-1));
    byId('candidate-list').replaceChildren(); byId('candidate-flags').replaceChildren();
    let text='', flags=[], box=null;
    if(mode==='native') { text=page.native.native_text || ''; flags=page.native.flags; box=[0,0,page.width_points,page.height_points]; }
    else if(options.length) {
      options.forEach((c,i)=>{ const cell=c.cell; const label=cell ? `R${cell.row+1} · C${cell.column+1}${cell.grid_id.includes('part-1')?' · II':''}` : `${mode==='full_page'?'Page':'Region'} ${i+1}`; const b=make('button',label); b.setAttribute('aria-pressed',String(i===selected)); b.title=c.id; b.onclick=()=>{selected=i; renderContent();}; byId('candidate-list').append(b); });
      const chosen=options[selected]; text=chosen.status==='failed'?`OCR failed: ${chosen.error}`:chosen.text; flags=chosen.flags || []; box=chosen.bbox;
    } else { text='No candidates for this extraction method on the selected page.'; flags=['No automatic fallback or approval']; }
    flags.slice(0,8).forEach(f=>byId('candidate-flags').append(make('span',f.replaceAll('_',' '),'flag')));
    byId('recovered-content').textContent=text; highlight(box);
    renderEvaluation();renderCorrection();
  }
  function renderEvaluation() {
    const area=byId('evaluation'); area.replaceChildren(); area.hidden=!doc.evaluation;
    if(!doc.evaluation) return;
    area.append(make('h3','A small, explicit fidelity check'));
    area.append(make('p','Seven manually transcribed checks on Chemistry page 2: six text labels and one chemical bond. These counts describe this diagnostic sample, not general OCR accuracy.'));
    const scores=make('div',undefined,'score-grid');
    Object.entries(doc.evaluation.counts).forEach(([method,count])=>{ const c=make('div');c.append(make('strong',`${count.matched}/${count.total}`),make('span',modeLabels[method]));scores.append(c);});area.append(scores);
    doc.evaluation.cases.forEach(c=>{ const row=make('div',undefined,'check-result');row.append(make('span',`${c.id.replaceAll('-',' ')} · ${c.expected}`),make('span',c.observed[mode].matched?'Recovered in this method':'Not recovered in this method'));area.append(row);});
  }
  function renderStructures() {
    const layout=data.structure_manifest.documents.find(d=>d.source.id===doc.source.id && d.document_id===doc.document_id).pages.find(p=>p.page_number===page.page_number);
    structureView.update({sourceId:doc.source.id,documentId:doc.document_id,sourcePage:page,layout,reviews,imageUrl:`${doc.asset_prefix}/${page.preview}`});
    byId('structure-status').textContent=`${layout.tables.length} table candidates · ${layout.visual_regions.length} visual regions on this page. Vector figures need manual selection; a missing candidate does not mean missing source content.`;
  }
  function renderPage() {
    byId('page-list').replaceChildren();doc.pages.forEach(p=>{const b=make('button',`PDF page ${p.page_number}`);b.setAttribute('aria-pressed',String(p===page));b.onclick=()=>{page=p;selected=0;renderPage();};byId('page-list').append(b);});
    byId('sample-description').textContent=`${doc.pages.length} of ${doc.summary.source_pages} source pages sampled`;
    const imageUrl=`${doc.asset_prefix}/${page.preview}`;byId('source-image').src=imageUrl;byId('source-image').alt=`Original ${doc.subject} source, PDF page ${page.page_number}`;byId('open-preview').href=imageUrl;
    byId('source-location').textContent=`PDF page ${page.page_number} · Printed page label unverified. Highlighted rectangles show source crops, not verified word positions.`;
    byId('review-note').value=drafts[noteKey()] ?? notes[noteKey()]?.text ?? '';byId('note-status').textContent=Object.hasOwn(drafts,noteKey())?'Unsaved changes for this page.':'Notes stay in this browser. Saving is not ingestion approval.';
    const panel=byId('diagnostics-content');panel.replaceChildren();panel.append(make('p',`Source fingerprint: ${doc.document_id}`),make('p',`Engine: ${doc.engine.engine} · ${doc.engine.language || 'language unavailable'} · ${doc.summary.elapsed_seconds}s for this sampled run; not a device performance benchmark.`));
    const list=make('ul');doc.limitations.forEach(t=>list.append(make('li',t)));panel.append(list);
    const skipped=page.native.raster_regions_not_sampled || 0;if(skipped)panel.append(make('p',`${skipped} smaller raster regions were not sampled.`));
    renderContent();renderStructures();
  }
  function renderDocument() {
    byId('sources').replaceChildren();data.documents.forEach(d=>{const b=make('button',undefined,'source-button');b.setAttribute('aria-pressed',String(d===doc));b.setAttribute('aria-label',`Review ${d.subject}`);const icon=make('span','PDF','source-icon');const label=make('span');label.append(make('strong',d.subject),make('small',`${d.pages.length} pages sampled · needs review`));b.append(icon,label);b.onclick=()=>{doc=d;page=d.pages[0];selected=0;renderDocument();};byId('sources').append(b);});
    byId('subject-label').textContent=doc.subject.toUpperCase()+' / SOURCE DOCUMENT';byId('document-title').textContent=doc.source.name;setSourceLink(byId('drive-source'),doc.source.url);
    const note=byId('discovery-note');note.hidden=!doc.discovery_note;note.textContent=doc.discovery_note || '';renderPage();
  }
  document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{mode=b.dataset.mode;selected=0;renderContent();});
  byId('review-note').oninput=()=>{drafts[noteKey()]=byId('review-note').value;byId('note-status').textContent='Unsaved changes for this page.';};
  byId('save-note').onclick=()=>{
    notes[noteKey()]={source_id:doc.source.id,document_id:doc.document_id,page_number:page.page_number,text:byId('review-note').value,updated_at:new Date().toISOString(),is_ingestion_approval:false};
    delete drafts[noteKey()];
    try{localStorage.setItem(storageKey,JSON.stringify(notes));byId('note-status').textContent='Saved in this browser. No answer evidence was approved.';}catch(_){byId('note-status').textContent='Browser storage unavailable. Export notes to keep this review.';}
  };
  byId('export-notes').onclick=()=>download({schema_version:1,kind:'review_notes_only',notes:Object.values(notes)},'source-studio-review-notes.json');
  byId('export-structures').onclick=()=>{download(data.structure_manifest,'source-studio-structures.json');byId('structure-status').textContent='Export requested for raw structure candidates across all sampled pages. Corrections export separately; neither file grants answer eligibility.';};
  ['corrected-text','review-reason','reviewer-name'].forEach(id=>byId(id).oninput=()=>editCorrection(true));
  ['check-source','check-complete'].forEach(id=>byId(id).onchange=()=>editCorrection(false));
  byId('save-correction').onclick=()=>saveReview('corrected_pending_review');
  byId('verify-text').onclick=()=>saveReview('verified_text');
  byId('flag-correction').onclick=()=>saveReview('needs_correction');
  byId('exclude-region').onclick=()=>saveReview('excluded');
  byId('discard-draft').onclick=()=>{const target=activeTarget();if(target)correctionDrafts.delete(store.key(target));renderCorrection();};
  byId('export-reviews').onclick=()=>{download(reviews,'source-studio-corrections.json');byId('transfer-status').textContent=`Export requested for ${reviews.records.length} saved region decisions. ${correctionDrafts.size?'Unsaved edits are not included; save them before exporting.':'Keep the JSON file as your portable review copy.'}`;};
  byId('import-reviews').onclick=()=>byId('review-file').click();
  byId('review-file').onchange=async()=>{
    const file=byId('review-file').files[0];if(!file)return;
    try{
      if(file.size>store.MAX_BYTES)throw new Error('Review file exceeds 2 MiB.');
      const incoming=JSON.parse(await file.text());
      // Merge is atomic: validation or conflicting histories leave every local record untouched.
      reviews=store.merge(reviews,incoming,targets);const persisted=persistReviews();renderCorrection();renderStructures();
      byId('transfer-status').textContent=`Imported and checked ${incoming.records.length} region records. ${persisted?'Saved on this device.':'Memory only: export before closing.'} Unsaved drafts are preserved. No answer evidence approved.`;
    }catch(error){byId('transfer-status').textContent=`Import rejected; local corrections unchanged. ${error.message}`;}
    finally{byId('review-file').value='';}
  };
  window.addEventListener('beforeunload',event=>{if(correctionDrafts.size || Object.keys(drafts).length || (!persistentReviews && reviews.records.length)){event.preventDefault();event.returnValue='';}});
  byId('sample-total').textContent=data.documents.reduce((sum,d)=>sum+d.pages.length,0);byId('source-total').textContent=data.documents.length;
  const diagnostic=data.structure_evaluation;
  if(diagnostic){
    byId('structure-evaluation').hidden=false;
    const panel=byId('structure-evaluation-content');panel.append(make('p','Development checks across the sampled sources, evaluated on raw extraction. These are not held-out accuracy results. Manual figure registration checks retention of a selected area, not automatic diagram understanding. Saved corrections do not change these baseline counts.'));
    const labels={cell_text:'Cell text',cell_symbol:'Scientific symbol',table_shape:'Table dimensions',caption_text:'Linked caption',figure_region:'Manual region registration'};
    for(const [kind,count] of Object.entries(diagnostic.summary.by_kind)){const row=make('div',undefined,'check-result');row.append(make('span',labels[kind]),make('span',`${count.matched} / ${count.total} checks matched`));panel.append(row);}
    for(const result of diagnostic.cases){const row=make('div',undefined,'check-result');row.append(make('span',result.id.replaceAll('-',' ')),make('span',result.matched?'Matched this check':`Unresolved · ${result.reason.replaceAll('_',' ')}`));panel.append(row);}
  }
  renderDocument();
})();
