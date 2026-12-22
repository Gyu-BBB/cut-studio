'use strict';
const assert=require('node:assert/strict');
const {plan}=require('../static/clip-retime.js');
for(const [mode,divisor,rates] of [['two-step',3,[200,50]],['two-step-midpoint',4,[150,50]]]){
 for(const fps of [24,25,30,50,60]){
  const asset={duration:12,reverseSource:{fps,frames:12*fps}};
  for(let len=1;len<=120;len++){
   const c={kind:'video',start:7/fps,duration:len/fps,sourceIn:11/fps};
   const result=plan(c,asset,false,fps,0,mode);
   if(len<18||len%divisor){assert.ok(result.error);continue;}
   assert.ok(!result.error);
   const [a,b]=result.twoStep;
   assert.deepEqual([a.rate,b.rate],rates);
   assert.equal(a.startFrame,7);
   assert.equal(b.startFrame+b.length,7+len);
   assert.equal(a.startFrame+a.length,b.startFrame);
   assert.equal(a.sourceFrame+a.length*a.rate/100,b.sourceFrame);
   assert.equal(b.sourceFrame+b.length*b.rate/100,11+len);
   assert.deepEqual(result.source,[11,b.sourceFrame,11+len]);
  }
 }
}
const c={kind:'video',start:.1,duration:2,sourceIn:.2};
const a={duration:3,reverseSource:{fps:30,frames:90}};
const pivot=(clip,asset=a,locked=false,neighbors=[])=>plan(clip,asset,locked,30,.1,'two-step-midpoint',neighbors);
assert.equal(pivot(c,a,true).error,'locked');
assert.equal(pivot({...c,ratePercent:150}).error,'twoStepPlain');
assert.equal(pivot({...c,transition:{duration:.3}}).error,'twoStepPlain');
assert.equal(pivot({...c,maskKeys:[{}]}).error,'mask');
assert.equal(pivot({...c,avPeerId:'peer'}).error,'linked');
assert.equal(pivot({...c,sourceIn:34/30}).error,'twoStepMidpointRange');
assert.equal(pivot(c,a,false,[{start:.2,duration:.2}]).error,'twoStepPlain');
assert.ok(!pivot(c,a,false,[{start:2.1,duration:.2}]).error);
console.log('Two-step frame-exact planner: 1,200 fixture combinations, unsupported guards and adjacent edit preservation.');
