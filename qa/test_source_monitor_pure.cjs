'use strict';
const assert=require('node:assert/strict');
const s=require('../static/source-monitor.js'),range=require('../static/range-edit.js'),shortcuts=require('../static/keyboard-shortcuts.js');
const fps=30,video={id:'a',type:'video',duration:10};
assert.equal(s.totalFrames(video,fps),300);
assert.equal(s.totalFrames({type:'image',duration:0},fps),0);
assert.deepEqual(s.mark({in:0,out:300},'in',90,300),{in:90,out:300});
assert.deepEqual(s.mark({in:90,out:300},'out',120,300),{in:90,out:120});
assert.deepEqual(s.mark({in:90,out:120},'in',200,300),{in:200,out:300});
assert.deepEqual(s.mark({in:90,out:120},'out',40,300),{in:0,out:40});
assert.deepEqual(s.mark({in:0,out:300},'in',300,300),{in:299,out:300});

// Every key reaches exactly one monitor. Keys go through the user's own shortcut table.
const key=(code,extra={})=>({code,key:{Space:' ',ArrowLeft:'ArrowLeft',ArrowRight:'ArrowRight',Comma:',',Period:'.'}[code]??code.replace('Key','').toLowerCase(),...extra});
const routed=(ev,keys=shortcuts.defaults)=>shortcuts.route(keys,ev,{selected:true}).action;
const act=(ev,keys)=>s.keyAction(ev,routed(ev,keys));
assert.deepEqual(['Space','ArrowLeft','ArrowRight','KeyI','KeyO','KeyJ','KeyK','KeyL','Comma','Period'].map(c=>act(key(c))),
  ['toggle','back','forward','markIn','markOut','reverse','pause','faster','insert','overwrite']);
assert.equal(act({code:'Delete',key:'Delete'}),'blocked');assert.equal(act(key('KeyD')),'blocked');
assert.equal(act(key('ArrowLeft',{shiftKey:true})),'back10');assert.equal(act(key('KeyI',{shiftKey:true})),'goIn');
for(const mod of ['metaKey','ctrlKey','altKey'])for(const code of ['KeyI','KeyO','KeyS','KeyZ','ArrowLeft'])assert.equal(s.keyAction(key(code,{[mod]:true})),null);
assert.equal(act(key('KeyV')),null);
// A Korean input source reports a different character for the same physical key.
assert.equal(s.keyAction({code:'KeyI',key:'ㅑ'}),'markIn');
const custom={...shortcuts.defaults,play:'i'};
assert.equal(act(key('KeyI'),custom),'toggle');
assert.equal(s.programAction(key('KeyI')),'range-in');assert.equal(s.programAction(key('KeyO')),'range-out');
assert.equal(s.programAction(key('KeyI'),routed(key('KeyI'),custom)),null);
assert.equal(s.programAction(key('KeyO'),null,['O']),null);
assert.equal(s.programAction(key('KeyI',{shiftKey:true})),null);assert.equal(s.programAction(key('KeyI',{repeat:true})),null);

// Three sources marked and inserted at one unchanged position push the earlier inserts back.
let clips=[{id:'old',trackId:'v',kind:'video',start:0,duration:4,sourceIn:0}],n=0;
for(const [id,a,b] of [['a',30,60],['b',90,100],['c',0,15]]){
  const r=s.sourceRange({...video,id},{in:a,out:b},fps);
  const plan=range.plan({clips,targetId:'v',mode:'insert',start:60,length:r.length,fps,maxFrame:54000,newId:()=>'n'+n++});
  assert.ok(!plan.error,plan.error);
  clips=[...plan.clips,{id,trackId:'v',kind:'video',start:60/fps,duration:r.length/fps,sourceIn:r.source/fps}];
}
const at=id=>{const c=clips.find(x=>x.id===id);return [c.start,c.duration,c.sourceIn].map(x=>Math.round(x*fps));};
assert.deepEqual([at('c'),at('b'),at('a')],[[60,15,0],[75,10,90],[85,30,30]]);
assert.deepEqual(clips.filter(c=>c.id==='old'||c.id==='n0').map(c=>[c.start,c.duration,c.sourceIn].map(x=>Math.round(x*fps))),[[0,60,0],[115,60,60]]);
assert.equal(s.sourceRange(video,{in:5,out:5},fps),null);assert.equal(s.sourceRange(video,{in:0,out:301},fps),null);
assert.deepEqual(s.sourceRange({type:'image'},{},fps),{source:0,length:120});
console.log('PASS source monitor: marks, key ownership and three inserts at one position');
