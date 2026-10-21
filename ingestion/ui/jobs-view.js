(function(root,factory){
  'use strict';
  if(typeof module==='object' && module.exports)module.exports=factory();
  else {root.JobView=factory();root.JobView.start(root.document);}
})(globalThis,function(){
  'use strict';
  const labels={queued:'Queued',running:'Processing',paused:'Paused',cancelled:'Cancelled',cancelling:'Cancelling',interrupted:'Interrupted',source_required:'Source required',completed_with_errors:'Needs retry',awaiting_review:'Extraction saved · needs review'};
  function summary(jobs){return {jobs:jobs.length,saved:jobs.reduce((n,j)=>n+j.units.filter(u=>u.state==='succeeded').length,0),failed:jobs.reduce((n,j)=>n+j.units.filter(u=>u.state==='failed').length,0)};}
  function assetUrl(job,name){
    if(!/^[0-9a-f]{32}$/.test(job.job_id) || !/^unit-\d{3}(?:-image-\d{2})?\.jpg$/.test(name))throw new Error('Invalid snapshot asset.');
    return `${job.job_id}/${name}`;
  }
  function resultFor(job,number){const found=job.results.filter(r=>r.unit_number===number);if(found.length>1)throw new Error('Ambiguous unit result.');return found[0] || null;}
  function start(document){
    const data=JSON.parse(document.getElementById('job-data').textContent),byId=id=>document.getElementById(id);
    const make=(tag,text,className)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(className)n.className=className;return n;};
    let job=data.jobs[0],selected=job.units[0].number;
    const counts=summary(data.jobs);byId('jobs-total').textContent=counts.jobs;byId('saved-total').textContent=counts.saved;byId('failed-total').textContent=counts.failed;
    function showPreview(parent,name,label){const image=make('img',undefined,'job-preview');image.src=assetUrl(job,name);image.alt=label;parent.append(image);}
    function showUnit(){
      byId('unit-list').replaceChildren();job.units.forEach(u=>{const label=job.format==='pptx'?'Slide':job.format==='pdf'?'Page':'Image';const b=make('button',`${label} ${u.number} · ${u.state==='succeeded'?'Saved':u.state}`);b.setAttribute('aria-pressed',String(u.number===selected));b.onclick=()=>{selected=u.number;showUnit();};byId('unit-list').append(b);});
      const state=job.units.find(u=>u.number===selected),result=resultFor(job,selected),preview=byId('preview-content'),content=byId('unit-content'),issues=byId('unit-issues');
      preview.replaceChildren();content.replaceChildren();issues.replaceChildren();
      byId('unit-summary').textContent=`Unit ${selected} · ${state.state} · ${state.attempts} attempt${state.attempts===1?'':'s'}${result?.hidden?' · Hidden source slide':''}. No content approved.`;
      if(!result){
        const box=make('div',undefined,'preview-placeholder');box.append(make('strong','No saved extraction for this unit'),make('p','Completed units remain available while this one waits or needs a retry.'));preview.append(box);
        content.append(make('p',state.error || 'This unit has not reached a successful checkpoint.','field-help'));
        byId('preview-note').textContent='A missing checkpoint is an operational state, not evidence that the source has no content.';return;
      }
      result.issues.forEach(issue=>issues.append(make('span',issue.replaceAll('_',' '),'flag')));
      if(result.preview){showPreview(preview,result.preview,`Source preview, unit ${selected}`);byId('preview-note').textContent='Retained source preview. Small notation and scientific relationships remain unverified.';}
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
      const prefix=`python -m ingestion.jobs --db '${data.store_path.replaceAll("'","''")}'`;
      details.append(make('p','Resume processing with the same original and extraction configuration. Completed checkpoints are reused. These PowerShell commands act on the live store; this page stays a snapshot.'));
      if(job.state==='cancelled')details.append(make('code',`${prefix} resume ${job.job_id}`));
      details.append(make('code',`${prefix} run ${job.job_id}${job.state==='completed_with_errors'?' --retry-failed':''}`));
      if(job.state==='source_required')details.append(make('p','Use run --source-path with the exact original at its new location; the fingerprint must match.'));
      details.append(make('p','These new job units are not yet connected to the earlier PDF correction workspace. No text, table, or scientific-structure review is implied by a saved checkpoint.'));showUnit();
      details.append(make('h3','Processing history'));
      const timeline=make('ol',undefined,'job-timeline');
      for(const event of job.events){const item=make('li');item.append(make('strong',event.event.replaceAll('_',' ')),make('span',`${event.number===null?'':`Unit ${event.number} · `}${new Date(event.time*1000).toLocaleString()}${event.detail?` · ${event.detail}`:''}`));timeline.append(item);}details.append(timeline);
      if(job.events_truncated)details.append(make('p','Only the latest 1,000 events are included in this snapshot. The store retains the full history.'));
    }
    byId('export-job').onclick=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(job)],{type:'application/json'}));const a=make('a');a.href=url;a.download=`import-job-${job.job_id}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);byId('job-export-status').textContent='JSON export requested. Preview files remain in this snapshot folder; source originals stay at their original location.';};
    render();
  }
  return Object.freeze({summary,assetUrl,resultFor,start});
});
