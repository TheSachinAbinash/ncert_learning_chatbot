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
    if(mode==='native') { text=page.native.native_text || ''; flags=page.native.flags; }
    else if(options.length) {
      options.forEach((c,i)=>{ const cell=c.cell; const label=cell ? `R${cell.row+1} · C${cell.column+1}${cell.grid_id.includes('part-1')?' · II':''}` : `${mode==='full_page'?'Page':'Region'} ${i+1}`; const b=make('button',label); b.setAttribute('aria-pressed',String(i===selected)); b.title=c.id; b.onclick=()=>{selected=i; renderContent();}; byId('candidate-list').append(b); });
      const chosen=options[selected]; text=chosen.status==='failed'?`OCR failed: ${chosen.error}`:chosen.text; flags=chosen.flags || []; box=chosen.bbox;
    } else { text='No candidates for this extraction method on the selected page.'; flags=['No automatic fallback or approval']; }
    flags.slice(0,8).forEach(f=>byId('candidate-flags').append(make('span',f.replaceAll('_',' '),'flag')));
    byId('recovered-content').textContent=text; highlight(box);
    renderEvaluation();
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
  function renderPage() {
    byId('page-list').replaceChildren();doc.pages.forEach(p=>{const b=make('button',`PDF page ${p.page_number}`);b.setAttribute('aria-pressed',String(p===page));b.onclick=()=>{page=p;selected=0;renderPage();};byId('page-list').append(b);});
    byId('sample-description').textContent=`${doc.pages.length} of ${doc.summary.source_pages} source pages sampled`;
    const imageUrl=`${doc.asset_prefix}/${page.preview}`;byId('source-image').src=imageUrl;byId('source-image').alt=`Original ${doc.subject} source, PDF page ${page.page_number}`;byId('open-preview').href=imageUrl;
    byId('source-location').textContent=`PDF page ${page.page_number} · Printed page label unverified. Highlighted rectangles show source crops, not verified word positions.`;
    byId('review-note').value=drafts[noteKey()] ?? notes[noteKey()]?.text ?? '';byId('note-status').textContent=Object.hasOwn(drafts,noteKey())?'Unsaved changes for this page.':'Notes stay in this browser. Saving is not ingestion approval.';
    const panel=byId('diagnostics-content');panel.replaceChildren();panel.append(make('p',`Source fingerprint: ${doc.document_id}`),make('p',`Engine: ${doc.engine.engine} · ${doc.engine.language || 'language unavailable'} · ${doc.summary.elapsed_seconds}s for this sampled run; not a device performance benchmark.`));
    const list=make('ul');doc.limitations.forEach(t=>list.append(make('li',t)));panel.append(list);
    const skipped=page.native.raster_regions_not_sampled || 0;if(skipped)panel.append(make('p',`${skipped} smaller raster regions were not sampled.`));
    renderContent();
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
  byId('export-notes').onclick=()=>{const payload={schema_version:1,kind:'review_notes_only',notes:Object.values(notes)};const url=URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:'application/json'}));const a=make('a');a.href=url;a.download='source-studio-review-notes.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
  byId('sample-total').textContent=data.documents.reduce((sum,d)=>sum+d.pages.length,0);byId('source-total').textContent=data.documents.length;
  renderDocument();
})();
