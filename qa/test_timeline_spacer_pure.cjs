// Spacer: insert frames, remove one gap or all gaps, and the drag limits.
'use strict';
const assert=require('node:assert/strict');
const engine=require('../static/region-extract.js');
const spacer=require('../static/timeline-spacer.js');
const clone=value=>JSON.parse(JSON.stringify(value));
const counter=(prefix='new')=>{let n=0;return ()=>prefix+(++n);};
const FPS=30,ALL=['a1','v1','v2'];

const clip=(id,trackId,start,length,extra={})=>({id,trackId,kind:trackId[0]==='a'?'audio':'video',assetId:'media',start:start/FPS,duration:length/FPS,sourceIn:0,x:.5,y:.5,endX:null,endY:null,...extra});
const marker=(id,at,extra={})=>({id,name:id,time:at/FPS,...extra});
const project=(clips,extra={})=>({version:1,id:'p',fps:FPS,assets:[],tracks:ALL.map(id=>({id,name:id,type:id[0]==='a'?'audio':'visual'})),clips,markers:[],...extra});
const apply=(p,plan)=>{assert.equal(plan.error,undefined,JSON.stringify(plan));return engine.applyPlan(clone(p),plan,{newId:counter('scrap')});};
const shape=p=>p.clips.map(c=>[c.trackId,Math.round(c.start*FPS),Math.round(c.duration*FPS)].join(' '));
const times=p=>p.markers.map(m=>Math.round(m.time*FPS));
const options=extra=>({trackIds:ALL,newId:counter(),...extra});

// KDL-CUT-08: 12 frames on several tracks, then only that gap is removed again.
{
  const p=project([clip('one','v1',0,20),clip('two','v1',20,20),clip('title','v2',10,10),clip('later','v2',50,10),clip('song','a1',0,60)],{markers:[marker('before',5),marker('at',20),marker('after',45)]});
  const opened=apply(p,spacer.planInsert(p,options({at:20,length:12,moveMarkers:true})));
  assert.deepEqual(shape(opened),['v1 0 20','v1 32 20','v2 10 10','v2 62 10','a1 0 20','a1 32 40']);
  assert.deepEqual(times(opened),[5,32,57]);
  for(const at of [20,25,31]){
    const closed=apply(opened,spacer.planClose(opened,options({at,moveMarkers:true})));
    assert.deepEqual(shape(closed),['v1 0 20','v1 20 20','v2 10 10','v2 50 10','a1 0 20','a1 20 40'],'the gap of 12 frames is the only change');
    assert.deepEqual(times(closed),[5,20,45]);
  }
  assert.equal(spacer.planClose(opened,options({at:32})).error,'no-gap');
  // The crossing clip stays whole on request, and one track can be edited alone.
  assert.deepEqual(shape(apply(p,spacer.planInsert(p,options({at:20,length:12,cut:'stay'})))),['v1 0 20','v1 32 20','v2 10 10','v2 62 10','a1 0 60']);
  assert.deepEqual(shape(apply(p,spacer.planInsert(p,options({trackIds:['v2'],at:0,length:12})))),['v1 0 20','v1 20 20','v2 22 10','v2 62 10','a1 0 60']);
  for(const length of [0,-1,1.5,NaN,1800*FPS+1])assert.equal(spacer.planInsert(p,options({at:20,length})).error,'length');
  assert.equal(spacer.planInsert(p,options({at:20,length:1800*FPS})).error,'outside');
  assert.equal(spacer.planInsert(p,options({at:300,length:12})).error,'empty');
  assert.equal(spacer.planInsert(p,options({at:20,length:12,trackIds:[]})).error,'target');
}

// Part of a gap: from the playhead when it fits, otherwise the end of the gap.
{
  const p=project([clip('one','v1',0,10),clip('two','v1',40,10)]);
  const part=(at,length)=>apply(p,spacer.planClose(p,options({trackIds:['v1'],at,length})));
  assert.deepEqual(shape(part(12,12)),['v1 0 10','v1 28 10']);
  assert.deepEqual(spacer.planClose(p,options({trackIds:['v1'],at:12,length:31})),{error:'short',size:30});
  assert.deepEqual(shape(part(39,30)),['v1 0 10','v1 10 10']);
}

