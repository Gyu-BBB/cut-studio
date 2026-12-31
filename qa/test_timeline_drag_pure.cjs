// The rules behind dragging, snapping, the edit tools and the look of clips, without a browser.
'use strict';
const assert=require('node:assert/strict'),path=require('node:path');
const load=name=>require(path.join(__dirname,'..','static',name));
const ux=load('timeline-drag-ux.js'),snap=load('timeline-snap.js'),tools=load('timeline-tools.js'),view=load('timeline-view-zoom.js');
const thumbs=load('clip-thumbnails.js'),badges=load('clip-badges.js'),waves=load('waveform-options.js'),speed=load('timeline-performance.js');

// Scrolling starts only near the edges and grows with the reach.
assert.equal(ux.edgeSpeed(500,0,1000),0);
assert.ok(ux.edgeSpeed(990,0,1000)>ux.edgeSpeed(960,0,1000)&&ux.edgeSpeed(960,0,1000)>0);
assert.ok(ux.edgeSpeed(2,0,1000)<0);

// Refused targets.
const v1={id:'v1',type:'visual'},v2={id:'v2',type:'visual'},locked={id:'v3',type:'visual',locked:true},a1={id:'a1',type:'audio'};
assert.equal(ux.laneError({track:v2,kind:'video',from:v1}),null);
assert.equal(ux.laneError({track:null,kind:'video',from:v1}),'none');
assert.equal(ux.laneError({track:locked,kind:'video',from:v1}),'locked');
assert.equal(ux.laneError({track:a1,kind:'video',from:v1}),'type');
assert.equal(ux.laneError({track:v2,kind:'video',from:v1,bound:true}),'bound');

// Trims stop at the source, at one frame and at the start of the sequence.
const before={start:30,length:60,source:10};
assert.deepEqual(ux.trimSpan({side:'start',before,wanted:0,max:9000,available:100}),{start:20,length:70,source:0});
assert.deepEqual(ux.trimSpan({side:'end',before,wanted:500,max:9000,available:100}),{start:30,length:90,source:10});
assert.deepEqual(ux.trimSpan({side:'end',before,wanted:0,max:9000,available:100}),{start:30,length:1,source:10});
assert.deepEqual(ux.trimSpan({side:'start',before,wanted:40,max:9000,available:100,ripple:true}),{start:30,length:50,source:20});
assert.equal(ux.stopReason({side:'end',wanted:500,actual:120,after:{start:30,length:90,source:10},available:100}),'sourceEnd');

// Four kinds of targets, five frames around each, at every frame rate: snapped, switched off and bypassed.
for(const fps of [24,25,30,60]){
  const rows=kinds=>snap.targets({clips:[{id:'a',trackId:'v1',start:4,duration:2}],tracks:[v1],markers:[{id:'m',time:10}],range:{in:14,out:18},playhead:22,kinds});
  for(const [kind,at] of [['clips',4],['clips',6],['markers',10],['range',14],['playhead',22]])for(const off of [-2,-1,0,1,2]){
    const target=at+off/fps,exact=Math.round(target*fps);
    assert.equal(snap.plan(target,fps,40,true,false,rows([kind])).frame,at*fps);
    assert.equal(snap.plan(target,fps,40,true,true,rows([kind])).frame,exact);
    assert.equal(snap.plan(target,fps,40,true,false,rows([])).frame,exact);
  }
}
assert.equal(snap.planMove(3.02,30,30,40,true,false,snap.targets({clips:[{id:'a',trackId:'v1',start:4,duration:2}]})).edge,'end');

// Tools of other features join, and a broken one is left out.
assert.deepEqual(tools.cleanTools([...tools.TOOLS,{id:'spacer',ko:'간격',en:'Spacer',pointerDown(){}},{id:'bad'}]).map(t=>t.id),['select','ripple','roll','slip','slide','razor','spacer']);
assert.equal(tools.reach(n=>n<=37,1000),37);

// Only the clips near the view get a node, plus one neighbour on both sides of every track.
const many=Array.from({length:100},(_,i)=>({id:'c'+i,trackId:'v1',start:i*10,duration:5}));
assert.deepEqual([...view.visibleClips(many,{from:200,to:215})].sort(),['c19','c20','c21','c22']);
assert.ok(view.visibleClips(many,{from:200,to:215},['c90']).has('c90'));

// Pictures: first and last frame, whole steps in between, and the rule of a plain clip.
const place={length:300,zoom:40,fps:30,tile:50};
assert.deepEqual(thumbs.places({...place,mode:'ends'}),[{k:0,x:0},{k:299,x:null}]);
assert.deepEqual(thumbs.places({...place,mode:'off'}),[]);
assert.ok(thumbs.places({...place,mode:'interval'}).every(p=>p.k%60===0));
assert.deepEqual(thumbs.sample({kind:'video',sourceIn:2,start:0},7,30),['at',67]);

assert.deepEqual(waves.clean({mode:'x',contrast:'high'}),{mode:'auto',density:'fine',contrast:'high',labels:true});
assert.deepEqual(badges.badgesFor({clip:{kind:'video',ratePercent:200,effects:[{}]},track:{locked:true}}).map(b=>b.id),['locked','speed','effects']);
const menu=badges.menuItems({kind:'video',locked:true,timed:true,clips:1,tracks:1});
assert.ok(menu.find(row=>row.id==='delete').reason&&!menu.find(row=>row.id==='lock').reason);
assert.deepEqual(speed.summarise([4,1,3,2]),{count:4,p50:2,p95:4,max:4});
console.log('PASS timeline drag, snap, tools and clip display');
