(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory(require('./unit-policy.js'),require('./review-store.js'),require('node:crypto').webcrypto);
  else root.SourcePack=factory(root.UnitPolicy,root.ReviewStore,root.crypto);
})(globalThis,function(policy,store,cryptoAPI){
  'use strict';
  const require=(ok,message)=>{if(!ok)throw new Error(message);};
  async function build(material,session,{title,version,mode='draft'}){
    require(typeof title==='string'&&Array.from(title.trim()).length>0&&Array.from(title.trim()).length<=120,'Pack title must be 1–120 characters.');
    require(typeof version==='string'&&/^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$/.test(version),'Pack version must use MAJOR.MINOR.PATCH.');
    require(['draft','reviewed'].includes(mode),'Pack mode must be draft or reviewed.');
    const bundle=JSON.parse(material.bundle_json),report=policy.readiness(bundle,session);
    require(material.schema_version===bundle.schema_version&&material.kind==='job_review_source_material','Unsupported source material; reproject checkpoints into a current workspace.');
    if(mode==='reviewed'){
      require(report.every(r=>['ready_for_pack','excluded'].includes(r.state)),'Reviewed pack blocked: selected units still need source/text/structure review.');
      require(report.some(r=>r.state==='ready_for_pack'),'Reviewed pack needs at least one included reviewed unit.');
    }
    const latest=new Map(session.text_reviews.records.map(r=>[store.key(r),r.revisions.at(-1)])),decisions=new Map(session.unit_decisions.records.map(r=>[r.unit_key,r])),targets=new Map(bundle.targets.map(t=>[store.key(t),t])),rows=new Map(report.map(r=>[r.unit_key,r]));
    const entries=[],excluded=[];
    for(const unit of bundle.units){
      const row=rows.get(unit.key),decision=decisions.get(unit.key);
      if(row.state==='excluded'){excluded.push({unit_key:unit.key,reason:decision.reason});continue;}
      const texts=[];
      for(const key of unit.targets){const revision=latest.get(key),target=targets.get(key);if(revision?.state==='verified_text')texts.push({target_key:key,text:revision.text,raw_text:target.text,bbox:target.bbox,context:target.context,reviewer:revision.reviewer,revision:revision.revision,eligible_for_answer_index:false});}
      const chosen=new Set(decision?.selected_visuals||[]);
      entries.push({unit_key:unit.key,source_id:unit.source.id,document_id:unit.document_id,source_unit_number:unit.unit_number,source_kind:unit.kind,source_preview:unit.preview,source_visibility:unit.source_visibility,hidden_source_included:decision?.include_hidden_source||false,checkpoint_sha256:unit.checkpoint_sha256,readiness:row.state,text_spans:texts,figures:unit.visuals.filter(v=>chosen.has(v.id)),raw_table_candidates:unit.tables,source_authority:'unverified',eligible_for_answer_index:false});
    }
    require(cryptoAPI?.subtle,'Local hashing is unavailable in this browser. Export the review session and build the pack with the CLI.');
    const identity={title:title.trim(),version,mode,bundle_sha256:bundle.bundle_sha256,session};
    const bytes=await cryptoAPI.subtle.digest('SHA-256',new TextEncoder().encode(policy.canonical(identity)));
    const id=Array.from(new Uint8Array(bytes)).map(b=>b.toString(16).padStart(2,'0')).join('');
    const pack={schema_version:bundle.schema_version,kind:'ncert_source_pack',title:title.trim(),version,mode,content_id:`sha256:${id}`,source_material:material,review_session:session,readiness:report,entries,excluded_units:excluded,eligible_for_answer_index:false,answer_policy:'not_approved_for_answers'};
    require(new TextEncoder().encode(JSON.stringify(pack)).length<=8*1024*1024,'Portable pack exceeds 8 MiB; select fewer units.');
    return pack;
  }
  return Object.freeze({build});
});