// All gaps: common ones keep the tracks in sync, single tracks close on their own.
{
  const p=project([clip('v-a','v1',10,10),clip('v-b','v1',40,10),clip('v-c','v1',80,10),clip('a-a','a1',10,15),clip('a-b','a1',35,20),clip('a-c','a1',80,5)],
    {markers:[marker('start',0),marker('gap',30),marker('cut',80),marker('fixed',80,{fixed:true})]});
  const gaps=engine.gapsOf(p,ALL).map(g=>[g.start,g.end]);
  assert.deepEqual(gaps,[[0,10],[25,35],[55,80]]);
  const all=spacer.planCloseAll(p,options({moveMarkers:true})),before=JSON.stringify(p),next=apply(p,all);
  assert.equal(JSON.stringify(p),before,'the preview changes nothing');
  assert.deepEqual(shape(next),['v1 0 10','v1 20 10','v1 35 10','a1 0 15','a1 15 20','a1 35 5']);
  assert.deepEqual(engine.gapsOf(next,ALL),[]);
  assert.deepEqual(times(next),[0,15,35,80]);
  assert.equal(all.edits.length,6);
  const key=spacer.gapKey({trackIds:ALL,start:25,end:35});
  assert.deepEqual(engine.gapsOf(apply(p,spacer.planCloseAll(p,options({keep:new Set([key])}))),ALL).map(g=>[g.start,g.end]),[[15,25]]);
  assert.deepEqual(shape(apply(p,spacer.planCloseAll(p,options({common:false,moveMarkers:true})))),['v1 0 10','v1 10 10','v1 20 10','a1 0 15','a1 15 20','a1 35 5']);
  assert.equal(spacer.planCloseAll(p,options({keep:new Set(engine.gapsOf(p,ALL).map(spacer.gapKey))})).error,'none-chosen');
  assert.equal(spacer.planCloseAll(next,options()).error,'no-gaps');
}

// Dragging: limits, both directions, and the clips that refuse to come along.
{
  const p=project([clip('one','v1',0,20),clip('two','v1',30,20),clip('three','v2',25,10),clip('long','a1',0,40),clip('tail','a1',45,10)],{markers:[marker('near',28),marker('far',60)]});
  const grip=spacer.grab(p,ALL,22);
  assert.deepEqual(grip,{ids:['tail','two','three'],at:25,left:5,right:1800*FPS-55});
  const shift=delta=>apply(p,spacer.planShift(p,options({at:grip.at,delta,moveMarkers:true})));
  assert.deepEqual(shape(shift(12)),['v1 0 20','v1 42 20','v2 37 10','a1 0 40','a1 57 10']);
  assert.deepEqual([times(shift(12)),times(shift(-5))],[[40,72],[23,55]]);
  assert.deepEqual(shape(shift(-5)),['v1 0 20','v1 25 20','v2 20 10','a1 0 40','a1 40 10']);
  assert.equal(spacer.planShift(p,options({at:25,delta:-6})).error,'overlap');
  assert.equal(spacer.grab(p,ALL,200),null);
  assert.deepEqual(spacer.grab(p,['v1'],0),{ids:['one','two'],at:0,left:0,right:1800*FPS-50});

  const linked=project([clip('v','v1',30,20,{avPeerId:'a'}),clip('a','a1',30,20,{avPeerId:'v'})]);
  assert.equal(spacer.planShift(linked,options({trackIds:['v1'],at:30,delta:5})).error,'linked');
  assert.deepEqual(shape(apply(linked,spacer.planShift(linked,options({at:30,delta:5})))),['v1 35 20','a1 35 20']);
  const joined=project([clip('from','v1',0,20),clip('to','v1',15,20,{transition:{fromId:'from',duration:5/FPS}})]);
  assert.equal(spacer.planShift(joined,options({at:15,delta:5})).error,'transition');
  assert.equal(spacer.planInsert(joined,options({at:17,length:12})).error,'transition');
  const locked=project([clip('one','v1',30,20)]);locked.tracks[1].locked=true;
  assert.deepEqual(spacer.planShift(locked,options({at:30,delta:5})),{error:'locked',trackId:'v1'});
}
console.log('PASS timeline spacer');
