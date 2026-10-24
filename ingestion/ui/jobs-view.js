(function(root,factory){
  'use strict';
  if(typeof module==='object' && module.exports)module.exports=factory();
  else {root.JobView=factory();root.JobView.start(root.document);}
})(globalThis,function(){
  'use strict';
  const labels={queued:'Queued',running:'Processing',paused:'Paused',cancelled:'Cancelled',cancelling:'Cancelling',interrupted:'Interrupted',source_required:'Source required',completed_with_errors:'Needs retry',awaiting_review:'Extraction saved · needs review'};
  function summary(jobs){return {jobs:jobs.length,saved:jobs.reduce((n,j)=>n+j.units.filter(u=>u.state==='succeeded').length,0),failed:jobs.reduce((n,j)=>n+j.units.filter(u=>u.state==='failed').length,0)};}
  function assetUrl(job,name){
    if(!/^[0-9a-f]{32}$/.test(job.job_id) || !/^(?:unit-\d{3}(?:-image-\d{2})?|render-\d{3})\.jpg$/.test(name))throw new Error('Invalid snapshot asset.');
    return `${job.job_id}/${name}`;
  }
  function resultFor(job,number){const found=job.results.filter(r=>r.unit_number===number);if(found.length>1)throw new Error('Ambiguous unit result.');return found[0] || null;}
  function runnerPrefix(data){
    const quote=value=>`'${value.replaceAll("'","''")}'`;
    if(data.runner?.kind==='bounded_documents')return `python -m ingestion.documents --db ${quote(data.store_path)} --stage-root ${quote(data.runner.stage_root)}`;
    return `python -m ingestion.jobs --db ${quote(data.store_path)}`;
  }
  function start(document){
    const data=JSON.parse(document.getElementById('job-data').textContent),byId=id=>document.getElementById(id);
    const make=(tag,text,className)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(className)n.className=className;return n;};
    let job=data.jobs[0],selected=job.units[0].number;
    let readyRows=[];
    function highlight(box,locate=false){const svg=byId('source-region');svg.replaceChildren();if(box){const rect=document.createElementNS('http://www.w3.org/2000/svg','rect');['x','y','width','height'].forEach((name,i)=>rect.setAttribute(name,String([box[0],box[1],box[2]-box[0],box[3]-box[1]][i])));svg.append(rect);}if(locate&&!byId('full-source-stage').hidden)byId('full-source-stage').scrollIntoView({block:'start'});}
    const reviewer=globalThis.UnitReviewUi.mount(byId('review-panel'),{bundle:data.review_bundle,initialSession:data.review_session,onHighlight:highlight,onChange(rows){
      readyRows=rows;const ready=rows.filter(r=>r.state==='ready_for_pack').length,excluded=rows.filter(r=>r.state==='excluded').length;
      byId('review-progress').textContent=`${ready} units ready for a source pack · ${excluded} excluded · ${rows.length-ready-excluded} need review. No answer evidence approved.`;
      byId('export-reviewed-pack').disabled=ready===0||rows.some(r=>r.state==='needs_review');
      for(const b of byId('unit-list').children){const row=rows.find(r=>r.unit_key===`${job.job_id}:${b.dataset.number}`);if(row)b.title=row.state.replaceAll('_',' ');}
    }});
    const counts=summary(data.jobs);byId('jobs-total').textContent=counts.jobs;byId('saved-total').textContent=counts.saved;byId('failed-total').textContent=counts.failed;
    function showPreview(parent,name,label){const image=make('img',undefined,'job-preview');image.src=assetUrl(job,name);image.alt=label;parent.append(image);}
    function showUnit(){
      byId('unit-list').replaceChildren();job.units.forEach(u=>{const label=job.format==='pptx'?'Slide':job.format==='pdf'?'Page':'Image';const b=make('button',`${label} ${u.number} · ${u.state==='succeeded'?'Saved':u.state}`);b.dataset.number=u.number;b.title=readyRows.find(r=>r.unit_key===`${job.job_id}:${u.number}`)?.state.replaceAll('_',' ')||u.state;b.setAttribute('aria-pressed',String(u.number===selected));b.onclick=()=>{selected=u.number;showUnit();};byId('unit-list').append(b);});
      const state=job.units.find(u=>u.number===selected),result=resultFor(job,selected),preview=byId('preview-content'),content=byId('unit-content'),issues=byId('unit-issues');
      preview.replaceChildren();content.replaceChildren();issues.replaceChildren();
      const common=data.review_bundle.units.find(u=>u.key===`${job.job_id}:${selected}`);byId('full-source-stage').hidden=!common.preview;
      if(common.preview){const [owner,name]=common.preview.split('/');if(owner!==job.job_id)throw new Error('Unexpected source preview owner.');byId('full-source-image').src=assetUrl(job,name);byId('full-source-image').alt=`Original source preview, ${job.source.name}, unit ${selected}`;}
      reviewer.show(common.key);
      byId('unit-summary').textContent=`Unit ${selected} · ${state.state} · ${state.attempts} attempt${state.attempts===1?'':'s'}${result?.hidden?' · Hidden source slide':''}. No content approved.`;
      if(!result){
        const box=make('div',undefined,'preview-placeholder');box.append(make('strong','No saved extraction for this unit'),make('p','Completed units remain available while this one waits or needs a retry.'));preview.append(box);
        content.append(make('p',state.error || 'This unit has not reached a successful checkpoint.','field-help'));
        byId('preview-note').textContent='A missing checkpoint is an operational state, not evidence that the source has no content.';return;
      }
      result.issues.forEach(issue=>issues.append(make('span',issue.replaceAll('_',' '),'flag')));
      if(common.preview){byId('preview-note').textContent=common.rendering?'Complete slide rendered by LibreOffice, including source crop/layout. Fonts and effects can differ from PowerPoint; compare before verifying.':'Retained source preview. Small notation and scientific relationships remain unverified.';}
      else {
        const box=make('div',undefined,'preview-placeholder');box.append(make('strong','Full slide rendering is unavailable'),make('p','Text and table candidates are listed separately. Embedded images below are source assets, not rendered slides.'));preview.append(box);
        for(const block of result.blocks)if(block.preview)showPreview(preview,block.preview,`Unrendered embedded source image, slide ${selected}`);
        byId('preview-note').textContent='The slide’s crop, theme, group transforms, inherited layout, and drawing effects are not reconstructed here.';
      }
      if(result.ocr && result.ocr.status==='recognized_unverified'){
        const section=make('section',undefined,'checkpoint-block');section.append(make('h4','Local OCR · unverified'),make('pre',result.ocr.text));content.append(section);
      } else if(job.format==='image'){content.append(make('p','Image text has not been transcribed. OCR was not requested for this checkpoint.','field-help'));}
      for(const block of result.blocks){
        const section=make('section',undefined,'checkpoint-block');section.append(make('h4',`${block.kind.replaceAll('_',' ')} · ${block.id}`));
        if(block.kind==='table'){
          const wrap=make('div',undefined,'table-scroll'),table=make('table',undefined,'checkpoint-table');wrap.tabIndex=0;wrap.setAttribute('aria-label','Candidate table, scroll if needed');
          table.append(make('caption','Source cell order · merged-cell layout unverified'));
          for(const row of block.rows){const tr=make('tr');for(const cell of row){const td=make('td',cell.paragraphs.map(p=>p.text).join('\n'));if(Object.keys(cell.merge_attributes).length)td.append(make('small',`Source attributes: ${JSON.stringify(cell.merge_attributes)}`));tr.append(td);}table.append(tr);}wrap.append(table);section.append(wrap);
        }else if(block.text!==undefined)section.append(make('pre',block.text || '(No native text returned)'));
        else if(block.kind==='unsupported_graphic')section.append(make('p','This graphic was detected but not interpreted.','field-help'));
        else if(block.kind==='image')section.append(make('p','Image pixels are retained as a source preview when supported; labels and meaning remain unverified.','field-help'));
        if(block.flags?.length){const flags=make('div',undefined,'candidate-flags');block.flags.forEach(f=>flags.append(make('span',f.replaceAll('_',' '),'flag')));section.append(flags);}
        if(block.paragraphs){const details=make('details');details.append(make('summary','Text runs & baseline metadata'),make('pre',JSON.stringify(block.paragraphs,null,2)));section.append(details);}
        content.append(section);
      }
    }
    function render(){
      byId('jobs').replaceChildren();data.jobs.forEach(j=>{const b=make('button',undefined,'source-button');b.setAttribute('aria-pressed',String(j===job));const label=make('span');label.append(make('strong',j.source.name),make('small',labels[j.state] || j.state));b.append(label);b.onclick=()=>{job=j;selected=j.units[0].number;render();};byId('jobs').append(b);});
      byId('job-format').textContent=`${job.format.toUpperCase()} / ${job.source.origin.replaceAll('_',' ')}`;byId('job-title').textContent=job.source.name;byId('job-state').textContent=labels[job.state] || job.state;
      byId('job-coverage').textContent=`${job.units.length} selected of ${job.source_units} source units · Source authority unverified`;
      const details=byId('job-details');details.replaceChildren();details.append(make('p',`Job ${job.job_id}`),make('p',`Original fingerprint: ${job.document_id}`));
      if(job.error)details.append(make('p',job.error));
      const prefix=runnerPrefix(data);
      details.append(make('p','Resume processing with the same original and extraction configuration. Completed checkpoints are reused. These PowerShell commands act on the live store; this page stays a snapshot.'));
      if(job.state==='cancelled')details.append(make('code',`${prefix} resume ${job.job_id}`));
      details.append(make('code',`${prefix} run ${job.job_id}${job.state==='completed_with_errors'?' --retry-failed':''}`));
      if(job.state==='source_required')details.append(make('p',data.runner?.kind==='bounded_documents'?'Create again from the exact original to restage matching bytes; completed checkpoints remain saved.':'Use run --source-path with the exact original at its new location; the fingerprint must match.'));
      details.append(make('p','Source review overlays preserve this checkpoint. A reviewed source pack remains separate from textbook authority and answer approval.'));showUnit();
      details.append(make('h3','Processing history'));
      const timeline=make('ol',undefined,'job-timeline');
      for(const event of job.events){const item=make('li');item.append(make('strong',event.event.replaceAll('_',' ')),make('span',`${event.number===null?'':`Unit ${event.number} · `}${new Date(event.time*1000).toLocaleString()}${event.detail?` · ${event.detail}`:''}`));timeline.append(item);}details.append(timeline);
      if(job.events_truncated)details.append(make('p','Only the latest 1,000 events are included in this snapshot. The store retains the full history.'));
    }
    byId('export-job').onclick=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(job)],{type:'application/json'}));const a=make('a');a.href=url;a.download=`import-job-${job.job_id}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);byId('job-export-status').textContent='JSON export requested. Preview files remain in this snapshot folder; source originals stay at their original location.';};
    function download(value,name){const url=URL.createObjectURL(new Blob([JSON.stringify(value)],{type:'application/json'}));const a=make('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
    byId('export-session').onclick=()=>{try{download(reviewer.getSession(),'source-studio-job-review.json');byId('job-export-status').textContent='Saved review session export requested. Keep it before moving browsers or clearing local data.';}catch(error){byId('job-export-status').textContent=error.message;}};
    byId('import-session').onclick=()=>byId('session-file').click();
    byId('session-file').onchange=async()=>{try{const file=byId('session-file').files[0];if(!file)return;if(file.size>2*1024*1024)throw new Error('Review session exceeds 2 MiB.');reviewer.importSession(JSON.parse(await file.text()));byId('job-export-status').textContent='Review session checked and merged. Local drafts are preserved.';}catch(error){byId('job-export-status').textContent=`Import rejected; saved review unchanged. ${error.message}`;}finally{byId('session-file').value='';}};
    async function exportPack(mode){try{const pack=await globalThis.SourcePack.build(data.pack_source,reviewer.getSession(),{title:byId('pack-name').value,version:byId('pack-version').value,mode});download(pack,`source-pack-${pack.version}-${mode}.ncertpack.json`);byId('pack-status').textContent=`${mode==='draft'?'Draft':'Reviewed source'} pack export requested with embedded previews and source provenance. It remains unapproved for answers.`;}catch(error){byId('pack-status').textContent=error.message;}}
    byId('export-draft-pack').onclick=()=>exportPack('draft');byId('export-reviewed-pack').onclick=()=>exportPack('reviewed');
    render();
  }
  return Object.freeze({summary,assetUrl,resultFor,runnerPrefix,start});
});
