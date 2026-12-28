'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs'), path=require('node:path');
const {draftPlan,sequencePlan}=require('../static/mogrt-inspect.js');
const controls=[{type:6,kind:'text',value:'A'},{type:6,kind:'text',value:'한글'},{type:2,kind:'slider',value:12}];
const row=(index,durationField)=>({index,text:'Draft '+index,fontSize:72,color:'#ff9900',...durationField});
function fixture(fps){
  const at=7/fps;
  return {context:{id:'p',at,revision:3,fps},project:{id:'p',fps,height:720,tracks:[{id:'t',type:'visual'}],clips:[]},
    revision:3,at,maxTime:1800,font:'Native Test',controls,drafts:[row(1,{duration:2}),row(0,{durationFrames:1})],confirmed:true};
}
for(const fps of [24,25,30,50,60]){
  const args=fixture(fps),original=structuredClone(args);
  assert.deepEqual(draftPlan(args),{trackId:'t',rows:[
    {text:'Draft 0',fontSize:72,color:'#ff9900',fontFamily:'Native Test',start:7/fps,duration:1/fps},
    {text:'Draft 1',fontSize:72,color:'#ff9900',fontFamily:'Native Test',start:8/fps,duration:2}]});
  assert.deepEqual(args,original);
  const max={...args,drafts:[row(0,{durationFrames:30*fps})]};
  assert.equal(draftPlan(max).rows[0].duration,30);
  for(const value of [0,-1,.5,30*fps+1,'1',NaN,Infinity,null]){
    assert.equal(draftPlan({...args,drafts:[row(0,{durationFrames:value})]}),null);
  }
  for(const fields of [{duration:1,durationFrames:1},{duration:.5},{duration:0},{duration:31},{'durationFrames,text':1}]){
    assert.equal(draftPlan({...args,drafts:[row(0,fields)]}),null);
  }
  assert.equal(draftPlan({...args,confirmed:false}),null);
  assert.equal(draftPlan({...args,revision:4}),null);
  assert.equal(draftPlan({...args,at:8/fps}),null);
  assert.equal(draftPlan({...args,drafts:[row(2,{durationFrames:1})]}),null);
  const tail={...args,at:1799+(fps-1)/fps,context:{...args.context,at:1799+(fps-1)/fps},drafts:[row(0,{durationFrames:1})]};
  assert.equal(draftPlan(tail).rows[0].duration,1/fps);
  assert.equal(draftPlan({...tail,drafts:[row(0,{durationFrames:2})]}),null);
  assert.equal(sequencePlan({...args,indices:[0,1]}).rows[0].duration,3);
}
const source=fs.readFileSync(path.resolve(__dirname,'../static/mogrt-inspect.js'),'utf8');
assert.ok(source.includes("durationUnit.value='seconds'"));
assert.ok(source.includes("durationUnit.addEventListener('change'"));
assert.ok(source.includes("duration.value=''; // Require a new explicit value"));
assert.ok(source.includes('durationFrames:Number(row.duration.value)'));
assert.ok(source.includes("if(draftConsent)draftConsent.checked=false"));
assert.ok(source.includes('초 (1~30)'));
assert.ok(source.includes('Seconds (1–30)'));
assert.ok(source.includes('프레임 (1~'));
assert.ok(source.includes('Frames (1–'));
console.log('CUT_MOGRT_FRAME_DURATION_PURE_PASS');
