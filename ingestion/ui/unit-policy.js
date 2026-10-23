(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory(require('./review-store.js'),require('../../contracts/review-v2.schema.json'));
  else root.UnitPolicy=factory(root.ReviewStore,root.ReviewContract);
})(globalThis,function(store,contract){
  'use strict';
  const canonical=value=>JSON.stringify(value,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
  const copy=value=>JSON.parse(JSON.stringify(value));
  const require=(ok,message)=>{if(!ok)throw new Error(message);};
  const fields=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
  const checks=['source_compared','text_scope_complete','structures_checked','exclusions_reviewed'];
  const version=contract.properties.schema_version.const,visibilities=contract.$defs.visibility.enum;
  const empty=bundle=>({schema_version:version,kind:'job_review_session',bundle_sha256:bundle.bundle_sha256,text_reviews:store.empty(),unit_decisions:{schema_version:version,kind:'unit_readiness_reviews',bundle_sha256:bundle.bundle_sha256,records:[]}});
  function snapshot(unit,reviews){const latest=new Map(reviews.records.map(r=>[store.key(r),r.revisions.at(-1)]));return unit.targets.map(target=>({target,revision:copy(latest.get(target)||null)}));}
  function validateMembership(bundle){
    require(bundle.schema_version===version,'Unsupported review bundle; reproject legacy checkpoints into a new version-2 workspace.');
    const units=new Map(bundle.units.map(u=>[u.key,u])),targets=new Map(bundle.targets.map(t=>[store.key(t),t])),referenced=new Set();
    require(units.size===bundle.units.length,'Duplicate review unit identity.');
    require(targets.size===bundle.targets.length,'Duplicate review target identity.');
    for(const [key,unit] of units){
      require(contract.$defs.unit.properties.kind.enum.includes(unit.kind)&&visibilities.includes(unit.source_visibility)&&((unit.kind==='pptx')===(unit.source_visibility!=='not_applicable')),'Invalid or missing source visibility classification.');
      for(const ref of unit.targets){
        require(targets.has(ref)&&!referenced.has(ref),'Unknown or duplicate unit target reference.');
        require(targets.get(ref).unit_key===key,'Review target parent differs from its source unit.');referenced.add(ref);
      }
      for(const table of unit.tables||[])for(const row of table.rows)for(const cell of row)
        require(cell.target_key===null||unit.targets.includes(cell.target_key),'Table cell target belongs to another source unit.');
    }
    require(referenced.size===targets.size,'Review target is not listed by its source unit.');
  }
  function readiness(bundle,session){
    validateMembership(bundle);
    require(fields(session,['schema_version','kind','bundle_sha256','text_reviews','unit_decisions'])&&session.schema_version===version&&session.kind==='job_review_session'&&/^[0-9a-f]{64}$/.test(session.bundle_sha256),'Unsupported job review session; export a version-2 session from a current workspace.');
    require(new TextEncoder().encode(canonical(session)).length<=2*1024*1024,'Review session exceeds 2 MiB.');
    store.validate(session.text_reviews,bundle.targets);
    const decisions=session.unit_decisions;
    require(fields(decisions,['schema_version','kind','bundle_sha256','records'])&&decisions.schema_version===version&&decisions.kind==='unit_readiness_reviews'&&/^[0-9a-f]{64}$/.test(decisions.bundle_sha256),'Unsupported unit readiness format.');
    require(Array.isArray(decisions.records)&&decisions.records.length<=250,'Invalid unit decision count.');
    const units=new Map(bundle.units.map(u=>[u.key,u])),records=new Map(),histories=new Map(session.text_reviews.records.map(r=>[store.key(r),r.revisions]));
    for(const record of decisions.records){
      require(fields(record,contract.$defs.scopeRecord.required),'Invalid unit review fields.');
      const unit=units.get(record.unit_key);require(unit&&!records.has(record.unit_key),'Unknown or duplicate reviewed unit.');
      require(record.unit_sha256===unit.review_sha256,'Unit extraction or preview changed since scope review.');
      require(['ready_for_pack','excluded'].includes(record.state)&&record.eligible_for_answer_index===false,'Invalid unit readiness state.');
      require(typeof record.include_hidden_source==='boolean'&&(!record.include_hidden_source||(unit.source_visibility==='hidden'&&record.state==='ready_for_pack')),'Hidden-source inclusion requires a hidden unit and an included scope decision.');
      require(typeof record.reviewer==='string'&&Array.from(record.reviewer).length<=80&&Boolean(record.reviewer.trim())&&typeof record.reason==='string'&&Array.from(record.reason).length<=2000,'Unit reviewer or reason is invalid.');
      require(fields(record.checks,checks)&&Object.values(record.checks).every(v=>typeof v==='boolean'),'Invalid unit verification checks.');
      require(Array.isArray(record.selected_visuals)&&record.selected_visuals.every(v=>typeof v==='string'&&unit.visuals.some(x=>x.id===v))&&new Set(record.selected_visuals).size===record.selected_visuals.length,'Unknown or duplicate selected figure.');
      if(record.state==='excluded')require(Boolean(record.reason.trim())&&!record.selected_visuals.length&&!Object.values(record.checks).some(Boolean),'Excluding a unit requires a reason and no verification claims.');
      const saved=record.text_review_snapshot;
      require(Array.isArray(saved)&&saved.every(s=>fields(s,['target','revision']))&&canonical(saved.map(s=>s.target))===canonical(unit.targets),'Scope review text targets differ from the source unit.');
      require(saved.every(s=>s.revision===null||(histories.get(s.target)||[]).some(r=>canonical(r)===canonical(s.revision))),'Scope review refers to an unknown text revision.');
      require(typeof record.updated_at==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(record.updated_at)&&Number.isFinite(Date.parse(record.updated_at))&&new Date(record.updated_at).toISOString()===record.updated_at,'Invalid scope review timestamp.');
      records.set(record.unit_key,record);
    }
    return bundle.units.map(unit=>{
      const record=records.get(unit.key),revisions=snapshot(unit,session.text_reviews),blockers=[];
      if(unit.extraction_state!=='succeeded')blockers.push('extraction_not_checkpointed');
      if(unit.source_visibility==='unknown')blockers.push('source_visibility_unknown');
      if(unit.source_visibility==='hidden'&&!record?.include_hidden_source)blockers.push('hidden_source_inclusion_required');
      if(!unit.preview)blockers.push('source_preview_missing');
      if(revisions.some(r=>!r.revision||!['verified_text','excluded'].includes(r.revision.state)))blockers.push('text_regions_need_review');
      if(!record)blockers.push('unit_scope_not_reviewed');
      else if(record.state==='excluded')return {unit_key:unit.key,state:'excluded',blockers:[],text_review_snapshot:revisions};
      else {
        if(canonical(record.text_review_snapshot)!==canonical(revisions))blockers.push('text_changed_since_unit_review');
        if(!Object.values(record.checks).every(Boolean))blockers.push('source_or_structure_checks_incomplete');
        if(!revisions.some(r=>r.revision?.state==='verified_text')&&!record.selected_visuals.length)blockers.push('no_reviewed_content_selected');
      }
      return {unit_key:unit.key,state:blockers.length?'needs_review':'ready_for_pack',blockers,text_review_snapshot:revisions};
    });
  }
  function saveScope(session,bundle,unit,draft){
    readiness(bundle,session);const next=copy(session);
    const record={...copy(draft),unit_key:unit.key,unit_sha256:unit.review_sha256,text_review_snapshot:snapshot(unit,next.text_reviews),eligible_for_answer_index:false};
    next.unit_decisions.records=next.unit_decisions.records.filter(r=>r.unit_key!==unit.key);next.unit_decisions.records.push(record);
    const state=readiness(bundle,next).find(r=>r.unit_key===unit.key);
    require(record.state==='excluded'||state.state==='ready_for_pack',`Unit still needs review: ${state.blockers.join(', ').replaceAll('_',' ')}.`);
    return next;
  }
  function merge(local,incoming,bundle){
    readiness(bundle,local);readiness(bundle,incoming);
    const next=copy(local);next.text_reviews=store.merge(local.text_reviews,incoming.text_reviews,bundle.targets);
    for(const record of incoming.unit_decisions.records){
      const previous=next.unit_decisions.records.find(r=>r.unit_key===record.unit_key);
      require(!previous||canonical(previous)===canonical(record),'Conflicting unit scope review. Export both copies before resolving.');
      if(!previous)next.unit_decisions.records.push(copy(record));
    }
    readiness(bundle,next);return next;
  }
  return Object.freeze({empty,canonical,copy,snapshot,readiness,saveScope,merge,validateMembership});
});
