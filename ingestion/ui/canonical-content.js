(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory(require('../../contracts/canonical-v1.schema.json'),require('node:crypto').webcrypto);
  else root.CanonicalContent=factory(root.CanonicalContentContract,root.crypto);
})(globalThis,function(contract,cryptoAPI){
  'use strict';
  const require=(ok,message)=>{if(!ok)throw new Error(message);};
  const fields=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
  const canonical=v=>JSON.stringify(v,(_,x)=>x&&typeof x==='object'&&!Array.isArray(x)?Object.fromEntries(Object.keys(x).sort().map(k=>[k,x[k]])):x);
  const text=(v,n,empty=true)=>typeof v==='string'&&Array.from(v).length<=n&&(empty||Boolean(v.trim()));
  const codepointOrder=(a,b)=>{const x=Array.from(a,c=>c.codePointAt(0)),y=Array.from(b,c=>c.codePointAt(0));for(let i=0;i<Math.min(x.length,y.length);i++)if(x[i]!==y[i])return x[i]-y[i];return x.length-y.length;};
  function typed(v){
    if(v===null)return ['null'];if(typeof v==='boolean')return ['boolean',v];
    if(typeof v==='number'){
      require(Number.isFinite(v)&&(!Number.isInteger(v)||Number.isSafeInteger(v)),'Invalid fingerprint number.');
      const buffer=new ArrayBuffer(8);new DataView(buffer).setFloat64(0,v===0?0:v,false);
      return ['number',Array.from(new Uint8Array(buffer),b=>b.toString(16).padStart(2,'0')).join('')];
    }
    if(typeof v==='string')return ['string',v];if(Array.isArray(v))return ['array',v.map(typed)];
    require(v&&typeof v==='object','Invalid fingerprint value.');return ['object',Object.keys(v).sort(codepointOrder).map(k=>[k,typed(v[k])])];
  }
  async function sha(v){const data=new TextEncoder().encode(JSON.stringify(typed(v)));return Array.from(new Uint8Array(await cryptoAPI.subtle.digest('SHA-256',data)),b=>b.toString(16).padStart(2,'0')).join('');}
  const identity=(u,anchor)=>sha([u.source_id,u.document_id,u.unit_number,anchor]);
  const revision=(u,b)=>sha({source_binding:u.source_binding,block:Object.fromEntries(Object.entries(b).filter(([k])=>!['id','revision_id','unit_key'].includes(k)))});
  const blockFields=contract.$defs.block.required,cellFields=contract.$defs.cell.required;
  function bbox(v){require(v===null||Array.isArray(v)&&v.length===4&&v.every(Number.isFinite)&&0<=v[0]&&v[0]<v[2]&&v[2]<=1&&0<=v[1]&&v[1]<v[3]&&v[3]<=1,'Invalid source bounds.');}
  function ranges(values){
    require(Array.isArray(values)&&values.length<=64,'Invalid source ranges.');
    for(const r of values)require(fields(r,['target_key','start','end','text_sha256'])&&text(r.target_key,1000,false)&&Number.isInteger(r.start)&&Number.isInteger(r.end)&&0<=r.start&&r.start<r.end&&typeof r.text_sha256==='string'&&/^[0-9a-f]{64}$/.test(r.text_sha256),'Invalid source offsets.');
  }
  function table(t){
    require(fields(t,['rows','columns','header_rows','header_columns','cells'])&&Number.isInteger(t.rows)&&t.rows>=0&&t.rows<=64&&Number.isInteger(t.columns)&&t.columns>=0&&t.columns<=32,'Invalid table dimensions/fields.');
    for(const [key,limit] of [['header_rows',t.rows],['header_columns',t.columns]]){
      const v=t[key];require(v===null||Array.isArray(v)&&v.length<=4&&v.every(x=>Number.isInteger(x)&&x>=0&&x<limit)&&v.every((x,i)=>i===0||v[i-1]<x),'Invalid table headers.');
    }
    require(Array.isArray(t.cells)&&t.cells.length===t.rows*t.columns,'Table coverage is incomplete.');const slots=new Map(),occupied=new Map();
    for(const c of t.cells){
      const key=`${c.row}:${c.column}`;
      require(fields(c,cellFields)&&Number.isInteger(c.row)&&Number.isInteger(c.column)&&0<=c.row&&c.row<t.rows&&0<=c.column&&c.column<t.columns&&!slots.has(key),'Invalid/duplicate table slot.');slots.set(key,c);
      require(contract.$defs.cellStates.enum.includes(c.state)&&(c.text===null||text(c.text,2000)),'Invalid cell state/text.');bbox(c.bbox);ranges(c.source_ranges);
      if(c.state==='value')require(text(c.text,2000,false),'Value cell requires text.');if(c.state==='empty')require(c.text==='','Empty cell requires empty text.');
      if(['covered','missing'].includes(c.state))require(c.text===null&&!c.source_ranges.length,'Missing/covered cell invented text.');
      if(c.state==='covered')require(Array.isArray(c.covered_by)&&c.covered_by.length===2&&c.covered_by.every(Number.isInteger)&&c.row_span===null&&c.column_span===null,'Invalid merge owner.');
      else {
        require(c.covered_by===null,'Only covered slots have a merge owner.');
        for(const [name,limit,pos] of [['row_span',t.rows,c.row],['column_span',t.columns,c.column]])require(c[name]===null&&c.state==='unresolved'||Number.isInteger(c[name])&&c[name]>=1&&c[name]<=limit-pos,'Invalid merge span.');
      }
    }
    for(const c of t.cells){if(['covered','unresolved'].includes(c.state))continue;
      for(let r=c.row;r<c.row+c.row_span;r++)for(let col=c.column;col<c.column+c.column_span;col++){
        const key=`${r}:${col}`;require(!occupied.has(key),'Overlapping merge owners.');occupied.set(key,[c.row,c.column]);
        if(r!==c.row||col!==c.column){const slot=slots.get(key);require(slot.state==='covered'&&canonical(slot.covered_by)===canonical([c.row,c.column]),'Missing reciprocal merge coverage.');}
      }
    }
    for(const c of t.cells)if(c.state==='covered')require(canonical(occupied.get(`${c.row}:${c.column}`))===canonical(c.covered_by),'Orphan covered cell.');
  }
  async function validate(content){
    require(fields(content,['schema_version','kind','units','blocks','eligible_for_answer_index'])&&content.schema_version===1&&content.kind==='canonical_source_content'&&content.eligible_for_answer_index===false,'Unsupported canonical envelope.');
    require(Array.isArray(content.units)&&content.units.length<=250&&Array.isArray(content.blocks)&&content.blocks.length<=500&&new TextEncoder().encode(canonical(content)).length<=2*1024*1024,'Canonical content exceeds budget.');
    function noApproval(v){if(v&&typeof v==='object'){if(!Array.isArray(v)&&Object.hasOwn(v,'eligible_for_answer_index'))require(v.eligible_for_answer_index===false,'Source metadata cannot grant answer eligibility.');for(const child of Object.values(v))noApproval(child);}}noApproval(content);
    const units=new Map(),blocks=new Map(),orders=new Set();
    for(const u of content.units){
      require(fields(u,contract.$defs.unit.required)&&text(u.unit_key,100,false)&&!units.has(u.unit_key)&&text(u.source_id,200,false)&&typeof u.document_id==='string'&&/^sha256:[0-9a-f]{64}$/.test(u.document_id)&&Number.isInteger(u.unit_number)&&u.unit_number>0,'Invalid source identity.');
      require(fields(u.source_binding,['checkpoint_sha256','preview_sha256','texts_sha256','source_visibility']),'Invalid source binding.');
      require(['checkpoint_sha256','preview_sha256','texts_sha256'].every(k=>u.source_binding[k]===null||typeof u.source_binding[k]==='string'&&/^[0-9a-f]{64}$/.test(u.source_binding[k]))&&['visible','hidden','unknown','not_applicable'].includes(u.source_binding.source_visibility),'Invalid source binding values.');
      require(Array.isArray(u.size)&&u.size.length===2&&u.size.every(v=>v===null||Number.isFinite(v)&&v>0)&&(u.source_geometry===null||typeof u.source_geometry==='object'&&!Array.isArray(u.source_geometry)),'Invalid source dimensions.');units.set(u.unit_key,u);
    }
    for(const b of content.blocks){
      require(fields(b,blockFields)&&units.has(b.unit_key)&&contract.$defs.blockKinds.enum.includes(b.kind)&&text(b.anchor,100,false)&&/^[A-Za-z0-9:._-]+$/.test(b.anchor),'Invalid block fields/source.');
      const u=units.get(b.unit_key);require(b.id===await identity(u,b.anchor)&&!blocks.has(b.id)&&b.revision_id===await revision(u,b),'Invalid/stale block fingerprint.');
      const order=`${b.unit_key}:${b.order}`;require(Number.isInteger(b.order)&&0<=b.order&&b.order<=10000&&!orders.has(order),'Invalid reading order.');orders.add(order);blocks.set(b.id,b);
      require(b.eligible_for_answer_index===false&&text(b.method,250,false)&&(b.text===null||text(b.text,20000)),'Invalid text/method/authority.');bbox(b.bbox);ranges(b.source_ranges);
      if(b.origin!==null)require(fields(b.origin,['adapter','record'])&&b.origin.adapter==='structures-v1'&&b.origin.record&&typeof b.origin.record==='object'&&!Array.isArray(b.origin.record),'Invalid legacy structure origin.');
      require(Array.isArray(b.unresolved)&&b.unresolved.length<=32&&b.unresolved.every(v=>text(v,120,false)),'Invalid unresolved structures.');
      require((b.table!==null)===(b.kind==='table'),'Invalid table ownership.');if(b.table!==null)table(b.table);
      if(b.table!==null){require(b.text===null,'Table text belongs in cells/caption blocks.');for(const cell of b.table.cells)if(b.bbox!==null&&cell.bbox!==null)require(b.bbox[0]<=cell.bbox[0]&&b.bbox[1]<=cell.bbox[1]&&b.bbox[2]>=cell.bbox[2]&&b.bbox[3]>=cell.bbox[3],'Cell lies outside its table.');}
      require(b.asset===null||typeof b.asset==='object'&&!Array.isArray(b.asset),'Invalid source asset.');require(Array.isArray(b.links)&&b.links.length<=16,'Too many relationships.');
    }
    for(const b of blocks.values()){
      const seen=new Set();for(const link of b.links){
        require(fields(link,['relation','block_id']),'Invalid relationship fields.');const target=blocks.get(link.block_id),key=canonical(link);
        require(contract.$defs.relations.enum.includes(link.relation)&&target&&!seen.has(key)&&b.id!==target.id,'Unknown/self/duplicate relationship.');seen.add(key);
        const u=units.get(b.unit_key),v=units.get(target.unit_key);require(u.source_id===v.source_id&&u.document_id===v.document_id,'Cross-edition relationship.');
        for(const [rel,kind] of [['caption','caption'],['figure','figure'],['section','heading']])if(link.relation===rel)require(target.kind===kind,'Incorrect relationship kind.');
        if(link.relation==='figure_number')require(b.kind==='figure'&&target.kind==='caption'&&text(target.text,20000,false),'Figure-number relationship requires an explicit source label.');
        if(link.relation==='worked_example')require(target.kind==='worked_example','Example relationship requires an example block.');
        if(link.relation==='continues')require(target.kind===b.kind&&(v.unit_number>u.unit_number||v.unit_number===u.unit_number&&target.order>b.order),'Continuation must follow source order with the same kind.');
      }
    }
    for(const relation of ['continues','section']){const active=new Set(),visited=new Set();function walk(id){require(!active.has(id),'Cyclic source relationship.');if(visited.has(id))return;active.add(id);for(const link of blocks.get(id).links)if(link.relation===relation)walk(link.block_id);active.delete(id);visited.add(id);}for(const id of blocks.keys())walk(id);}
    return true;
  }
  async function seal(content){const result=JSON.parse(JSON.stringify(content)),units=new Map(result.units.map(u=>[u.unit_key,u]));for(const b of result.blocks){const u=units.get(b.unit_key);b.id=await identity(u,b.anchor);b.revision_id=await revision(u,b);}await validate(result);return result;}
  async function reviews(content,decisions){
    await validate(content);require(fields(decisions,['schema_version','kind','records'])&&decisions.schema_version===1&&decisions.kind==='canonical_structure_reviews'&&Array.isArray(decisions.records),'Invalid canonical reviews.');
    const blocks=new Map(content.blocks.map(b=>[b.id,b])),records=new Map(),checks=contract.$defs.reviewChecks.required;
    for(const r of decisions.records){
      require(fields(r,contract.$defs.reviewRecord.required),'Invalid review fields.');const b=blocks.get(r.block_id);
      require(b&&!records.has(r.block_id)&&r.block_revision===b.revision_id,'Unknown/duplicate/stale structure review.');
      require(canonical(r.linked_revisions)===canonical(b.links.map(l=>({...l,revision_id:blocks.get(l.block_id).revision_id}))),'Related content changed since structure review.');
      require(['included','excluded'].includes(r.state)&&r.eligible_for_answer_index===false&&text(r.reviewer,80,false)&&text(r.reason,2000,false),'Explicit reviewer/reason required.');
      require(fields(r.checks,checks)&&Object.values(r.checks).every(v=>typeof v==='boolean'),'Invalid review checks.');
      require(typeof r.updated_at==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(r.updated_at)&&Number.isFinite(Date.parse(r.updated_at))&&new Date(r.updated_at).toISOString()===r.updated_at,'Invalid review time.');
      if(r.state==='excluded')require(!Object.values(r.checks).some(Boolean),'Exclusion cannot verify content.');
      else {
        require(Object.values(r.checks).every(Boolean),'All verification checks required.');
        const unresolved=b.unresolved.filter(v=>!(v==='transcription_unresolved'&&b.kind==='equation'&&b.asset&&b.text===null));require(!unresolved.length,'Unresolved structure cannot be included.');
        if(b.kind==='figure'||b.kind==='equation'&&!b.text)require(b.asset!==null,'Original source crop required.');
        if(b.kind==='table')require(b.table.rows>0&&b.table.columns>0&&b.table.header_rows!==null&&b.table.header_columns!==null&&b.table.cells.every(c=>c.state!=='unresolved'),'Table still needs review.');
        else if(b.kind!=='figure')require(text(b.text,20000,false)||b.kind==='equation'&&b.text===null&&b.asset!==null,'Include nonempty text, exclude blank text, or retain an original unresolved equation crop.');
      }
      records.set(r.block_id,r);
    }
    const included=new Set([...records].filter(([,r])=>r.state==='included').map(([id])=>id));
    for(const id of included)require(blocks.get(id).links.every(l=>records.get(l.block_id)?.state!=='excluded'),'Included link refers to excluded content.');
    return true;
  }
  return Object.freeze({validate,seal,reviews,sha,identity,revision});
});
