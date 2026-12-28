'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {plan}=require('../static/region-extract.js');
const ids={v:'new-v',a:'new-a'};
function fixture(fps){
 const c=(id,track,start,duration,sourceIn,kind)=>({id,trackId:track,kind,assetId:kind,start:start/fps,duration:duration/fps,sourceIn:sourceIn/fps});
 return {version:1,id:'test',fps,width:720,height:720, tracks:[{id:'v',type:'visual',name:'V'},{id:'a',type:'audio',name:'A'},{id:'other',type:'visual',name:'Other',locked:true,syncRipple:true}],assets:[{id:'video',type:'video',duration:10},{id:'audio',type:'audio',duration:10}],clips:[c('l','v',0,12,4,'video'),c('r','v',12,24,16,'video'),c('al','a',0,12,2,'audio'),c('ar','a',15,10,20,'audio'),c('other','other',0,40,0,'video')],exportRange:{in:12/fps,out:24/fps},markers:[{id:'m',name:'marker',time:12/fps}],projectNotes:[{id:'n',frame:12,text:'keep'}]};
}
const shape=(p,fps)=>p.clips.map(c=>[c.id,Math.round(c.start*fps),Math.round(c.duration*fps),Math.round(c.sourceIn*fps)]);
for(const fps of [24,25,30,50,60]){
 const p=fixture(fps),base=JSON.stringify(p),r=plan(p,['v','a'],ids,'insert-gap');
 assert.equal(r.error,undefined);assert.equal(r.length,12);
 assert.deepEqual(shape(r,fps),[['l',0,12,4],['r',24,24,16],['al',0,12,2],['ar',27,10,20],['other',0,40,0]]);
 assert.equal(r.clips[0],p.clips[0]);assert.equal(r.clips[4],p.clips[4]);
 assert.deepEqual(r.changes.map(x=>x.id),['r','ar']);assert.equal(JSON.stringify(p),base);
 const inserted={...p,clips:r.clips};const restored=plan(inserted,['v','a'],ids,'remove-gap');
 assert.deepEqual(shape(restored,fps),shape(p,fps));assert.equal(restored.clips[4],p.clips[4]);
 assert.deepEqual(plan(p,['v','a'],ids,'remove-gap'),{error:'occupied'});
 const one=plan(p,['v'],{v:'new-v'},'insert-gap');assert.equal(one.clips[3],p.clips[3]);assert.equal(one.clips[4],p.clips[4]);
 const crossing={...p,exportRange:{in:11/fps,out:23/fps}};assert.deepEqual(plan(crossing,['v','a'],ids,'insert-gap'),{error:'occupied'});
 const late=fixture(fps);late.clips[1].start=(1800*fps-24)/fps;assert.deepEqual(plan(late,['v','a'],ids,'insert-gap'),{error:'range'});
 const overlapping=fixture(fps);overlapping.clips[1].start=11/fps;assert.deepEqual(plan(overlapping,['v','a'],ids,'insert-gap'),{error:'overlap'});
 const ordinary=plan(p,['v','a'],ids);assert.equal(ordinary.error,undefined);assert.equal(ordinary.mode,undefined);
}
const p=fixture(30),base=JSON.stringify(p);
assert.deepEqual(plan(p,['other'],{other:'new-o'},'insert-gap'),{error:'locked'});
assert.deepEqual(plan(p,['v'],{v:'new-v'},'unknown'),{error:'mode'});
assert.deepEqual(plan({...p,clipGroups:[]},['v'],{v:'new-v'},'insert-gap'),{error:'special'});
const linked={...p,clips:p.clips.map((c,i)=>i===4?{...c,avPeerId:'r'}:c)};assert.deepEqual(plan(linked,['v'],{v:'new-v'},'insert-gap'),{error:'special'});
const fractional={...p,exportRange:{in:12.5/30,out:24/30}};assert.deepEqual(plan(fractional,['v'],{v:'new-v'},'remove-gap'),{error:'range'});
assert.equal(JSON.stringify(p),base);
const read=n=>fs.readFileSync(path.join(__dirname,'..',n),'utf8');
const moduleText=read('static/region-extract.js'),editor=read('static/editor.js'),html=read('static/index.html');
assert.ok(moduleText.includes("operation.addEventListener('change',()=>clear())"));
assert.ok(moduleText.includes('operation.value!==s.mode'));
assert.ok(moduleText.includes('JSON.stringify(s.p)!==s.base')&&moduleText.includes('JSON.stringify(result)!==JSON.stringify(s.plan)'));
assert.ok(moduleText.includes('plan(s.p,s.trackIds,s.newIds,s.mode)'));
assert.ok(html.includes('id="region-extract"'));
assert.ok(editor.includes('window.CutStudioRegionExtract.mount')&&editor.includes('project.clips=result.clips'));
console.log('CUT_TIMELINE_GAP_PURE_PASS');
