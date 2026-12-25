'use strict';
// Execute real editor Track Settings and hierarchy gate in pure DOM mocks.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../static/editor.js'),'utf8');
const a=code.indexOf('  const nestedPsdNameOK='),b=code.indexOf('  const layerDialog=',a);
const c=code.indexOf('  function renderTrackSettings(){'),d=code.indexOf('  function trackLoudnessButtons(){',c);
assert.ok(a>=0&&b>a&&c>b&&d>c);
class Element{
  constructor(tag,cls,text){this.tag=tag;this.className=cls;this.textContent=text;this.dataset={};this.children=[];this.listeners={};}
  replaceChildren(){this.children=[];}
  append(...nodes){this.children.push(...nodes);}
  prepend(...nodes){this.children.unshift(...nodes);}
  addEventListener(key,fn){this.listeners[key]=fn;}
  setAttribute(){}
}
const list=new Element('div');let mutations=0;
const node=(id,name,parent)=>({id,name,closed:!!parent});
const outer=node('outer','Outer'),inner=node('inner','Inner','outer');
const track=(id,folderPath)=>({id,name:id,type:'visual',...(folderPath===undefined?{}:{psdRaster:{folderPath,bounds:[0,0,1280,720]}})});
const nested=()=>[track('base',[]),track('a',[outer,inner]),track('b',[outer,inner]),track('direct',[outer])];
const env={project:{tracks:nested(),clips:[]},$:id=>{assert.equal(id,'tracks-list');return list;},
  el:(...args)=>new Element(...args),tr:x=>x,mutate:fn=>{mutations++;fn();}};
vm.createContext(env);
vm.runInContext(code.slice(a,b)+code.slice(c,d)+'\nthis.render=renderTrackSettings;this.canSwap=nestedTrackSwapOK;',env);
const ids=()=>env.project.tracks.map(t=>t.id);
function button(id,cls){
  const row=list.children.find(r=>r.dataset.trackSettings===id);
  assert.ok(row);
  const shifts=row.children.find(r=>r.className==='track-shifts');
  return shifts.children.find(b=>b.className===cls);
}
env.render();
assert.equal(env.canSwap(env.project.tracks,2,3),false);
const split=button('b','track-up');assert.equal(split.disabled,true);
split.listeners.click();assert.equal(mutations,0);assert.deepEqual(ids(),['base','a','b','direct']);
const same=button('a','track-up');assert.equal(same.disabled,false);
same.listeners.click();assert.equal(mutations,1);assert.deepEqual(ids(),['base','b','a','direct']);
env.project.tracks=nested();env.project.tracks[3].locked=true;env.render();
assert.equal(button('b','track-up').disabled,true);
env.project.tracks=[track('u'),track('v'),track('w')];env.render();
assert.equal(env.canSwap(env.project.tracks,0,1),true);
button('u','track-up').listeners.click();assert.deepEqual(ids(),['v','u','w']);assert.equal(mutations,2);
console.log('Track Settings: invalid nested reopening disabled and guarded pre-mutation; same-folder and ordinary swaps preserved.');
