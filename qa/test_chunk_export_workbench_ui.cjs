'use strict';
const assert=require('node:assert/strict'),{test}=require('node:test');
const state=require('../static/chunk-export-workbench.js');
const jobId='a'.repeat(32),binding='b'.repeat(64),revision='c'.repeat(64);
const job=(completedSegments,state,downloadReady)=>({jobId,binding,completedSegments,segmentCount:3,state,downloadReady});
test('exact preflight dimensions/cadence/profile metadata and no pixel identity claim',()=>{
 const plan={projectId:'synthetic',revision,binding,eligible:true,frames:90,segmentCount:3,profile:'experimental-chunked-hevc-v1',pixelIdentical:false};
 assert.equal(state.planOk(plan,'synthetic'),true);
 for(const bad of [{...plan,frames:89},{...plan,revision:'short'},{...plan,pixelIdentical:true},{...plan,profile:'mp4'},{...plan,eligible:false}])
  assert.equal(state.planOk(bad,'synthetic'),false);
 assert.equal(state.planOk(plan,'other'),false);
 assert.equal(state.projectOk('../ordinary-project'),false);
});
test('only paused can step, verified complete segments can finalize, complete can download',()=>{
 const initial=job(0,'paused',false),two=job(2,'paused',false),ready=job(3,'ready',false),done=job(3,'complete',true);
 for(const j of [initial,two,ready,done])assert.equal(state.jobOk(j),true);
 for(const [j,action,yes] of [[initial,'step',true],[two,'finalize',false],[ready,'step',false],[ready,'finalize',true],
  [ready,'download',false],[done,'finalize',false],[done,'download',true],[done,'discard',true]])assert.equal(state.can(j,action),yes);
 for(const invalid of [job(3,'paused',false),job(2,'ready',false),job(3,'complete',false),job(1,'paused',true),job(1,'running',false)])
  assert.equal(state.jobOk(invalid),false);
 assert.equal(state.can({...done,binding:'unknown'},'download'),false);
});
