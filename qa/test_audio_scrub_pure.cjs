'use strict';
const assert=require('node:assert/strict');
const s=require('../static/audio-scrub.js');
const asset={id:'a',hasAudio:true},of=()=>asset,at=(c,t)=>c.sourceIn+t-c.start;
const clip=(id,extra={})=>({id,trackId:'v',kind:'video',start:1,duration:2,sourceIn:5,volume:1,...extra});
const project=(clips,tracks=[{id:'v'},{id:'m'}])=>({clips,tracks});
const hear=(p,t=1.5)=>s.voices(p,t,of,at);
assert.deepEqual(hear(project([clip('c')])),[{asset:'a',at:5.5,gain:1}]);
// Muted, soloed-out, detached, silent, frozen and out-of-range clips make no sound.
assert.deepEqual(hear(project([clip('c')],[{id:'v',muted:true}])),[]);
assert.deepEqual(hear(project([clip('c'),clip('d',{trackId:'m',sourceIn:9})],[{id:'v'},{id:'m',audioSolo:true}])).map(v=>v.at),[9.5]);
assert.equal(hear(project([clip('c')],[{id:'v'},{id:'m',audioSolo:true,muted:true}])).length,1);
for(const extra of [{audioDetached:true},{volume:0},{freezeAt:3},{kind:'image'},{trackId:'gone'}])assert.deepEqual(hear(project([clip('c',extra)])),[]);
assert.deepEqual(hear(project([clip('c')]),.99),[]);assert.deepEqual(hear(project([clip('c')]),3),[]);
assert.deepEqual(s.voices(project([clip('c')]),1.5,()=>({id:'a',hasAudio:false}),at),[]);
assert.ok(Math.abs(hear(project([clip('c',{volume:.5})],[{id:'v',audioGainDb:-6}]))[0].gain-.5*10**-.3)<1e-12);
assert.equal(hear(project(Array.from({length:9},(_,i)=>clip('c'+i)))).length,4);

// Ten impulses at unique frames: each is heard on its own frame and never further than one away.
for(const fps of [24,25,30,60]){
  const impulses=[3,17,40,77,95,96+fps,150,199,230,260],length=s.lengthFor(fps);
  for(let frame=0;frame<300;frame++){
    const {part,offset}=s.locate(frame/fps),from=part*s.PART+offset;
    assert.ok(offset>=0&&offset<s.PART+1e-6&&offset+length<s.PART+.25);
    const heard=impulses.filter(i=>i/fps>=from-1e-6&&i/fps<from+length-1e-6);
    for(const i of heard)assert.ok(Math.abs(i-frame)<=1,`${fps}: ${i} at ${frame}`);
    if(impulses.includes(frame))assert.ok(heard.includes(frame));
  }
}
assert.deepEqual(s.locate(4),{part:1,offset:0});assert.deepEqual(s.locate(-1),{part:0,offset:0});
const [left,right]=s.channels(new Int16Array([16384,-32768,0,8192]));
assert.deepEqual([[...left],[...right]],[[.5,0],[-1,.25]]);
console.log('PASS audio scrub: audible clips, snippet window and ten impulses within one frame');
