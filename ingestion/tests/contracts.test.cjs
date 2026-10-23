'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fixture=require('../../contracts/review-conformance.json'),policy=require('../ui/unit-policy.js');
for(const c of fixture.cases)test(`shared policy: ${c.name}`,()=>{
  const data=structuredClone(fixture);
  for(const patch of c.patches){let parent=data[patch.root];for(const part of patch.path.slice(0,-1))parent=parent[part];parent[patch.path.at(-1)]=structuredClone(patch.value);}
  if(c.expected==='rejected')assert.throws(()=>policy.readiness(data.bundle,data.session));
  else assert.equal(policy.readiness(data.bundle,data.session)[0].state,c.expected);
});

const canonicalFixture=require('../../contracts/canonical-conformance.json'),contentAPI=require('../ui/canonical-content.js');
test('canonical typed fingerprints preserve float spellings and Unicode',async()=>{
  for(const vector of canonicalFixture.hash_vectors)assert.equal(await contentAPI.sha(vector.value),vector.sha256);
});
for(const c of canonicalFixture.cases)test(`shared canonical: ${c.name}`,async()=>{
  const data=structuredClone(canonicalFixture);
  for(const patch of c.patches){let parent=data[patch.root];for(const part of patch.path.slice(0,-1))parent=parent[part];parent[patch.path.at(-1)]=structuredClone(patch.value);}
  async function check(){
    if(c.seal){data.content=await contentAPI.seal(data.content);if(c.phase==='reviews'){const blocks=new Map(data.content.blocks.map(b=>[b.id,b]));for(const r of data.reviews.records){r.block_revision=blocks.get(r.block_id).revision_id;r.linked_revisions=blocks.get(r.block_id).links.map(l=>({...l,revision_id:blocks.get(l.block_id).revision_id}));}}}
    await contentAPI.validate(data.content);if(c.phase==='reviews')await contentAPI.reviews(data.content,data.reviews);
  }
  if(c.expected)await check();else await assert.rejects(check);
});
