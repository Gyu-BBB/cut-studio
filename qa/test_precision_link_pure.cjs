// CUT-15 with linked video and audio: both halves are trimmed together or nothing changes.
'use strict';
const assert=require('node:assert/strict');
const {plan}=require('../static/precision-edit.js');
const fps=30,at=frame=>frame/fps;
const pair=(name,start,length,source)=>{
  const shared={assetId:'media',start:at(start),duration:at(length),sourceIn:at(source)};
  return [{...shared,id:name+'-v',kind:'video',trackId:'v1',avPeerId:name+'-a',audioDetached:true},
    {...shared,id:name+'-a',kind:'audio',trackId:'a1',avPeerId:name+'-v',audioFromVideo:true,avOriginId:name+'-v'}];
};
const base={fps,maxFrame:900,clipId:'mid-v',tracks:[{id:'v1',type:'visual'},{id:'a1',type:'audio'}],assets:[{id:'media',duration:8}],
  clips:[...pair('left',0,30,30),...pair('mid',30,30,60),...pair('right',60,30,90)]};
const run=(mode,delta,patch={})=>plan({...base,mode,delta,...patch});
const spans=(result,suffix)=>result.changes.filter(c=>c.id.endsWith(suffix)).map(c=>[c.after.start,c.after.length,c.after.source]);

const expected={'roll-in':[[0,25,30],[25,35,55]],'roll-out':[[30,25,60],[55,35,85]],slip:[[30,30,55]],slide:[[0,25,30],[25,30,60],[55,35,85]]};
for(const [mode,rows] of Object.entries(expected))for(const clipId of ['mid-v','mid-a']){
  const before=JSON.stringify(base),result=run(mode,-5,{clipId});
  assert.deepEqual(spans(result,'-v'),rows,mode);
  assert.deepEqual(spans(result,'-a'),rows,mode+' keeps the linked half in step');
  assert.ok(result.changes.filter(c=>c.linked).every(c=>c.id.endsWith(clipId==='mid-v'?'-a':'-v')));
  assert.equal(JSON.stringify(base),before);
}

// A linked clip next to an unlinked one: the linked half may shrink but not run into a clip.
{
  const alone={id:'still',kind:'image',assetId:null,trackId:'v1',start:at(60),duration:at(30)};
  const clips=[...pair('left',0,30,30),...pair('mid',30,30,60),alone];
  assert.deepEqual(run('roll-out',-5,{clips}).changes.map(c=>[c.id,c.after.start,c.after.length]),[['mid-v',30,25],['mid-a',30,25],['still',55,35]]);
  const music={id:'music',kind:'audio',assetId:'media',trackId:'a1',start:at(62),duration:at(20),sourceIn:0};
  assert.equal(run('roll-out',5,{clips:[...clips,music]}).error,'linkOverlap');
  assert.equal(run('roll-out',2,{clips:[...clips,music]}).error,undefined);
}

const edit=(id,patch)=>base.clips.map(c=>c.id===id?{...c,...patch}:c);
assert.equal(run('slip',3,{tracks:[base.tracks[0],{...base.tracks[1],locked:true}]}).error,'linkLocked');
assert.equal(run('slip',3,{clips:edit('mid-a',{start:at(31)})}).error,'link','the halves no longer match');
assert.equal(run('slip',3,{clips:edit('mid-a',{avPeerId:'left-v'})}).error,'link','the link is not mutual');
assert.equal(run('slip',3,{clips:edit('mid-a',{fadeIn:.2})}).error,'effects');
assert.equal(run('slip',3,{clips:edit('right-a',{audioCrossfade:{fromId:'mid-a'}})}).error,'transition');
assert.equal(run('slip',3,{grouped:['mid-a']}).error,'group');
assert.equal(run('slide',3,{grouped:['left-v']}).error,'group');
assert.equal(run('slip',3,{grouped:['left-v']}).error,undefined,'a group elsewhere does not matter');
assert.equal(run('slip',-61).error,'source');
console.log('PASS linked roll, slip and slide');
