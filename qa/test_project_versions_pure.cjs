'use strict';
// Version texts, copy names, autosave policy and the visible save state.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const V=require('../static/project-versions.js');
const change={added:2,removed:1,changed:3,tracks:0,frames:96,effects:-1,markers:0,settings:['name'],total:9};
assert.equal(V.changeText(change,30,false),'클립 +2 · 지운 클립 −1 · 바뀐 클립 3개 · 길이 +00:03:06 · 효과 −1 · 제목 변경');
assert.equal(V.changeText({...change,added:0,settings:['fps']},30,true),'Clips −1 · Changed clips 3 · Length +00:03:06 · Effects −1 · Settings changed');
assert.equal(V.changeText(null,30,false),'보관된 첫 버전');
assert.equal(V.changeText({added:0,removed:0,changed:0,tracks:0,frames:0,effects:0,markers:0,settings:[],total:1},30,false),'그 밖의 내용 변경');
const at=new Date(2026,11,31,18,5).getTime(),name=V.copyName('가'.repeat(80),at,false);
assert.equal(Array.from(name).length,80);assert.ok(name.endsWith(' (버전 12-31 18.05)'));assert.equal(V.copyName('편집',at,true),'편집 (version 12-31 18.05)');
for(const bad of [null,'','{','{"on":1,"seconds":10}','{"on":true,"seconds":7}'])assert.deepEqual(V.readPolicy(bad),{on:true,seconds:1.8});
assert.deepEqual(V.readPolicy('{"on":false,"seconds":60}'),{on:false,seconds:60});

const state=more=>V.stateOf({saving:false,dirty:false,official:{at:null,failed:null},draft:{state:'idle',at:null,message:null},policy:{on:true,seconds:10},...more});
assert.equal(state().kind,'new');assert.equal(state({saving:true}).kind,'saving');
assert.deepEqual([state({official:{at:5,failed:null}}).kind,state({official:{at:5,failed:null}}).at],['saved',5]);
assert.equal(state({dirty:true}).ko,'저장 안 됨');assert.equal(state({dirty:true,draft:{state:'saved',at:7,message:null}}).at,7);
assert.deepEqual([state({dirty:true,draft:{state:'failed',at:7,message:'디스크'}}).kind,state({dirty:true,draft:{state:'failed',at:7,message:'디스크'}}).reason],['failed','디스크']);
assert.equal(state({official:{at:5,failed:'권한'},dirty:true}).reason,'권한');assert.match(state({dirty:true,policy:{on:false,seconds:10}}).ko,/꺼짐/);
assert.equal(new Set(['saved','new','saving','failed','unsaved']).size,5);

// After a crash: only copies that are newer than the saved project are offered, once.
const drafts=[{id:'a',updated:50,saved:60},{id:'b',updated:40,saved:10},{id:'c',updated:30,saved:null}];
assert.equal(V.leftover(drafts,null).id,'b');assert.equal(V.leftover(drafts,'b:40').id,'c');assert.equal(V.leftover([drafts[0]],null),null);

// The editor writes recovery copies by the policy, reports failures and never calls the save route.
const editor=fs.readFileSync(path.join(__dirname,'../static/editor.js'),'utf8');
const core=editor.slice(editor.indexOf("  function changed(event='edit') {"),editor.indexOf("  let preview = $('viewer-canvas')"));
async function run(delay,fail){
  const calls=[],events=[],timers=[];
  const context=vm.createContext({calls,events,setTimeout:(fn,ms)=>{timers.push([fn,ms]);return timers.length;},clearTimeout(){},clone:x=>JSON.parse(JSON.stringify(x)),
    json:async(route)=>{calls.push(route);if(fail)throw Error('disk full');return {};},notify:(m,e)=>events.push([m,e]),translateError:x=>x,
    dirtyGuard:{transition:()=>({dirty:true})},features:{filter:(n,v)=>delay===undefined?v:delay,emit:(n,d)=>events.push([n,d.state,d.message])}});
  vm.runInContext(`let project={id:'p'},dirty=false,revision=0,capturedRevision=-1,draftTimer=null,draftQueue=Promise.resolve();const recoveryWriter='w',drag=null;
    ${core} globalThis.api={changed,flushDraft,done:()=>draftQueue};`,context);
  context.api.changed();const ms=timers[0]?.[1];if(timers[0])timers[0][0]();context.api.flushDraft();await context.api.done();
  return {ms,calls,events};
}
(async()=>{
  const usual=await run();assert.equal(usual.ms,1800);assert.deepEqual(usual.calls,['/api/recovery']);assert.deepEqual(usual.events.map(e=>e[1]),['saving','saved']);
  assert.equal((await run(60000)).ms,60000);
  const off=await run(null);assert.equal(off.ms,undefined);assert.deepEqual(off.calls,[]);
  const failed=await run(undefined,true);assert.deepEqual(failed.calls,['/api/recovery'],'the project file is never written');
  assert.deepEqual(failed.events.at(-1),['draft','failed','disk full']);assert.equal(failed.events.some(e=>e[1]===true),true);
  console.log('PASS project versions UI: change text, copy names, autosave policy and states, crash offer');
})();
