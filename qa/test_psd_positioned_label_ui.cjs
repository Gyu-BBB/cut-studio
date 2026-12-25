'use strict';
// Real Layers and Track Settings rename callbacks with a pure mocked DOM.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../static/editor.js'),'utf8');
const a=code.indexOf('  const nestedPsdNameOK='),b=code.indexOf("  button('open-layers',",a);
const c=code.indexOf('  function renderTrackSettings(){'),d=code.indexOf('  function trackLoudnessButtons(){',c);
assert.ok(a>=0&&b>a&&c>b&&d>c);
class Element{
  constructor(tag,cls,text){this.tag=tag;this.className=cls;this.textContent=text;this.dataset={};this.children=[];this.listeners={};}
  replaceChildren(){this.children=[];}
  append(...nodes){this.children.push(...nodes);}
  prepend(...nodes){this.children.unshift(...nodes);}
  addEventListener(key,fn){this.listeners[key]=fn;}
  setAttribute(){}
  querySelectorAll(){return [];}
}
const map=new Map();
const get=id=>{if(!map.has(id))map.set(id,new Element('div'));return map.get(id);};
get('layers-overlay').open=true;
let mutations=0;
const track=(id,origin)=>({id,name:id,type:'visual',...(origin?{psdRaster:origin}:{})});
const psd=track('exact'),plain=track('plain'),matte=track('matte',{bounds:[2,1,100,100],positionedMaskDefault:255});
const env={project:{tracks:[psd,plain,matte],clips:[{trackId:'exact',kind:'image',assetId:'base',trackMatte:{track:'matte',mode:'alpha'}},{trackId:'matte',kind:'image',assetId:'mask'}],assets:[]},$:get,el:(...args)=>new Element(...args),
  tr:x=>x,locale:()=> 'en-US',label:()=> 'Clip',timecode:()=> '00:00',mutate:fn=>{mutations++;fn();}};
vm.createContext(env);
vm.runInContext(code.slice(a,b)+code.slice(c,d)+'\nthis.layers=renderLayerGroups;this.settings=renderTrackSettings;',env);
function control(which,trackId){
  if(which==='layers'){
    env.layers();const row=get('layer-groups').children.find(x=>x.dataset.layerGroup===trackId);
    return row.children.find(x=>x.className==='layer-entry').children.find(x=>x.className==='layer-name');
  }
  env.settings();const row=get('tracks-list').children.find(x=>x.dataset.trackSettings===trackId);
  return row.children.find(x=>x.className==='track-rename');
}
for(const [which,name] of [['layers','Subject: 01'],['settings','.Background'],['layers','...'],['settings','A/B\\C']]){
  const input=control(which,'exact'),before=mutations;
  input.value=name;input.listeners.change();
  assert.equal(psd.name,name);assert.equal(mutations,before+1);
  input.value='invalid\nname';input.listeners.change();
  assert.equal(psd.name,name);assert.equal(mutations,before+1);assert.equal(input.value,name);
}
const ordinary=control('settings','plain');
ordinary.value=' ordinary ';ordinary.listeners.change();assert.equal(plain.name,'ordinary');
console.log('Exact positioned PSD: both actual rename controls preserve punctuation and refuse invalid names before mutation; ordinary track trimming unchanged.');
