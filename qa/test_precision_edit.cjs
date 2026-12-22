const assert=require('node:assert/strict');
const {plan}=require('../static/precision-edit.js');
const fps=30, frames=f=>f/fps;
const clip=(id,start,length,source=0,kind='video',extra={})=>({id,trackId:'v1',assetId:'a',start:frames(start),duration:frames(length),sourceIn:frames(source),kind,...extra});
const make=patch=>({fps,mode:'slide',clipId:'middle',delta:5,maxFrame:900,
  clips:[clip('left',0,30,30),clip('middle',30,30,60),clip('right',60,30,90)],
  tracks:[{id:'v1'}],assets:[{id:'a',duration:8}],...patch});
const triples=(v)=>v.changes.map(({after:{start,length,source}})=>[start,length,source]);
const base=make();
const stored=JSON.stringify(base);
assert.deepEqual(triples(plan({...base,mode:'roll-in',delta:-8})),[[0,22,30],[22,38,52]]);
assert.deepEqual(triples(plan({...base,mode:'roll-out',delta:9})),[[30,39,60],[69,21,99]]);
assert.deepEqual(triples(plan({...base,mode:'slip',delta:-3})),[[30,30,57]]);
assert.deepEqual(triples(plan(base)),[[0,35,30],[35,30,60],[65,25,95]]);
assert.deepEqual(triples(plan({...base,delta:-9})),[[0,21,30],[21,30,60],[51,39,81]]);
assert.equal(JSON.stringify(base),stored);
assert.equal(plan({...base,delta:.5}).error,'integer');
assert.equal(plan({...base,delta:0}).error,'zero');
assert.equal(plan({...base,delta:-30}).error,'sequence');
assert.equal(plan({...base,tracks:[{id:'v1',locked:true}]}).error,'locked');
const replace=(i,patch)=>base.clips.map((c,k)=>i===k?{...c,...patch}:c);
assert.equal(plan({...base,clips:replace(1,{start:frames(31)})}).error,'adjacent');
assert.equal(plan({...base,clips:[...base.clips,clip('overlap',35,8,0)] ,mode:'roll-in'}).error,'overlap');
assert.equal(plan({...base,clips:replace(1,{avPeerId:'a2'})}).error,'link');
assert.equal(plan({...base,clips:replace(2,{transition:{fromId:'middle'}}),mode:'slip'}).error,'transition');
assert.equal(plan({...base,clips:replace(2,{audioCrossfade:{fromId:'middle'}}),mode:'slip'}).error,'transition');
assert.equal(plan({...base,mode:'slip',clips:replace(1,{kind:'image'})}).error,'timed');
assert.equal(plan({...base,mode:'slip',clips:replace(1,{sourceIn:0}),delta:-1}).error,'source');
assert.equal(plan({...base,mode:'roll-out',delta:31}).error,'sequence');
assert.equal(plan({...base,mode:'roll-out',assets:[{id:'a',duration:3}],delta:1}).error,'source');
assert.equal(plan({...base,clips:replace(1,{transformKeys:{opacity:[{t:.1,v:1}]}})}).error,'effects');
assert.equal(plan({...base,mode:'roll-out',clips:replace(2,{fadeOut:frames(2)})}).error,'effects');
for(const fx of ['dehum','deesser','noiseReduction']){
 assert.equal(plan({...base,clips:replace(1,{audioFX:{[fx]:{enabled:true}}})}).error,'effects');
}
const fixed=make({clips:[clip('left',0,30,0,'image'),clip('middle',30,30,0,'text'),clip('right',60,30,0,'text')],assets:[]});
assert.deepEqual(triples(plan(fixed)),[[0,35,0],[35,30,0],[65,25,0]]);
for(const testFps of [24,25,30,50,60]){
 const newClips=base.clips.map(c=>({...c,start:c.start*30/testFps,duration:c.duration*30/testFps,sourceIn:c.sourceIn*30/testFps}));
 assert.deepEqual(triples(plan({...base,fps:testFps,clips:newClips})),[[0,35,30],[35,30,60],[65,25,95]]);
}
console.log('PASS planner: three distinct whole-frame operations and atomic rejection, at 24/25/30/50/60fps.');
