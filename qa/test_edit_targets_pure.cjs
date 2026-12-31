// Tracks that take part in edits, the source target, and paste.
'use strict';
const assert=require('node:assert/strict');
const {applyPlan}=require('../static/region-extract.js');
const {sourceTargets}=require('../static/range-edit.js');
const groups=require('../static/clip-groups.js');
const targets=require('../static/edit-targets.js');
const clone=value=>JSON.parse(JSON.stringify(value));
const counter=(prefix='new')=>{let n=0;return ()=>prefix+(++n);};
const text=ko=>ko;
const FPS=30;

const clip=(id,trackId,start,length,extra={})=>({id,trackId,kind:trackId[0]==='a'?'audio':'video',assetId:trackId[0]==='a'?'sound':'film',
  start:start/FPS,duration:length/FPS,sourceIn:0,x:.5,y:.5,endX:null,endY:null,...extra});
const project=(states={},clips)=>({version:1,id:'p',name:'P',width:1280,height:720,fps:FPS,
  assets:[{id:'film',type:'video',duration:600},{id:'sound',type:'audio',duration:600}],
  tracks:['a1','a2','v1','v2'].map(id=>({id,name:id,type:id[0]==='a'?'audio':'visual',muted:false,...states[id]})),
  clips:clips??['a1','a2','v1','v2'].flatMap(t=>[clip(t+'-first',t,0,40),clip(t+'-later',t,60,20)]),
  markers:[],exportRange:{in:10/FPS,out:30/FPS}});
const options=(extra={})=>({newId:counter(),moveMarkers:true,adjustMarkers:rows=>rows,...extra});
const result=(p,plan,added=[])=>{const next=applyPlan(clone(p),plan,{newId:counter('scrap')});next.clips.push(...added);return next;};
const lane=(p,trackId)=>p.clips.filter(c=>c.trackId===trackId).map(c=>[Math.round(c.start*FPS),Math.round(c.duration*FPS)]).sort((a,b)=>a[0]-b[0]);

// KDL-CUT-12: four tracks, each on, off or locked, with every video target.
const STATES=[{},{editOff:true},{locked:true}];
let combinations=0;
for(const a1 of STATES)for(const a2 of STATES)for(const v1 of STATES)for(const v2 of STATES)for(const target of [null,'v1','v2']){
  const states={a1,a2,v1,v2};
  const p=project(clone(states));
  if(target)targets.setTarget(p,target,true);
  const open=Object.keys(states).filter(id=>!states[id].editOff&&!states[id].locked),before=JSON.stringify(p);
  assert.deepEqual(targets.activeTracks(p).map(t=>t.id),open);

  const receiver=targets.receiver(p,'video',p.tracks.find(t=>t.id==='v1'&&!t.locked)??p.tracks.find(t=>t.id==='v2'&&!t.locked));
  const expected=target?(open.includes(target)?target:undefined):open.find(id=>id[0]==='v');
  assert.equal(receiver?.id,expected,'source target '+target);
  assert.equal(typeof targets.receiverProblem(p,'video',text),'string');
  const listed=sourceTargets(p,'video').map(t=>t.id);
  assert.deepEqual(listed,open.filter(id=>id[0]==='v'),'the source monitor offers the same tracks');

  for(const mode of ['lift','extract']){
    const plan=targets.planRange(p,mode,options());
    if(!open.length){assert.equal(plan.error,'target');continue;}
    const next=result(p,plan);
    for(const id of Object.keys(states))
      assert.deepEqual(lane(next,id),!open.includes(id)?[[0,40],[60,20]]:mode==='lift'?[[0,10],[30,10],[60,20]]:[[0,10],[10,10],[40,20]],mode+' '+id);
  }
  if(expected){
    const plan=targets.planInsert(p,[expected],20,12,options({extra:1}));
    const next=result(p,plan,[clip('fresh',expected,20,12)]);
    for(const id of Object.keys(states)){
      const moved=[[0,20],[32,20],[72,20]];
      assert.deepEqual(lane(next,id),!open.includes(id)?[[0,40],[60,20]]:id===expected?[[0,20],[20,12],[32,20],[72,20]]:moved,'insert '+id);
    }
    const board=targets.copyClips(project({},[clip('copied','v1',5,12)]),['copied']);
    const pasted=targets.planPaste(p,board,20,'overwrite',options({activeId:expected}));
    const over=result(p,pasted.plan,pasted.clips);
    for(const id of Object.keys(states))
      assert.deepEqual(lane(over,id),id===expected?[[0,20],[20,12],[32,8],[60,20]]:[[0,40],[60,20]],'overwrite '+id);
  }
  assert.equal(JSON.stringify(p),before,'planning leaves the project alone');
  combinations++;
}
assert.equal(combinations,243);

