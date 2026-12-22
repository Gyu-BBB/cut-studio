const assert=require('node:assert/strict');
const {plan}=require('../static/range-edit.js');
const clip=(id,start,duration,sourceIn=5,extra={})=>({id,start:start/24,duration:duration/24,sourceIn:sourceIn/24,trackId:'v1',kind:'video',...extra});
const x=clip('host',14,40,10), later=clip('later',62,5,2), elsewhere=clip('other',31,55,0,{trackId:'v2'}), clips=[x,later,elsewhere];
Object.freeze(x);Object.freeze(later);Object.freeze(elsewhere);Object.freeze(clips);
function edit(mode, options={}){
  let id=0;
  return plan({clips,targetId:'v1',mode,start:30,length:10,fps:24,maxFrame:145,newId:()=>String(++id),...options});
}
const frames=arr=>arr.map(({id,start,duration,sourceIn})=>[id,...[start,duration,sourceIn].map(n=>Math.round(n*24))]);
const inserted=edit('insert');
assert.deepEqual(frames(inserted.clips),[['host',14,16,10],['1',40,24,26],['later',72,5,2],['other',31,55,0]]);
assert.equal(inserted.clips.at(-1),elsewhere);
assert.deepEqual(frames(edit('overwrite').clips),[['host',14,16,10],['1',40,14,36],['later',62,5,2],['other',31,55,0]]);
assert.deepEqual(frames(edit('insert',{start:54,length:1}).clips),[['host',14,40,10],['later',63,5,2],['other',31,55,0]]);
assert.deepEqual(frames(edit('overwrite',{start:14,length:40}).clips),[['later',62,5,2],['other',31,55,0]]);
assert.deepEqual(frames(edit('overwrite',{start:10,length:20}).clips),[['host',30,24,26],['later',62,5,2],['other',31,55,0]]);
assert.deepEqual(frames(edit('overwrite',{clips:[clip('still',14,40,0,{kind:'image'})]}).clips),[['still',14,16,0],['1',40,14,0]]);
assert.equal(edit('insert',{maxFrame:73}).error,'outside');
assert.equal(edit('insert',{start:1.1}).error,'outside');
for(const extra of [{motionKeys:[{t:0,x:.5}]},{transformKeys:{scale:[{t:0,v:1}]}},{maskKeys:[{t:0,x:.5}]},{fadeOut:.1},{audioFadeIn:.1},{endX:.7},{audioFX:{compressor:{enabled:true}}},{audioFX:{dehum:{enabled:true}}},{audioFX:{deesser:{enabled:true}}},{audioFX:{noiseReduction:{enabled:true}}}]){
  assert.equal(edit('insert',{clips:[{...x,...extra}]}).error,'effects');
}
const pair=(key,kind='video')=>[clip('a',10,30,1,{kind}),clip('b',35,20,2,{kind,[key]:{fromId:'a',duration:5/24}})];
for(const [key,kind] of [['transition','video'],['audioCrossfade','audio']]){
  assert.equal(edit('insert',{clips:pair(key,kind),start:35}).error,'transition');
  assert.equal(edit('overwrite',{clips:pair(key,kind),start:53,length:3}).error,'transition');
  assert.deepEqual(frames(edit('insert',{clips:pair(key,kind),start:10}).clips),[['a',20,30,1],['b',45,20,2]]);
  assert.deepEqual(edit('overwrite',{clips:pair(key,kind),start:10,length:45}).clips,[]);
}
const dissolve=[clip('a',10,30,0),clip('b',35,20,2,{fadeIn:5/24})];
assert.equal(edit('insert',{clips:dissolve,start:35}).error,'transition');
assert.equal(edit('insert',{clips:[...Array.from({length:178},(_,i)=>clip('q'+i,60,1,0,{trackId:'v2'})),x,later]}).error,'limit');
assert.deepEqual(frames(clips),[['host',14,40,10],['later',62,5,2],['other',31,55,0]]);
console.log('PASS CUT-18 integer planner: fragments/source-ins, later material, untouched tracks, 1-frame half-open edits, world bounds, animation/fades/transitions/crossfade guards, cap and original immutability.');
