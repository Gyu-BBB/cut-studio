'use strict';
// Undo history: 30 edits, a jump to the 10th, redo and branch, compared by canonical project hash.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {createHash}=require('node:crypto');
const H=require('../static/history-panel.js');
const editor=fs.readFileSync(path.join(__dirname,'../static/editor.js'),'utf8');
const core=editor.slice(editor.indexOf('  function snapshot() {'),editor.indexOf('  // Every clip that counts as selected'));
assert.ok(core.includes('function jumpHistory(index)'));
function harness(){
  const context=vm.createContext({clone:x=>JSON.parse(JSON.stringify(x)),notices:[],
    stop(){},releaseAll(){},cleanupMedia(){},renderAll(){},undoControls(){},updateTitle(){},changed(){},setTime(){},anim:()=>0,$:()=>null,tr:x=>x,document:{},notify:m=>context.notices.push(m)});
  vm.runInContext(`let project={version:1,id:'p',name:'t',fps:30,tracks:[],assets:[],clips:[]},selected=null,activeTrack=null,playhead=0,dirty=false;
    let past=[],future=[],groupSaveRevision=null,subclipSaveRevision=null;const groups=undefined,endDrag=()=>{};
    ${core.slice(0,core.indexOf('  function updateTitle()'))}${core.slice(core.indexOf('  function mutateGrouped('))}
    globalThis.api={mutate,undo,redo,jumpHistory,state:()=>project,past:()=>past,future:()=>future};`,context);
  return context.api;
}
const hash=p=>createHash('sha256').update(H.canonical(p)).digest('hex');
const h=harness(),hashes=[hash(h.state())];
for(let i=1;i<=30;i++){
  h.mutate(()=>{h.state().clips.push({id:'c'+i,trackId:'v',kind:'text',text:'t'+i,start:i,duration:1});},['클립 추가 '+i,'Add clip '+i]);
  hashes.push(hash(h.state()));
}
let view=H.points(h.past(),h.future(),h.state());
assert.equal(view.list.length,31);assert.deepEqual(view.list.map(p=>hash(p.project)),hashes,'each point shows the state it leads to');
assert.deepEqual(H.nameOf(view.list[10],view.list[9]),['클립 추가 10','Add clip 10']);
assert.equal(h.jumpHistory(10),true);assert.equal(hash(h.state()),hashes[10]);
view=H.points(h.past(),h.future(),h.state());
assert.equal(view.current,10);assert.equal(view.discard,20);assert.deepEqual(view.list.map(p=>hash(p.project)),hashes,'a jump keeps every point');
assert.deepEqual(view.list.map(p=>p.label&&p.label[0]).slice(1),Array.from({length:30},(_,i)=>'클립 추가 '+(i+1)));
assert.ok(view.list.slice(1).every((p,i)=>p.at>0&&p.state===(i<9?'done':i===9?'current':'undone')));
h.redo();assert.equal(hash(h.state()),hashes[11]);h.undo();assert.equal(hash(h.state()),hashes[10]);
for(const [to,ok] of [[30,true],[0,true],[17,true],[17,false],[-1,false],[31,false],[1.5,false]]){
  assert.equal(h.jumpHistory(to),ok);if(ok)assert.equal(hash(h.state()),hashes[to]);
}
// A branch: the edits undone by the jump are gone, and nothing can be redone.
h.jumpHistory(10);const undone=[...h.future()];
h.mutate(()=>{h.state().clips[0].opacity=.5;});const branch=hash(h.state());
assert.equal(h.future().length,0);h.redo();assert.equal(hash(h.state()),branch,'no unexpected redo');
assert.equal(H.discarded(undone,h.past(),h.future()),20);
view=H.points(h.past(),h.future(),h.state());assert.equal(view.list.length,12);
assert.deepEqual(H.nameOf(view.list[11],view.list[10]),['불투명도 변경','Opacity change']);
h.undo();assert.equal(hash(h.state()),hashes[10]);h.redo();assert.equal(hash(h.state()),branch);
const last=[h.past().at(-1)];h.undo();const redoable=[...h.future()];h.redo();assert.equal(H.discarded(redoable,h.past(),h.future()),0,'a redo is not a branch');assert.ok(last);

// Automatic names.
const base={id:'p',name:'t',fps:30,tracks:[{id:'v'}],assets:[],clips:[{id:'a',start:0,duration:2,x:.5},{id:'b',start:2,duration:2}],markers:[]};
const change=fn=>{const p=JSON.parse(JSON.stringify(base));fn(p);return H.describe(base,p);};
assert.deepEqual(change(p=>{p.clips[0].start=1;}),['클립 이동','Move clip']);
assert.deepEqual(change(p=>{p.clips[0].start=1;p.clips[1].start=5;}),['클립 2개 이동','Move 2 clips']);
assert.deepEqual(change(p=>{p.clips[1].duration=1;}),['클립 길이 변경','Trim clip']);
assert.deepEqual(change(p=>{p.clips[0].x=.2;p.clips[0].y=.3;}),['위치 변경','Position change']);
assert.deepEqual(change(p=>{p.clips.pop();}),['클립 삭제','Delete clip']);
assert.deepEqual(change(p=>{p.markers.push({id:'m',time:1});}),['마커 추가','Add marker']);
assert.deepEqual(change(p=>{p.exportRange={in:0,out:1};}),['내보내기 구간 변경','Export range change']);
assert.equal(change(()=>{}),null);
assert.deepEqual(H.nameOf({label:'x',project:base},{project:base}),['편집','Edit'],'a malformed name is never spread into letters');
// Key order does not matter, content does.
assert.equal(H.fingerprint({a:1,b:[1,{c:2,d:3}]}),H.fingerprint({b:[1,{d:3,c:2}],a:1}));
assert.notEqual(H.fingerprint({a:1}),H.fingerprint({a:2}));assert.match(H.fingerprint(base),/^[0-9a-f]{16}$/);

// Every named edit in the editor has a Korean and an English name.
const names=[...editor.matchAll(/,\[('[^'\n]*'),('[^'\n]*')\]\)/g)].filter(m=>/[가-힣]/.test(m[1]));
assert.ok(names.length>70);assert.ok(names.every(m=>/^'[ -~]+'$/.test(m[2])));
console.log('PASS undo history: 30 edits, jump to 10, redo, branch, names, '+names.length+' named call sites');