// One target per type, and an unlocked choice survives the round trip.
{
  const p=project();
  targets.setTarget(p,'v1',true);targets.setTarget(p,'a2',true);targets.setTarget(p,'v2',true);
  assert.deepEqual(p.tracks.filter(t=>t.insertTarget).map(t=>t.id),['a2','v2']);
  assert.equal(targets.receiver(p,'text',p.tracks[2]).id,'v1','titles stay on the active track');
  assert.equal(targets.receiver(p,'image',p.tracks[2]).id,'v2');
  targets.setTarget(p,'v2',false);targets.setEditing(p,'v1',false);
  assert.deepEqual(p.tracks.find(t=>t.id==='v2'),{id:'v2',name:'v2',type:'visual',muted:false});
  assert.equal(targets.receiver(p,'video',p.tracks[2]).id,'v2');
  targets.setEditing(p,'v1',true);
  assert.equal(Object.hasOwn(p.tracks[2],'editOff'),false);
  assert.ok(targets.usesTargets(p));
}
assert.equal(targets.receiverProblem({tracks:[]},'video',text),undefined);

// Paste: linked partners, transitions, crossing clips and track placement.
{
  const pair=[clip('v','v1',10,20,{avPeerId:'a',audioDetached:true}),clip('a','a1',10,20,{assetId:'film',avPeerId:'v',avOriginId:'v',audioFromVideo:true})];
  const p=project({},[...pair,clip('next','v1',25,20,{transition:{fromId:'v',duration:5/FPS}}),clip('matte','v2',0,60)]);
  p.clips[2].trackMatte={track:'v2',mode:'luma'};
  const board=targets.copyClips(p,['v','next']);
  assert.deepEqual(board.clips.map(c=>c.id),['v','a','next']);
  const {plan,clips}=targets.planPaste(p,board,100,'overwrite',options({activeId:'v1'}));
  assert.deepEqual(plan.edits,[]);
  const [video,audio,next]=clips;
  assert.deepEqual([video.avPeerId,audio.avPeerId,audio.avOriginId],[audio.id,video.id,video.id]);
  assert.equal(next.transition.fromId,video.id);assert.equal(next.trackMatte,undefined);
  assert.deepEqual(clips.map(c=>[c.trackId,Math.round(c.start*FPS)]),[['v1',100],['a1',100],['v1',115]]);
  const alone=targets.planPaste(p,targets.copyClips(p,['next']),100,'overwrite',options());
  assert.equal(alone.clips[0].transition,undefined);
  // Pasted over half of a linked pair: refused with the reason, nothing planned.
  assert.equal(targets.planPaste(p,targets.copyClips(p,['matte']),0,'overwrite',options({activeId:'v1'})).error,'linked');
  targets.setTarget(p,'v2',true);
  const moved=targets.planPaste(p,board,100,'overwrite',options());
  assert.deepEqual([...new Set(moved.clips.map(c=>c.trackId))],['v2','a1']);
  p.tracks[3].locked=true;
  assert.deepEqual(targets.planPaste(p,board,100,'overwrite',options()),{error:'target',kind:'video'});
}
{
  const p=project({v2:{editOff:true}},[clip('low','v1',0,10),clip('high','v2',0,10)]);
  const board=targets.copyClips(p,['low','high']);
  assert.equal(targets.planPaste(p,board,20,'overwrite',options()).error,'tracks');
  assert.equal(targets.planPaste({...p,fps:25},board,20,'overwrite',options()).error,'fps');
  assert.equal(targets.planPaste({...p,assets:[]},board,20,'overwrite',options()).error,'media');
  assert.equal(targets.planPaste(p,targets.copyClips(p,['low']),1800*FPS,'overwrite',options()).error,'outside');
  assert.equal(targets.copyClips(p,['missing']),null);
  const full=project({},Array.from({length:180},(_,i)=>clip('c'+i,'v1',i*2,1)));
  assert.equal(targets.planPaste(full,targets.copyClips(full,['c0']),1000,'overwrite',options()).error,'limit');
}

// Projects with clip groups stay valid when a track carries the switches.
{
  const p=project({v1:{editOff:true},a1:{insertTarget:true}});
  const grouped=groups.create(p,['v1-first','a1-first'],'g1');
  assert.ok(groups.valid({...p,version:2,clipGroups:grouped.groups}));
}
console.log('PASS edit targets');
