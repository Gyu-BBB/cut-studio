'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../static/editor.js'),'utf8');
const a=code.indexOf('  const nestedPsdNameOK='),b=code.indexOf("  button('open-layers'",a);
assert.ok(a>=0&&b>a);
class Element{
  constructor(tag,cls,text){this.tag=tag;this.className=cls;this.textContent=text;this.dataset={};this.children=[];this.listeners={};this.attrs={};}
  replaceChildren(){this.children=[];}
  append(...nodes){this.children.push(...nodes);}
  querySelectorAll(){return [];}
  addEventListener(key,fn){this.listeners[key]=fn;}
  setAttribute(k,v){this.attrs[k]=v;}
  all(){return [this,...this.children.flatMap(n=>n.all())];}
}
const elements=new Map();let mutations=0;
const $=id=>{if(!elements.has(id))elements.set(id,new Element('div'));return elements.get(id);};
$('layers-overlay').open=true;
const node=(id,closed=false)=>({id,name:id,closed});
const outer=node('outer'),inner=node('inner',true),sibling=node('sibling');
const track=(id,folderPath)=>({id,name:id,type:'visual',psdRaster:{folderPath:structuredClone(folderPath),bounds:[0,0,6,4]}});
function graph(){
  const tracks=[track('base',[]),track('lower',[outer]),track('leaf',[outer,inner]),track('upper',[outer]),track('other',[sibling])];
  return {width:6,height:4,tracks,clips:tracks.map((t,i)=>({id:'c'+i,trackId:t.id,assetId:'a'+i,kind:'image',opacity:i?128/255:1,start:0,x:.5,y:.5})),assets:tracks.map((_,i)=>({id:'a'+i}))};
}
const env={project:graph(),revision:0,$,el:(...args)=>new Element(...args),tr:(x,...args)=>x.replace('{0}',args[0]??''),timecode:()=>'',label:c=>c.id,
  mutate:fn=>{mutations++;fn();env.revision++;env.render();}};
vm.createContext(env);
vm.runInContext(code.slice(a,b)+'\nthis.render=renderLayerGroups;this.plan=nestedFolderMovePlan;',env);
const ids=()=>Array.from(env.project.tracks,t=>t.id);
const button=(id,d)=>$('layer-groups').all().find(e=>e.dataset.psdFolderMove===id&&e.dataset.direction===String(d));
const no=(id,d)=>assert.equal(env.plan(env.project,id,d),null);
const reset=()=>{env.project=graph();env.render();};
reset();
const original=env.project.tracks.slice(),clips=structuredClone(env.project.clips),assets=structuredClone(env.project.assets);
assert.equal(button('outer',-1).disabled,true);
assert.equal(button('outer',1).attrs['aria-label'],'PSD 폴더 위로: outer');
const up=button('outer',1);assert.equal(up.disabled,false);up.listeners.click();
assert.deepEqual(ids(),['base','other','lower','leaf','upper']);assert.equal(mutations,1);
assert.deepEqual(env.project.clips,clips);assert.deepEqual(env.project.assets,assets);
assert.ok(env.project.tracks.every(t=>original.includes(t)));
up.listeners.click();assert.equal(mutations,1); // stale order
button('outer',-1).listeners.click();assert.deepEqual(ids(),['base','lower','leaf','upper','other']);
button('inner',1).listeners.click();assert.deepEqual(ids(),['base','lower','upper','leaf','other']);
no('inner',1);button('inner',-1).listeners.click();assert.deepEqual(ids(),['base','lower','leaf','upper','other']);
reset();env.project.tracks[4].locked=true;env.render();assert.equal(button('outer',1).disabled,true);
const n=mutations;button('outer',1).listeners.click();assert.equal(mutations,n);
reset();const stale=button('outer',1);env.project.tracks[2].locked=true;stale.listeners.click();assert.equal(mutations,n);
reset();env.project.clips[4].opacity=1;no('outer',1);
reset();env.project.tracks[3].psdRaster.folderPath[0].closed=true;no('outer',1);
reset();env.project.tracks[4].type='audio';no('outer',1);
reset();env.project.tracks[1].psdRaster.folderPath=[sibling];no('outer',1);
reset();env.project.tracks[0].psdRaster.bounds=[1,0,5,4];no('outer',-1);
reset();env.project.tracks[1].psdRaster.folderPath=[outer,outer];no('outer',1);
reset();env.project.tracks[4].psdRaster.folderPath=[{...sibling,unknown:true}];no('outer',1);
reset();const revOld=button('outer',1);env.project.clips[1].start=1;env.revision++;revOld.listeners.click();assert.equal(mutations,n);
for(const [key,value] of [['opacity',.999],['rotation',1],['x',.2],['effects',[{}]],['maskPath',[{}]],['ratePercent',200],['freezeAt',0]]){
  reset();env.project.clips[1][key]=value;no('outer',1);
}
reset();env.project.trackAdjustment={enabled:true};no('outer',1);
reset();env.project.stillWorkingColor='p3';no('outer',1);
reset();env.project.tracks[3]=null;no('outer',1);
reset();env.project.clips[3]=null;no('outer',1);
reset();const visual={id:'empty-v',type:'visual',name:'Empty'},audio={id:'empty-a',type:'audio',name:'Audio'};
env.project.tracks.unshift(visual,audio);env.render();
const withEmpty=env.plan(env.project,'outer',1);
assert.deepEqual(Array.from(withEmpty,t=>t.id),['empty-v','empty-a','base','other','lower','leaf','upper']);
assert.equal(withEmpty[0],visual);assert.equal(withEmpty[1],audio);
env.project.clips.push({id:'other',trackId:'empty-a',assetId:'a6',kind:'audio',opacity:1});no('outer',1);
reset();const old=button('outer',1);env.project=graph();old.listeners.click();assert.equal(mutations,n);
console.log('Whole-folder PSD controls: atomic sibling block order, identical objects/assets/clips, inner and outer move, stale/locked/invalid/opaque/base refusals.');
