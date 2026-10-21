/* Candidate layout view. A text correction never verifies a table relationship. */
(function(root, factory) {
  if(typeof module === 'object' && module.exports) module.exports = factory();
  else root.StructureView = factory();
})(globalThis, function() {
  'use strict';
  const key = record => JSON.stringify([record.source_id,record.document_id,record.page_number,record.region_id]);
  function tableModel(table, reviews) {
    const index = new Map(reviews.records.map(r=>[key(r),r.revisions.at(-1)]));
    return {...table, cells:table.cells.map(cell=>{
      const revision = cell.review_target_key ? index.get(cell.review_target_key) : null;
      return {...cell, display_text:revision?.state==='excluded'?null:revision?.text ?? cell.text,
        text_review_state:revision?.state || 'unreviewed',
        eligible_for_answer_index:false};
    }), status:'needs_review', eligible_for_answer_index:false};
  }
  function mount(root, callbacks) {
    const document = root.ownerDocument;
    const make=(tag,text,className)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(className)n.className=className;return n;};
    let current, selectedId=null, group='tables', location=null;
    const stateLabels={unreviewed:'Raw text',corrected_pending_review:'Correction awaiting review',verified_text:'Text verified · layout unverified',needs_correction:'Needs correction',excluded:'Excluded'};
    function render() {
      const {sourcePage,layout,reviews,imageUrl}=current;
      root.replaceChildren();
      const tabs=make('div',undefined,'structure-tabs');tabs.setAttribute('role','group');tabs.setAttribute('aria-label','Structure type');
      for(const [name,label] of [['tables','Tables'],['visual_regions','Images & figures']]) {
        const b=make('button',`${label} (${layout[name].length})`);b.setAttribute('aria-pressed',String(group===name));
        b.onclick=()=>{group=name;selectedId=null;render();};tabs.append(b);
      }
      root.append(tabs);
      const records=layout[group];
      if(!records.length){root.append(make('p',group==='tables'?'No table candidates were produced on this sampled page. This does not prove the source has no tables.':'No visual regions were registered on this sampled page. Vector figure detection is not implemented.','structure-help'));return;}
      const selected=records.find(r=>r.id===selectedId) || records[0];selectedId=selected.id;
      const list=make('div',undefined,'structure-selector');list.setAttribute('role','group');list.setAttribute('aria-label','Structure candidate');
      records.forEach((record,index)=>{const label=group==='tables'?`${record.method==='native_table'?'Native table':'Grid'} ${index+1}`:record.title;const b=make('button',label);b.setAttribute('aria-pressed',String(record===selected));b.onclick=()=>{selectedId=record.id;render();};list.append(b);});root.append(list);
      const heading=make('div',undefined,'structure-detail-heading');heading.append(make('h4',group==='tables'?`${selected.rows} rows × ${selected.columns} columns` : selected.title));
      const locate=make('button','Locate on source ↗','text-button');locate.onclick=()=>callbacks.onHighlight(selected.bbox);heading.append(locate);root.append(heading);
      const flags=make('div',undefined,'candidate-flags');selected.flags.forEach(f=>flags.append(make('span',f.replaceAll('_',' '),'flag')));root.append(flags);
      if(group==='tables') {
        const model=tableModel(selected,reviews);
        root.append(make('p',`Detector positions only. Headers and merged-cell spans are unresolved. ${selected.missing_slots} slots lack an extraction; ${selected.skipped_for_budget} crops were skipped for budget. Saved text decisions do not verify table layout.`,'structure-help'));
        const wrap=make('div',undefined,'table-scroll');wrap.tabIndex=0;wrap.setAttribute('role','region');wrap.setAttribute('aria-label','Candidate table, scroll horizontally if needed');
        const table=make('table',undefined,'candidate-table');table.append(make('caption',`${selected.method==='native_table'?'Native table extraction':'OCR cell grid'} · layout unverified`));
        const thead=make('thead'), headers=make('tr');headers.append(make('td',''));
        for(let c=0;c<model.columns;c++){const th=make('th',`C${c+1}`);th.scope='col';headers.append(th);}thead.append(headers);table.append(thead);
        const tbody=make('tbody');
        for(let r=0;r<model.rows;r++){
          const row=make('tr'), label=make('th',`R${r+1}`);label.scope='row';row.append(label);
          for(let c=0;c<model.columns;c++){
            const cell=model.cells[r*model.columns+c], td=make('td');
            const unavailable={not_extracted:'Not extracted',missing_slot:'Missing slot',native_null:'Unresolved native cell',failed:'OCR failed',blank:'No text returned'};
            const text=cell.text_review_state==='excluded'?'Excluded from transcription':cell.display_text || unavailable[cell.text_state] || 'No text returned';
            const content=make(cell.review_target_key?'button':'div',text,'table-cell-content');
            if(cell.review_target_key){content.onclick=()=>callbacks.onCellSelect(cell.review_target_key);content.setAttribute('aria-label',`Review row ${r+1}, column ${c+1}: ${text}`);}
            td.append(content,make('small',cell.review_target_key?stateLabels[cell.text_review_state]:'Cell geometry / individual review unavailable','cell-review-label'));
            if(cell.flags.includes('possible_merged_or_open_cell'))td.append(make('small','Open border or merged cell possible','cell-review-label'));
            row.append(td);
          }tbody.append(row);
        }table.append(tbody);wrap.append(table);root.append(wrap);
      } else {
        root.append(make('p',`Role: ${selected.role}. ${selected.method==='manual_source_region'?'Manually selected source area.':'Embedded image area from the PDF parser; it may be decoration, a scan, a table, or a figure.'} Scientific meaning and labels remain unverified.`,'structure-help'));
        const ns='http://www.w3.org/2000/svg', svg=document.createElementNS(ns,'svg'), image=document.createElementNS(ns,'image');
        const [x0,y0,x1,y1]=selected.bbox;svg.setAttribute('viewBox',`${x0} ${y0} ${x1-x0} ${y1-y0}`);svg.setAttribute('role','img');svg.setAttribute('aria-label',`Source crop: ${selected.title}`);svg.classList.add('structure-crop');
        svg.style.aspectRatio=String((x1-x0)/(y1-y0));image.setAttribute('href',imageUrl);image.setAttribute('width',sourcePage.width_points);image.setAttribute('height',sourcePage.height_points);image.setAttribute('preserveAspectRatio','none');svg.append(image);root.append(svg);
        root.append(make('p','Preview from the retained page image; enlarge the original for fine notation. No diagram has been redrawn or interpreted.','structure-help'));
        if(selected.caption){root.append(make('h4','Linked caption candidate'),make('p',selected.caption.text || 'No native text recovered in the annotated caption area.','caption-candidate'));const b=make('button','Locate caption on source ↗','text-button');b.onclick=()=>callbacks.onHighlight(selected.caption.bbox);root.append(b);}
        else root.append(make('p','No caption linked. Nearby prose is not automatically attached.','structure-help'));
      }
    }
    return {update(value){
      const nextLocation=JSON.stringify([value.sourceId,value.documentId,value.sourcePage.page_number]);
      if(nextLocation!==location){selectedId=null;group='tables';location=nextLocation;}
      current=value;render();
    }};
  }
  return Object.freeze({tableModel,mount});
});
