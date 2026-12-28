'use strict';
const assert=require('node:assert/strict'),{sourceTargets,plan}=require('../static/range-edit.js');
const tracks=[{id:'v1',name:'Active',type:'visual'},{id:'v2',name:'Target',type:'visual'},{id:'a',name:'Audio',type:'audio'},{id:'locked',name:'Locked',type:'visual',locked:true},{id:'caption',name:'Caption',type:'visual',role:'caption'},{id:'psd',name:'PSD',type:'visual',psdRaster:{}},{id:'matte',name:'Matte',type:'visual'},{id:'special',name:'Special',type:'visual'}];
const clips=[{id:'x',trackId:'v1',kind:'video',start:0,duration:1,sourceIn:0},{id:'y',trackId:'v2',kind:'video',start:1,duration:1,sourceIn:0},{id:'m',trackId:'special',kind:'video',start:0,duration:1,sourceIn:0,trackMatte:{track:'matte'}}];
const project={tracks,clips},prior=JSON.stringify(project);
assert.deepEqual(sourceTargets(project,'video'),[{id:'v1',name:'Active'},{id:'v2',name:'Target'}]);
assert.deepEqual(sourceTargets(project,'audio'),[{id:'a',name:'Audio'}]);
assert.deepEqual(sourceTargets(project,'image'),[]);
assert.deepEqual(sourceTargets({...project,tracks:[...tracks,tracks[0]]},'video'),[]);
assert.deepEqual(sourceTargets({...project,tracks:tracks.map(t=>t.id==='v2'?{...t,locked:true}:t)},'video'),[{id:'v1',name:'Active'}]);
for(const mode of ['insert','overwrite']){
 const result=plan({clips,targetId:'v2',mode,start:24,length:12,fps:24,maxFrame:240,newId:()=> 'slice'});
 assert.ok(!result.error);
 assert.equal(result.clips.find(c=>c.id==='x'),clips[0]);
 assert.equal(result.clips.find(c=>c.id==='m'),clips[2]);
 const y=result.clips.find(c=>c.id==='y');
 assert.equal(y.start,1.5);
 assert.equal(y.duration,mode==='insert'?1:.5);
 assert.equal(y.sourceIn,mode==='insert'?0:.5);
}
assert.equal(JSON.stringify(project),prior);
console.log('CUT_SOURCE_TARGET_PURE_PASS');
