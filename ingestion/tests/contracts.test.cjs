'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fixture=require('../../contracts/review-conformance.json'),policy=require('../ui/unit-policy.js');
for(const c of fixture.cases)test(`shared policy: ${c.name}`,()=>{
  const data=structuredClone(fixture);
  for(const patch of c.patches){let parent=data[patch.root];for(const part of patch.path.slice(0,-1))parent=parent[part];parent[patch.path.at(-1)]=structuredClone(patch.value);}
  if(c.expected==='rejected')assert.throws(()=>policy.readiness(data.bundle,data.session));
  else assert.equal(policy.readiness(data.bundle,data.session)[0].state,c.expected);
});
