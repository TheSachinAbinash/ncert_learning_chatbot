/* Source Studio's common editor for checkpointed pages, images, and slide cells. */
(function(root){
  'use strict';
  root.UnitReviewUi={mount(container,options){
    const document=container.ownerDocument,policy=root.UnitPolicy,store=root.ReviewStore,bundle=options.bundle;
    const make=(tag,text,className)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(className)n.className=className;return n;};
    const button=(text,action,className='button secondary')=>{const b=make('button',text,className);b.type='button';b.onclick=()=>act(action);return b;};
    const field=(parent,label,element)=>{const wrapper=make('label',undefined,'review-field');wrapper.append(make('span',label),element);parent.append(wrapper);return element;};
    const targets=new Map(bundle.targets.map(t=>[store.key(t),t])),drafts=new Map(),scopeDrafts=new Map(),selection=new Map();
    const stateLabels={corrected_pending_review:'Awaiting text review',verified_text:'Text verified',needs_correction:'Needs correction',excluded:'Excluded'};
    let session=policy.copy(options.initialSession||policy.empty(bundle)),unit=null,persistent=true,lastReviewer='',message='';
    const storageKey='ncert.source-studio.job-review.v2:'+Array.from(new Set(bundle.units.map(u=>u.job_id))).sort().join('|');
    policy.readiness(bundle,session);
    try{const saved=localStorage.getItem(storageKey);if(saved)session=policy.merge(session,JSON.parse(saved),bundle);}
    catch(_){persistent=false;message='An incompatible browser copy was preserved untouched. New decisions remain in memory; export a session to keep them.';}
    function notify(){options.onChange?.(policy.readiness(bundle,session));}
    function persist(){try{if(persistent)localStorage.setItem(storageKey,JSON.stringify(session));}catch(_){persistent=false;}notify();}
    function act(action){try{action();}catch(error){message=error.message;status();}}
    function status(){const n=container.querySelector('[data-review-status]');if(n)n.textContent=message+(persistent?'':' Browser storage unavailable: export this session before closing.');}
    function saved(key){return session.text_reviews.records.find(r=>store.key(r)===key)?.revisions.at(-1);}
    function render(){
      container.replaceChildren();if(!unit)return;
      const heading=make('div',undefined,'correction-heading');heading.append(make('h3','Text review'));
      const state=policy.readiness(bundle,session).find(r=>r.unit_key===unit.key);heading.append(make('span',state.state.replaceAll('_',' '),'review-pill'));container.append(heading);
      if(unit.targets.length){
        const selector=make('select');for(const key of unit.targets){const target=targets.get(key),option=make('option',target.label);option.value=key;selector.append(option);}
        const key=selection.get(unit.key)||unit.targets[0];selector.value=key;field(container,'Source region',selector);
        selector.onchange=()=>{selection.set(unit.key,selector.value);render();};
        const target=targets.get(key),revision=saved(key),draft=drafts.get(key);
        options.onHighlight?.(target.bbox);
        container.append(make('p',target.context.cell_geometry_available===false?'The table area is highlighted. Individual cell geometry is unavailable; compare its source row and column.':target.bbox?'The selected source area is highlighted.':'Geometry is unresolved. Compare the complete source unit.','field-help'));
        const raw=make('details');raw.append(make('summary','Original extraction · preserved'),make('pre',target.text||'(No text extracted)','raw-region-text'));container.append(raw);
        const editor=make('textarea');editor.rows=6;editor.maxLength=20000;editor.spellcheck=false;editor.value=draft?.text??revision?.text??target.text;field(container,'Working transcription',editor);
        container.append(make('p','Transcribe only visible source content. Preserve notation, case, and reading order. Do not add explanations or guesses.','field-help'));
        if(target.alternatives?.some(a=>a.text&&a.text!==target.text)){
          const choices=make('div',undefined,'review-actions');target.alternatives.filter(a=>a.text&&a.text!==target.text).forEach(a=>choices.append(button(`Use ${a.method} as draft`,()=>{editor.value=a.text;edit(true);},'text-button')));container.append(choices);
        }
        const fields=make('div',undefined,'review-fields'),reviewer=make('input'),reason=make('textarea');reviewer.maxLength=80;reviewer.value=draft?.reviewer??revision?.reviewer??lastReviewer;reason.rows=2;reason.maxLength=2000;reason.value=draft?.reason??revision?.reason??'';field(fields,'Reviewer',reviewer);field(fields,'Review note / exclusion reason',reason);container.append(fields);
        const checks=make('fieldset',undefined,'verification-checks');checks.append(make('legend','Text verification'));
        const source=make('input'),complete=make('input');source.type=complete.type='checkbox';source.checked=draft?.checks.compared_with_source??revision?.checks.compared_with_source??false;complete.checked=draft?.checks.text_complete_for_region??revision?.checks.text_complete_for_region??false;
        for(const [input,label] of [[source,'I compared this text against the source preview.'],[complete,'It preserves the visible text and notation for this region.']]){const l=make('label');l.append(input,make('span',label));checks.append(l);}container.append(checks);
        const marker=make('p',draft?'Unsaved edits':stateLabels[revision?.state]||'Unreviewed','field-help');container.append(marker);
        function value(){return {text:editor.value,reason:reason.value,reviewer:reviewer.value,checks:{compared_with_source:source.checked,text_complete_for_region:complete.checked}};}
        function edit(clear){if(clear){source.checked=false;complete.checked=false;}lastReviewer=reviewer.value;drafts.set(key,value());marker.textContent='Unsaved edits · verification cleared when text or reviewer changes.';}
        editor.oninput=reviewer.oninput=reason.oninput=()=>edit(true);source.onchange=complete.onchange=()=>edit(false);
        function save(state){
          const draft=value();if(state!=='verified_text')draft.checks={compared_with_source:false,text_complete_for_region:false};
          session={...session,text_reviews:store.append(session.text_reviews,target,{...draft,state,updated_at:new Date().toISOString()},bundle.targets)};
          drafts.delete(key);message='Text decision saved. Unit readiness is recomputed from the current revisions.';persist();render();
        }
        const actions=make('div',undefined,'review-actions');actions.append(button('Save correction',()=>save('corrected_pending_review')),button('Verify text',()=>save('verified_text'),'button primary'),button('Needs correction',()=>save('needs_correction'),'text-button'),button('Exclude text',()=>save('excluded'),'text-button'),button('Discard unsaved edits',()=>{drafts.delete(key);render();},'text-button'));
        actions.children[1].disabled=!target.reviewable;container.append(actions);
        if(!target.reviewable)container.append(make('p','A full source preview is required before text can be verified. Add the source render or exclude this unit with a reason.','field-help'));
        const history=make('details',undefined,'revision-history'),records=session.text_reviews.records.find(r=>store.key(r)===key)?.revisions||[];history.append(make('summary',`Revision history (${records.length})`));
        const list=make('ol');[...records].reverse().forEach(r=>{const item=make('li');item.append(make('strong',`Revision ${r.revision} · ${stateLabels[r.state]}`),make('p',`${r.reviewer} · ${r.updated_at}`),make('pre',r.text));if(r.reason)item.append(make('p',r.reason));list.append(item);});history.append(list);container.append(history);
      }else container.append(make('p','No editable text regions are available. Resolve extraction failures before reviewing, or exclude this unit with a reason.','field-help'));
      renderScope(state);const info=make('p',undefined,'field-help');info.dataset.reviewStatus='';info.setAttribute('role','status');container.append(info);status();
    }
    function renderScope(state){
      const section=make('section',undefined,'unit-scope');section.append(make('h3','Source relationships & unit readiness'));
      section.append(make('p','Table layout, image meaning, missing content, and reading order need a separate source comparison. A text verification alone does not finish this unit.','field-help'));
      for(const table of unit.tables){
        const details=make('details');details.append(make('summary',`Table ${table.id} · layout unverified`));
        details.append(button('Locate table',()=>options.onHighlight?.(table.bbox,true),'text-button'));
        const wrap=make('div',undefined,'table-scroll'),grid=make('table',undefined,'checkpoint-table');wrap.tabIndex=0;
        for(const row of table.rows){const tr=make('tr');for(const cell of row){const td=make('td'),revision=cell.target_key?saved(cell.target_key):null;const text=revision?.state==='excluded'?'Excluded':revision?.text??cell.text??'Unresolved source cell';
          if(cell.target_key)td.append(button(text||'(No text)',()=>{selection.set(unit.key,cell.target_key);render();container.querySelector('textarea')?.focus();},'table-cell-content'));else td.textContent=text||'(No text returned)';tr.append(td);}grid.append(tr);}wrap.append(grid);details.append(wrap);section.append(details);
      }
      const previous=session.unit_decisions.records.find(r=>r.unit_key===unit.key),draft=scopeDrafts.get(unit.key),stale=state.blockers.includes('text_changed_since_unit_review'),value=draft||(stale&&previous?{...previous,checks:{}}:previous);
      const selected=new Set(value?.selected_visuals||[]),visualInputs=[];
      for(const visual of unit.visuals){const row=make('div',undefined,'figure-choice'),input=make('input');input.type='checkbox';input.checked=selected.has(visual.id);const label=make('label');label.append(input,make('span',visual.label));row.append(label,button('Locate',()=>options.onHighlight?.(visual.bbox,true),'text-button'));section.append(row);visualInputs.push([input,visual.id]);}
      if(unit.visuals.length)section.append(make('p','Choose original visual regions to retain in the pack. Unselected regions remain in the raw source record. No diagram is generated or scientifically certified.','field-help'));
      const fields=make('div',undefined,'review-fields'),reviewer=make('input'),reason=make('textarea');reviewer.maxLength=80;reviewer.value=value?.reviewer||lastReviewer;reason.rows=2;reason.maxLength=2000;reason.value=value?.reason||'';field(fields,'Unit reviewer',reviewer);field(fields,'Scope notes / reason for exclusion',reason);section.append(fields);
      const checks=make('fieldset',undefined,'verification-checks');checks.append(make('legend','Before marking this unit ready'));
      const includeHidden=make('input');includeHidden.type='checkbox';includeHidden.checked=value?.include_hidden_source||false;
      if(unit.source_visibility==='hidden'){const label=make('label');label.append(includeHidden,make('span','Include this hidden source slide in lookup.'));checks.append(label);}
      if(unit.source_visibility==='unknown')section.append(make('p','Slide visibility is unknown. Re-extract the source before including this unit, or exclude it with a reason.','field-help'));
      const controls={};for(const [key,label] of [['source_compared','I compared the complete source preview.'],['text_scope_complete','The text regions cover the intended content, notation, and reading order.'],['structures_checked','I checked table relationships and visual content against the source.'],['exclusions_reviewed','I reviewed omissions, duplicate alternatives, and excluded content.']]){const input=make('input');input.type='checkbox';input.checked=value?.checks[key]||false;const l=make('label');l.append(input,make('span',label));checks.append(l);controls[key]=input;}section.append(checks);
      function draftValue(){return {reviewer:reviewer.value,reason:reason.value,selected_visuals:visualInputs.filter(([i])=>i.checked).map(([,id])=>id),include_hidden_source:unit.source_visibility==='hidden'&&includeHidden.checked,checks:Object.fromEntries(Object.entries(controls).map(([k,i])=>[k,i.checked]))};}
      function edit(clear){if(clear)Object.values(controls).forEach(i=>i.checked=false);scopeDrafts.set(unit.key,draftValue());}
      reviewer.oninput=reason.oninput=()=>edit(true);visualInputs.forEach(([input])=>input.onchange=()=>edit(true));Object.values(controls).forEach(input=>input.onchange=()=>edit(false));
      includeHidden.onchange=()=>edit(true);
      function save(state){
        const draft=draftValue();if(state==='excluded'){draft.checks=Object.fromEntries(Object.keys(controls).map(k=>[k,false]));draft.selected_visuals=[];draft.include_hidden_source=false;}
        session=policy.saveScope(session,bundle,unit,{...draft,state,updated_at:new Date().toISOString()});scopeDrafts.delete(unit.key);message='Unit scope decision saved. Pack readiness is separate from answer approval.';persist();render();
      }
      const actions=make('div',undefined,'review-actions');actions.append(button('Mark ready for pack',()=>{if(unit.targets.some(k=>drafts.has(k)))throw new Error('Save or discard this unit’s unsaved text before reviewing its scope.');save('ready_for_pack');},'button primary'),button('Exclude unit',()=>save('excluded')),button('Reopen unit review',()=>{session=policy.copy(session);session.unit_decisions.records=session.unit_decisions.records.filter(r=>r.unit_key!==unit.key);scopeDrafts.delete(unit.key);persist();render();},'text-button'),button('Discard scope draft',()=>{scopeDrafts.delete(unit.key);render();},'text-button'));section.append(actions);
      section.append(make('p',state.blockers.length?`Remaining: ${state.blockers.join(', ').replaceAll('_',' ')}.`:state.state==='excluded'?'This unit is explicitly excluded; its coverage and reason stay visible.':'Source review is ready for a pack. Textbook authority and answer support are still unapproved.','field-help'));container.append(section);
    }
    root.addEventListener('beforeunload',event=>{if(drafts.size||scopeDrafts.size||(!persistent&&(session.text_reviews.records.length||session.unit_decisions.records.length))){event.preventDefault();event.returnValue='';}});
    notify();
    return {show(key){unit=bundle.units.find(u=>u.key===key);render();},getSession(){if(drafts.size||scopeDrafts.size)throw new Error('Save or discard unsaved text and scope drafts before exporting.');policy.readiness(bundle,session);return policy.copy(session);},importSession(incoming){session=policy.merge(session,incoming,bundle);message='Session imported after source and revision checks.';persist();render();},selectTarget(key){if(unit?.targets.includes(key)){selection.set(unit.key,key);render();}},readiness(){return policy.readiness(bundle,session);}};
  }};
})(globalThis);
